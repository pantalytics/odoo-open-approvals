# Open Approvals

Approvals for Odoo 19 Community. [docs/DESIGN.md](docs/DESIGN.md) is the goal
and the decisions; read it first. One of the open apps, next to Helpdesk,
Documents and others.

## Layout

| Path | What |
|---|---|
| `pan_approvals/` | The app: types, requests, approvers, screens |
| `pan_approvals_purchase/` | A request becomes a purchase order; installs itself with `purchase` |
| `docs/SCENARIOS.md` | One line per expectation, with how it was run |
| `docs/screens/` | Screenshots, made by the e2e script |
| `tools/` | The checks below |

In `pan_approvals/models/`: `guard.py` is how our methods write what nobody
else may; `pan_approval_request.py` the fields and what is locked;
`..._approvers.py` who is asked; `..._answer.py` the buttons; `..._complete.py` what Submit needs; `..._files.py`
the files, what a description may load, and the text of the history;
`mail_activity.py` the reminder. In `pan_approvals_purchase/models/`:
`pan_approval.py` makes the orders, `purchase_order.py` keeps them linked.

## Checks

```bash
tools/ci_test.sh                  # Docker: official odoo:19.0 image, tests and uninstall, twice
RUNS=alone tools/ci_test.sh       # only without Purchase and Employees
ODOO_SRC=/path/to/odoo ODOO_PYTHON=/path/to/python tools/ci_test.sh   # no Docker
BASE_REF=origin/main tools/ci_version_bump.sh
ruff check . && ruff format --check .             # the version in .github/workflows/ci.yml
BASE=http://127.0.0.1:8069 DB=approvals node tools/e2e/run.cjs   # a running Odoo, admin/admin
```

CI does not run the e2e script: run it by hand. `SHOTS=docs/screens` makes the
screenshots too; use a fresh database for those.

## Rules

- An approval cannot be got around. Every public method and every write is open
  over the API: a new one checks for itself who calls it, and has a test in
  `tests/test_around.py`. `test_only_these_methods_answer_the_outside` lists
  them.
- The fields in `OURS` and the approver lines are written through `guard.own()`
  only. Never look at a value in the context to decide that a caller is us.
- A method that changes a request takes the row lock first (`_take`,
  `_check_draft`).
- What a request says is a normal field: it is locked after Submit by itself.
  What may change later is an exception in `_content_fields`.
- Employees and Purchase are never dependencies of `pan_approvals`.
- Fields we add to Odoo's models carry the `pan_` prefix.
- Bump `version` in a module's `__manifest__.py` on every change to it.
- A scenario in docs/SCENARIOS.md stays `todo` until it ran. README.md
  promises nothing that is not proven there.
- A test proves behaviour: it fails without the change. Never weaken or skip
  one to get green.
- A Python file stays under 500 lines.
- English for code, commits and docs. Short, standard Odoo words on the
  screen. No em-dashes in user-facing text. Public repository: no customer
  names, hosts, personal data or secrets.

## Odoo Enterprise's code

Odoo Enterprise's code is confidential: never open, search, copy, quote or
summarize it, even if you can reach it. That covers `odoo/enterprise`, `+e`
source archives, the files of an Enterprise database or container, and pieces
of it in a chat, issue or search result. The same goes for another vendor's
app for the same job.

Work from Odoo's public documentation (note the page and the date in
`docs/PARITY.md`), Community's code, OCA code within its licence and with
credit, and what users say they need. Names and types of fields in a database
that is migrated are for the migration only.

If you did see some of it: stop, change nothing in this repository, and report
what you saw. Never remove a `Claude-Session` line from a commit.
