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
| `pan_approvals` | Types, requests, approvers, screens. Depends on `mail` and `product`; uses Employees when it is installed | LGPL-3 |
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
   company is named, never skipped in silence. Delegation during absence: by hand, by the approver or a manager, in
   the history.
5. **Own request:** nobody answers their own, unless the type allows it.
6. One refusal refuses, unless the minimum can still be reached and no required approver refused.
7. Rights: everybody asks and sees their own and what they must answer; Approvals Officer sees all of their
   companies; Manager also sets up types. Followers read, never answer.
8. Standard words only: Approval Type, Request, Approver, Submit, Approve, Refuse, Withdraw, Cancel. Reminders are Odoo's activities.
   Asking and answering by e-mail: no answer links in mail that work without login.
9. Large numbers: 50,000 requests, 500 in one action. Submit, the answers and Back to Draft do no query per request;
   two exceptions: a number from a prefix, and a request that becomes an order.

## Decisions made while building

What the list above left open. The rule each time: the simplest that protects the approval.

**What cannot be written**

10. The state, the number, the rules and the answers are written by our methods only. They pass an object that
    exists only inside the server, so no value sent over the API can stand in for it. This holds for managers
    and for superuser rights too. Migrate therefore loads with SQL.
11. Every method that changes a request locks its row first, and so does every change of a line or file. Of two
    at the same moment, the second starts again with what the first left.
12. The minimum, the order, "May Approve Own Requests" and the approvers are copied to the request at Submit. A later change
    of the type does not touch requests that wait. A draft has no approver lines: it shows who would be asked now.
13. All files on the request at Submit are part of it and are locked, also those from the chatter. A file added
    later is not in Files. A link does not count as a required file. A picture or file in the description must be on
    this server and belongs to the files as well; anything else the description loads is refused at Submit, because it can
    change later. A link to a page is only a link. Odoo's own preview of a PDF, and the same content written again, are
    no change.
14. Lines that Odoo writes in the history cannot be changed or deleted. What a user posts is always a comment of
    their own. Submit writes everything that was asked for in the history: every field that is filled in, the
    products, the names of the files, who is asked, and the description. When the description is the same as at the
    Submit before, it only says so.
15. A draft that was never submitted can be deleted by its requester. After Submit only a manager deletes, and only what
    is cancelled or refused: somebody may have to be forgotten. Never what was approved once, also not after it was
    taken back, cancelled or refused since.

**Who answers**

16. Own request: the one it is for, the one who made it and the one who submitted it. When the type forbids it and one
    of them is a required approver, Submit is refused; when optional, they are left out, and the minimum
    must still be reachable.
17. Approvers the requester chooses are required, or optional when the requester says so: with two optional ones
    and a minimum of one, either will do. When the type names approvers and wants one chosen, an optional one is not
    enough. They count for the minimum only when the type names nobody
    itself, so a friend cannot fill the minimum. Also not when the approver of the type is left out: Submit is refused
    then. Whether somebody counts is fixed at Submit.
18. In order: chosen by the requester first, then the manager, then those of the type. Choosing somebody the type
    names does not move them.
19. Only an Officer makes a request for somebody else. Only who made or submitted it submits it or takes it back; an
    Officer may cancel.
20. An approver who is archived, has no access to the company or is no internal user stops Submit, by name. If it
    happens while a request waits, the request says so and All Requests has the filter Approver Left.
21. An approver delegates their own answer, a Manager that of anybody: with a reason, not on a request of their own,
    and not to who made it or who is asked already. A Manager does not delegate a colleague's answer to themselves; another
    manager can.
22. Withdraw is possible after the outcome too, until it was used for an order. In order: not once a
    later one answered.
23. A refusal has a reason. An answer on many requests at once is all or nothing. A second click changes nothing.
    An answer says which Submit it saw (`submit_round`, in the context `pan_submit_rounds`). When the request went
    back to draft and was submitted again since, nothing is answered and the screen shows the new one. An answer
    over the API that does not say it is refused as well.

**Around it**

24. Employees is no dependency: the setting Employee's Manager is on the type only when it is installed. No manager
    there means Submit is refused, not skipped.
25. One notification per person per action, however many requests, in the language of that person. No links in it that
    answer without login. The history is in the language of who did it: everybody reads the same line.
    An approver follows the request from the moment they are asked, and no longer when they are asked no more
    (Back to Draft, delegated), unless they followed it already.
