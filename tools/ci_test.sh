#!/usr/bin/env bash
# Install the modules of this repository in fresh databases, run their tests,
# and take the modules off again. Twice:
#   alone   pan_approvals only, so without Purchase and without Employees
#   with    everything here, with Employees (hr): the requester's manager
#
# Default: the official Odoo image, Docker only (CI and laptops).
# ODOO_SRC=/path/to/odoo ODOO_PYTHON=/path/to/python: a local Odoo instead,
#   against the Postgres in DB_HOST/DB_USER/DB_PASSWORD (default localhost,
#   odoo, odoo).
# RUNS="alone": only that one.
# ODOO_IMAGE / PG_IMAGE override the images (e.g. a registry mirror).
# CI_NAME: the name its containers and network start with.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
net="${CI_NAME:-open-approvals-ci}-$$"
made=()
cleanup() {
  if [[ -z "${ODOO_SRC:-}" ]]; then
    docker rm -f -v "$net-odoo" "$net-db" >/dev/null 2>&1 || true
    docker volume rm "$net-data" >/dev/null 2>&1 || true
    docker network rm "$net" >/dev/null 2>&1 || true
  else
    for db in "${made[@]}"; do
      PGPASSWORD="${DB_PASSWORD:-odoo}" dropdb -h "${DB_HOST:-localhost}" -U "${DB_USER:-odoo}" --if-exists "$db" || true
    done
  fi
  rm -rf "$work"
}
trap cleanup EXIT

if [[ -z "${ODOO_SRC:-}" ]]; then
  docker network create "$net" >/dev/null
  docker run -d --name "$net-db" --network "$net" \
    -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres "${PG_IMAGE:-postgres:16}" \
    -c fsync=off -c full_page_writes=off >/dev/null
  for _ in $(seq 1 30); do docker exec "$net-db" pg_isready -U odoo >/dev/null 2>&1 && break; sleep 1; done
fi

# odoo DATABASE ARGS...: ARGS as for odoo-bin, `shell` first when it is a shell.
odoo() {
  local db="$1" command=()
  shift
  [[ "$1" == shell ]] && { command=(shell); shift; }
  if [[ -n "${ODOO_SRC:-}" ]]; then
    "${ODOO_PYTHON:-python3}" "$ODOO_SRC/odoo-bin" "${command[@]}" -d "$db" \
      --db_host="${DB_HOST:-localhost}" --db_user="${DB_USER:-odoo}" --db_password="${DB_PASSWORD:-odoo}" \
      --addons-path="$ODOO_SRC/addons,$here" --http-port="${HTTP_PORT:-18569}" "$@"
  else
    # The image's entrypoint takes the database from HOST / USER / PASSWORD and waits for it.
    docker run --rm -i --name "$net-odoo" --network "$net" -v "$here:/mnt/extra-addons:ro" \
      -v "$net-data:/var/lib/odoo" -e HOST="$net-db" -e USER=odoo -e PASSWORD=odoo "${ODOO_IMAGE:-odoo:19.0}" \
      odoo "${command[@]}" -d "$db" --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons "$@"
  fi
}
fail() { echo "FAILED: $1"; exit 1; }

# run NAME INSTALL OURS: install, test and uninstall in a database of its own.
run() {
  local name="$1" install="$2" ours="$3" db="approvals_ci_$1_$$" log="$work/$1.log" code=0 summary bad module
  made+=("$db")
  echo "== $name: $install"
  odoo "$db" -i "$install" --test-enable --test-tags="/${ours//,/,/}" --stop-after-init --log-level=test \
    </dev/null 2>&1 | tee "$log" || code=$?
  summary="$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$log" | tail -1 || true)"
  echo "summary $name: ${summary:-none}"
  [[ -n "$summary" ]] || fail "no test summary, the tests did not run (exit code $code)."
  [[ "$summary" =~ \ 0\ failed,\ 0\ error ]] || fail "tests failed."
  (( code == 0 )) || fail "Odoo stopped with exit code $code."
  bad="$(grep -E "odoo\.addons\.[a-z0-9_.]+: skipped " "$log" || true)"
  [[ -z "$bad" ]] || { echo "$bad"; fail "tests were skipped."; }
  for module in ${ours//,/ }; do
    grep -qE "odoo\.addons\.$module\.tests\..*Starting " "$log" || fail "no test of $module ran."
  done
  # Uninstalling the app takes the purchase part with it.
  odoo "$db" shell --no-http --log-level=info <<'PYTHON' >"$log" 2>&1 || { cat "$log"; fail "uninstall stopped."; }
kind = env.ref("pan_approvals.type_general")
kind.number_prefix = "CI"
request = env["pan.approval.request"].create({"name": "CI", "type_id": kind.id, "chosen_user_ids": [(4, 2)]})
env["ir.attachment"].create({"name": "a.txt", "raw": b"a", "res_model": request._name, "res_id": request.id})
request.action_submit()
assert request.number == "CI0001" and request.file_ids
env.cr.commit()
env["ir.module.module"].search([("name", "=", "pan_approvals")]).button_immediate_uninstall()
env = env(cr=env.registry.cursor())
env.cr.execute("SELECT count(*) FROM ir_module_module WHERE name LIKE 'pan_approvals%' AND state != 'uninstalled'")
left = env.cr.fetchone()[0]
for query in (
    "SELECT count(*) FROM ir_model WHERE model LIKE 'pan.approval%'",
    "SELECT count(*) FROM ir_model_fields WHERE name LIKE 'pan_approval%'",
    "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'pan_approval%'",
    "SELECT count(*) FROM mail_activity WHERE res_model LIKE 'pan.approval%'",
    "SELECT count(*) FROM mail_message WHERE model LIKE 'pan.approval%'",
    "SELECT count(*) FROM ir_attachment WHERE res_model LIKE 'pan.approval%'",
    "SELECT count(*) FROM ir_sequence WHERE code LIKE 'pan.approval%'",
):
    env.cr.execute(query)
    found = env.cr.fetchone()[0]
    if found:
        print("LEFT BEHIND", found, query)
        left += found
env.cr.close()
print("UNINSTALLED" if not left else "NOT CLEAN")
PYTHON
  bad="$(grep -E " (WARNING|ERROR|CRITICAL) |LEFT BEHIND|NOT CLEAN|Traceback|Error:" "$log" || true)"
  [[ -z "$bad" ]] && grep -q "^.*UNINSTALLED" "$log" || { echo "$bad"; tail -20 "$log"; fail "the uninstall was not clean."; }
  echo "uninstall $name: clean"
}

runs="${RUNS:-alone with}"
[[ " $runs " != *" alone "* ]] || run alone pan_approvals pan_approvals
[[ " $runs " != *" with "* ]] || run with pan_approvals,pan_approvals_purchase,hr,purchase_requisition pan_approvals,pan_approvals_purchase
