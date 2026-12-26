# Open Approvals: design

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

## Goal

Somebody in a small company on Odoo 19 Community asks for a yes: a day at a fair, a laptop, a
contract, a payment. The right people get it, say yes or no, and later anybody can see who agreed
to what, and when. It also takes over the requests of an Odoo that comes from Enterprise.

**Done:**
1. A manager makes an approval type (which fields, which approvers, how many must agree, in order or not)
   without developer mode; an employee asks; approvers answer on the screen, from the activity or on a
   phone; the outcome and the whole history are on the request.
2. Nobody approves for somebody else, approves their own request when the type forbids it, or
   changes a request after it was approved. Not on the screen and not over the API.
3. An approved request can become a purchase order (when Purchase is installed).
4. Migrate puts an Enterprise backup's types, requests, approvers, products, files and messages here.

## Parts

| Module | What | Licence |
|---|---|---|
| `pan_approvals` | Types, requests, approvers, screens. Depends on `mail`, `hr` only if it proves needed, `product` | LGPL-3 |
| `pan_approvals_purchase` | Installs itself with `purchase`: a request for products becomes a purchase order | LGPL-3 |

Approval on orders, invoices and other documents is not this app: OCA's `base_tier_validation` does that.

## Decisions

1. Own models with own names: `pan.approval.type`, `pan.approval.request`, `pan.approval.approver`,
   `pan.approval.line`. `approval.request` is a name others use.
2. **States:** To Submit, Submitted, Approved, Refused, Cancelled. Only the methods change a state or an
   approver's answer; `write` and `create` refuse those fields for everybody, also managers.
3. **What was approved stays.** From Submitted on, the content (fields, lines, files that count as proof) is locked;
   changing it means Back to Draft, which clears the answers and says so in the history.
4. **Who approves:** fixed people, the requester's manager (when Employees is installed), or chosen by the requester,
   each required or not; a minimum number; all at once or one after another. An approver who left the
   company is named, never skipped in silence. Delegation during absence: by hand, by a manager, in the history.
5. **Own request:** nobody answers their own, unless the type allows it.
6. One refusal refuses, unless the minimum can still be reached and no required approver refused.
7. Rights: everybody asks and sees their own and what they must answer; Approvals Officer sees all of their
   companies; Manager also sets up types. Followers read, never answer.
8. Standard words only: Approval Type, Request, Approver, Submit, Approve, Refuse, Withdraw, Cancel. Reminders are Odoo's activities.
   Asking and answering by e-mail: no answer links in mail that work without login.
9. Large numbers: 50,000 requests, 500 in one action; no loop of a query per request.

## Rules

Our fields on others' models carry `pan_`. Odoo Enterprise's code is never opened, copied or quoted: work from
this page, the public user documentation and Community's code. No code of others is copied without its licence and credit.
Public repository: no customer names. English, no em-dashes. A Python file stays under 500 lines.