26. The number is given at the first Submit and kept. A prefix belongs to one type per company, also when that
    type is archived: two types would give the same number twice.
27. The eight starter types let the requester choose the approvers, because at install nobody is known. An update
    adds none: a type somebody deleted stays away. General asks little; a manager turns on more.
    The subject of a new request starts as the name of its type. When it still is, there is no description and no other
    detail, Submit asks for a subject or a description. Who has to approve is no detail.
28. Purchase: whoever buys reads the approved requests of types that create orders. One request for quotation
    per vendor. A line can be only a description: the buyer chooses the product, and the vendor when there is none,
    at Create RFQ, never another vendor than the approved one. The history says which product that was.
    A line can be left out for now: the request stays under To Order until every line is ordered. An ordered request is not taken back until its orders are cancelled.
29. A type with requests is archived, not deleted. Everything on it that decides what is asked and who approves is in its
    history when it changes: the approvers and their order, the minimum, the fields, the prefix, the company.
30. An order line remembers which approved lines it is for, also when Odoo merges orders and after the order is
    cancelled. A cancelled order does not come back when its request is not approved any more, or was ordered again.
    An alternative (Purchase Agreements) of an order is for the same approval, line by line on the product. Alternatives
    can wait next to each other; each approved line is ordered from one of them.
31. Only Submit makes the activity Approval. One that is there anyway, without a pending answer behind it or on another
    model (an automation rule), has Odoo's own buttons and can be closed.
32. After an answer the rows, the cards and the buttons of a request ignore clicks for a second, and at least half a second
    after the screen changed: the next request is under the pointer by then. The server cannot tell such a click from a
    real one, so this is in the browser only. A message says what was answered.
33. What a draft still needs is said by one method, in the yellow bar and at Submit. Another type empties the
    fields it does not ask for on the screen; over the API a value that the type does not ask for stays, and is in the history.
34. Only looking at a new request leaves no draft: Odoo saves a valid new record when the page closes or is hidden, touched or not.

## Coming from Enterprise

Column names of an Odoo 18.0 database, and where Migrate puts them. Not built or tried yet: these are the places.
Which value of a selection becomes which of ours is decided by whoever builds the load, from the data itself.

| From | To |
|---|---|
| **approval_category** | **pan.approval.type** |
| id, name, description, active, sequence, company_id | the same |
| approval_minimum | minimum |
| approver_sequence | in_order |
| manager_approval | use_manager |
| has_date, has_period, has_quantity, has_amount, has_reference, has_partner, has_location | use_date and so on |
| has_product | use_products |
| requirer_document | use_files |
| approval_type | creates_order |
| automated_sequence, sequence_code, sequence_id | number_prefix and sequence_id; empty without automated_sequence |
| has_payment_method | No place: a request has no column for a payment method, so it only asked for something nobody stored |
| **approval_category_approver** | **pan.approval.type.approver** |
| id, category_id, user_id, required, sequence | type_id for category_id, the rest the same |
| **approval_request** | **pan.approval.request** |
| id, name, reason, reference, location, partner_id, company_id, quantity, amount, date, date_start, date_end | the same |
| category_id, request_owner_id, date_confirmed | type_id, user_id, submit_date |
| request_status | state |
| **approval_approver** | **pan.approval.approver** |
| id, request_id, user_id, required, sequence | the same |
| status | state |
| company_id | No place: always the company of the request |
| **approval_product_line** | **pan.approval.line** |
| id, product_id, quantity | the same |
| approval_request_id, product_uom_id, description | request_id, uom_id, name |
| purchase_order_line_id, seller_id | purchase_line_ids (a row in pan_approval_line_purchase_rel), vendor_id (the partner of that vendor line) |
| company_id | No place: always the company of the request |
| warehouse_id | No place: an order has its own Deliver To. Migrate names the requests that had one |

After loading, `minimum` and `in_order` on the request are taken from its type, `submit_round` is 1 unless it is a draft,
and its files are put in `file_ids`. A draft gets no approver lines: they are made at Submit. Who is on
a draft and not on its type goes to `chosen_user_ids`, or to `optional_user_ids` (new in 19.0.1.3.0) when not required. `counts` on an approver line
is true: Enterprise has no column for it.

## Rules

Our fields on others' models carry `pan_`. Odoo Enterprise's code is never opened, copied or quoted: work from
this page, the public user documentation and Community's code. No code of others is copied without its licence and credit.
Public repository: no customer names. English, no em-dashes. A Python file stays under 500 lines.
