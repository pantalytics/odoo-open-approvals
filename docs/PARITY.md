# Parity with Enterprise

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.

Every feature the public Odoo 19 user documentation of
[Approvals](https://www.odoo.com/documentation/19.0/applications/hr/approvals.html) describes, against
this app. Read on 2026-12-27. Not from Enterprise's code.

`there`: it does it. `partly`: what lacks is named. `not doing`: with the reason.

## Types

| Type | State | Here |
|---|---|---|
| General Approval | partly | General; date, contact and amount. Less to fill in; a manager turns on the other fields |
| Business Trip | there | Day Off Site |
| Borrow Items | there | |
| Contract Approval | there | Contract |
| Payment Application | there | Payment |
| Car Rental Application | there | Rental Car |
| Job Referral Award | there | Referral Reward |
| Procurement | there | Purchase; the quantity is on each product |
| Create RFQ's | there | Purchase, when the Purchase app is installed |

An update of an older version adds no types: a company has its own by then.

## Requests

| Feature | State | Here |
|---|---|---|
| A card per type with New Request | there | |
| New without a type first | there | My Requests, New |
| Subject filled in with the type | there | |
| Request owner, date, period, location, contact, quantity, amount, reference | there | All but the owner off, optional or required per type; only an Officer asks for somebody else |
| Products with description and quantity | there | Also something that is no product yet |
| Description | there | |
| Approvers added by the requester | there | When the type allows it |
| The requester ticks who of them is required | there | Approvers and Optional Approvers |
| Attach documents, several at once, before and after Submit | there | What was there at Submit is locked, later files are in the chatter |
| Documents button with a count | not doing | Files are a field on the form; what is added after Submit is in the chatter |

## Answering

| Feature | State | Here |
|---|---|---|
| Approvals to Review: only what waits for me | there | To Approve |
| Approve, Refuse | there | Also many at once, and from the activity |
| Withdraw | partly | Takes back your own answer, not that of the others. Not once it was ordered, or a later approver in the order answered |
| Status per approver, in colour | there | |

## Elsewhere in Odoo

| Feature | State | Here |
|---|---|---|
| Approval rules on a button of any document (Studio) | not doing here | The OCA's `base_tier_validation` does that for orders and invoices; it is not this app |
