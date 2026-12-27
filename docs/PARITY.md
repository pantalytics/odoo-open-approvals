# Parity with Enterprise

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

Every feature the public Odoo 19 user documentation of
[Approvals](https://www.odoo.com/documentation/19.0/applications/hr/approvals.html) describes, against
this app. Read on 2026-12-27. Not from Enterprise's code.

`there`: it does it. `partly`: what lacks is named. `missing`: being built. `not doing`: with the reason.

## Types

| Type | State | Here |
|---|---|---|
| General Approval | partly | General; without period, location, reference and products |
| Business Trip | there | Day Off Site |
| Borrow Items | missing | |
| Contract Approval | there | Contract |
| Payment Application | missing | |
| Car Rental Application | missing | |
| Job Referral Award | missing | |
| Procurement | partly | Purchase; without quantity |
| Create RFQ's | partly | Create RFQs on a type; no type has it from the start |

## Requests

| Feature | State | Here |
|---|---|---|
| A card per type with New Request | there | |
| New without a type first | there | My Requests, New |
| Subject filled in with the type | missing | |
| Request owner, date, period, location, contact, quantity, amount, reference | there | Each off, optional or required per type |
| Products with description and quantity | there | Also something that is no product yet |
| Description | there | |
| Approvers added by the requester | there | When the type allows it |
| The requester ticks who of them is required | partly | Whoever the requester chooses is always required |
| Attach documents, several at once, before and after Submit | there | What was there at Submit is locked, later files are in the chatter |
| Documents button with a count | partly | The files are on the form itself |

## Answering

| Feature | State | Here |
|---|---|---|
| Approvals to Review: only what waits for me | there | To Approve |
| Approve, Refuse | there | Also many at once, and from the activity |
| Withdraw | there | Until it was used for an order |
| Status per approver, in colour | there | |

## Elsewhere in Odoo

| Feature | State | Here |
|---|---|---|
| Approval rules on a button of any document (Studio) | not doing here | The OCA's `base_tier_validation` does that for orders and invoices; it is not this app |
