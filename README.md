# Open Approvals for Odoo Community

Ask for a yes on Odoo 19 Community: a laptop, a day at a fair, a contract. The
right people get it, approve or refuse, and later anybody involved can see who
agreed to what, and when.

**In development.** Nothing here is released yet. What the app has to do is in
[docs/DESIGN.md](docs/DESIGN.md). What was tried, and what came out, is in
[docs/SCENARIOS.md](docs/SCENARIOS.md): a line that says `todo` or `✗` there is
not proven, so do not count on it.

![Requests that wait for an answer](docs/screens/to-approve.png)

## What it does

- A manager makes an approval type on one form: which fields it asks for, who
  approves, how many of them, all at once or in order.
- An employee picks a type, fills in what it asks and presses Submit.
- Approvers get an activity, and answer from the list, the request or the
  activity, on a phone too. A refusal has a reason.
- What was submitted is locked: fields, products and files. Back to Draft
  clears the answers.
- Nobody approves their own request, unless the type allows it, and nobody
  answers for somebody else.
- With Purchase: an approved request for products becomes a request for
  quotation per vendor. The buyer chooses the product of a line that is only
  a description.
- In English and Dutch.

It is for requests people make. Approval on orders, invoices and other
documents is what the OCA's `base_tier_validation` does.

## Modules

| Module | What | Needs |
|---|---|---|
| `pan_approvals` | The app | `mail`, `product`. With Employees, the manager of the requester can approve |
| `pan_approvals_purchase` | Purchase orders from approved requests; installs itself with Purchase | `pan_approvals`, `purchase` |

## Installing

You need Odoo 19 Community, nothing from outside Odoo.

1. Get this repository on the server, branch `19.0` once there is a release,
   `main` until then.
2. Put its folder on `addons_path`, next to Odoo's own:
   `addons_path = /path/to/odoo/addons,/path/to/odoo-open-approvals`
3. Restart Odoo, choose Update Apps List, and install Approvals.

Uninstalling the app removes the requests and their history.

## Rights

| Who | Sees | Does |
|---|---|---|
| Every internal user | Their own requests and those they answer or follow | Asks; answers what waits for them, or delegates it |
| Officer | All requests of their companies | Makes a request for somebody else, cancels |
| Manager | The same | Makes types, delegates the answer of somebody else, deletes cancelled and refused requests that were never approved |

## Layout

| Path | What it is |
|---|---|
| `pan_*/` | The Odoo modules |
| `tools/ci_test.sh` | Installs the modules in fresh databases, runs their tests and uninstalls them. Docker by default; `ODOO_SRC=` for a local Odoo |
| `tools/ci_version_bump.sh` | Fails when a module changed and its version did not go up |
| `tools/e2e/run.cjs` | Asks and answers in a browser (Node, Playwright), also on a phone and with two tabs |
| `docs/DESIGN.md` | The goal, the decisions, and where the data of Enterprise goes |
| `docs/SCENARIOS.md` | What people do with it and what goes wrong, and how each was run |

## Branches

`main` is the source. `19.0` is the release branch for Odoo 19 and is what
servers install from. A release is a PR from `main` into `19.0`.

## Licence

LGPL-3.0 or later (`LICENSE`). There is no code from Odoo Enterprise in this
repository.

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.
