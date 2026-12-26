# Scenarios

What people in a small company do with this app, and what goes wrong. One line is one expectation
somebody can check. `must`: a user leaves over it, or an approval is worth nothing without it.
The last column says how each was run:

- `todo`: not run yet
- `unit`: an Odoo test, with its name
- `browser`: `tools/e2e/run.cjs`, with the number of the check
- `hand`: run once on a lab database, not kept as a script
- `✗`: does not do what is expected, with the reason

Where an expectation comes from: docs/DESIGN.md, the public Odoo 19 user documentation of
Approvals, and what a small company expects of a yes.

## Setting up

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| B01 | Manager | Makes an approval type on one form: which fields, who answers, how many | Saved without developer mode; the type is a tile for every employee | must | browser E01, E04; unit test_made_on_one_form |
| B02 | Manager | Opens the app right after installing | Four types: General, Purchase, Day Off Site, Contract; no requests | must | unit test_starter_types |
| B03 | Manager | Asks for a minimum that the named approvers cannot reach | Refused when saving, in words | | unit test_minimum_that_cannot_be_reached |
| B04 | Manager | Names a portal user as approver | Refused | | unit test_portal_user_is_no_approver |
| B05 | Manager | Changes the type while requests are waiting: lower minimum, other approver | A submitted request keeps what it was submitted under | must | unit test_submitted_requests_keep_the_old_rules |
| B07 | Manager | Archives a type | No longer a tile; its requests stay; a draft of it cannot be submitted | | unit test_archived_and_used_type |
| B09 | Manager | Fills in a number prefix | A request gets the next number when it is submitted first, and keeps it | | unit test_numbers |

## Asking

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| E01 | Employee | Opens Approvals | Sees the types as tiles, New Request on each | must | browser E03 |
| E02 | Employee | Asks: tile, subject, amount, Submit | Submitted in under a minute; sees who has to answer | must | browser E04; unit test_from_tile_to_submitted |
| E03 | Employee | Submits without a required field, file or product, or with a period or amount that cannot be | Refused, names every one | must | unit test_everything_missing_is_named, test_values_that_cannot_be; browser E07 |
| E04 | Employee | Adds a file before the request was saved | The file is on the request; approvers can open it | must | browser E04; unit test_file_from_before_the_first_save, test_who_reads |
| E06 | Employee | Type lets them choose approvers and they choose nobody | Refused: choose an approver | must | unit test_choose_approvers; browser E08 |
| E07 | Employee | Looks at My Requests | Only their own, with the state | must | unit test_my_requests |
| E08 | Employee | Changes their mind before the answer | Cancel; approvers have nothing left to do | | unit test_cancel |
| E09 | Employee | Request is refused, fixes it and submits again | Back to Draft, change, Submit; same number; everybody answers again | must | unit test_refused_and_again, test_back_to_draft_opens_and_clears |
| E10 | Employee | Gets the outcome | A notification with who approved or refused, and why refused | must | unit test_outcome_is_told |
| E11 | Employee | Deletes a draft that was never submitted | Gone; a request that was submitted once cannot be deleted by anybody | must | unit test_delete_and_duplicate |

## Answering

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| A01 | Approver | Opens To Approve | Exactly the requests that wait for them now | must | unit test_to_approve_is_what_waits_for_me; browser E10 |
| A02 | Approver | Approves from the form, the list, the activity | Same result each time | must | browser E11, E13 to E16 |
| A03 | Approver | Refuses | Asked for a reason; it is on the request | must | unit test_refuse_asks_for_a_reason; browser E12 |
| A04 | Approver | Minimum of two, one approved | Still Submitted; Approved after the second | must | unit test_minimum |
| A05 | Approver | Required approver has not answered, minimum is reached | Still Submitted | must | unit test_required |
| A06 | Approver | Approvers in order: second one looks | Not in their list and cannot answer until the first did | must | unit test_in_order |
| A07 | Approver | Optional approver refuses, minimum can still be reached | Not refused yet | | unit test_refusal |
| A08 | Approver | Required approver refuses, or the minimum can no longer be reached | Refused | must | unit test_refusal |
| A09 | Approver | Withdraws their answer | Waits for them again; the request is Submitted; in the history. Refused when a later approver in the order answered already | | unit test_withdraw, test_withdraw_in_order |
| A11 | Approver | Marks the activity as done, or deletes or reassigns it, without an answer | Refused; the request keeps waiting for them | | unit test_reminder_stays_until_the_answer |

## Getting around it

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| X01 | Employee | Writes or creates with a state, a number, an answer or a minimum over RPC, also with default values in the context | Refused, also for a manager and with superuser rights | must | unit test_state_and_answers_are_not_written, test_created_as_approved |
| X02 | Employee | Creates, changes or deletes an approver line over RPC | Refused, also for a manager | must | unit test_approver_lines |
| X03 | Employee | Changes amount, lines, files, type or approvers after Submit, on the request or directly on the line or file | Refused | must | unit test_content; browser E05 |
| X04 | Employee | Deletes or replaces a file by the attachment itself or by the chatter | Refused | must | unit test_content, test_deleting_the_message_does_not_delete_the_file, test_files_and_methods |
| X05 | Employee | Moves a line of a draft onto a submitted request, or away from it | Refused | must | unit test_line_moved_between_requests; browser C04 |
| X06 | Employee | Approves their own request: as approver, as the one who made it for somebody else, by delegation | Refused, unless the type allows it | must | unit the tests test_own_request_*, test_made_for_a_colleague, test_wizards_with_ids_of_others |
| X07 | Employee | Makes a request in the name of a colleague | Refused; an officer can, and then cannot answer it | must | unit test_made_for_a_colleague |
| X08 | Colleague | Calls Approve for somebody else, or makes a Refuse, Delegate or answer wizard with other ids | Refused; nothing of the batch is kept | must | unit test_answer_for_somebody_else, test_wizards_with_ids_of_others, test_batch_is_all_or_nothing |
| X09 | Employee | Imports a file with states, or uses mass edit | Refused as in X01 and X03 | must | unit test_import_and_mass_edit |
| X10 | Employee | Changes or deletes the history, or writes a line in it as somebody else | Refused; a comment stays a comment of its own author | must | unit test_lines_stay, test_forged_line, test_comment_of_the_author |
| X11 | Employee | Submits a request of a colleague, or takes it back or cancels it | Refused | must | unit test_request_of_a_colleague |
| X12 | Employee | Attaches a file they cannot read by its id | Refused | must | unit test_file_somebody_cannot_read |
| X13 | Employee | Reads requests, lines, approvers or files of others over RPC | Not found or refused | must | unit test_who_reads, test_approver_does_not_see_a_draft |
| X14 | Follower | Opens a request they follow | Can read and comment, cannot answer or change | must | unit test_follower_reads_and_comments |
| X15 | Employee | Puts a picture from another website in the description, to change it later | Refused at Submit | | unit test_picture_from_elsewhere |
| X16 | Employee | Guesses a private method over RPC, or passes our internal context key | Refused | must | unit test_our_context_key_from_outside, test_only_these_methods_answer_the_outside, test_files_and_methods |

## Absence and people who leave

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| L01 | Manager | Approver is ill: gives the answer to somebody else | The new one is asked; old and new name in the history | must | unit test_delegate, test_delegate_that_cannot_be |
| L02 | Officer, approver, requester | Tries the same | Refused | must | unit test_wizards_with_ids_of_others |
| L03 | Employee | Submits while an approver on the type is archived | Refused, names who | must | unit test_approver_left_before |
| L04 | Manager | Approver is archived while a request waits | The request says who cannot answer; All Requests has a filter for it | must | unit test_approver_left_while_waiting |
| L05 | Employee | Type asks the manager, and the employee has none | Refused, says so | | unit test_manager_without_employees, test_manager_from_employees |

## Rights and companies

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| R01 | Officer | Opens All Requests | All of the companies they may see; cannot answer for others | must | unit test_who_reads, test_answer_for_somebody_else, test_companies |
| R02 | Officer | Cancels a request of somebody who left | Cancelled; the requester is told | | unit test_officer_cancels |
| R03 | Employee | Opens Configuration or a type over RPC to change it | Not there; refused | | unit test_types_are_the_managers; browser E03 |
| R04 | User of company A | Looks for requests and types of company B | Not there | must | unit test_companies |
| R05 | Employee | Chooses an approver who has no access to that company | Refused, names who | | unit test_companies |
| R06 | Portal user | Any of it over RPC | Refused | | unit test_portal |

## Clumsy, two tabs, phone, large numbers

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| C01 | Approver | Double click on Approve | One answer, one line in the history | must | browser E15; unit test_double_click_and_old_tab |
| C02 | Approver | Approves in one tab, then refuses in an old tab | Refused in words; the first answer stays | must | browser C01; unit test_double_click_and_old_tab |
| C03 | Two approvers | Answer in the same second | Both count; the outcome is right | must | browser C03, ten times |
| C04 | Employee | Saves in an old tab after submitting in another | Refused; nothing changes | must | browser C02 |
| C05 | Employee | Asks on a phone, 390 wide | Tile, fields and Submit without scrolling sideways | must | browser P01. Odoo's own chatter buttons are wider than 390, as on its other forms |
| C06 | Approver | Answers on a phone, 390 wide | Approve and Refuse are on the first screen | must | browser P02. On the form Refuse is behind the menu next to Approve, and in the activity |
| C07 | Approver | Approves 500 requests in one action | Within seconds; the number of queries does not follow the number of requests | must | unit test_queries_do_not_follow_the_number; hand: 0.7 s and 59 queries for 500 |
| C08 | Officer | Opens All Requests with 50,000 requests | Within a few seconds | | hand: 50,536 requests, the list in 0.03 s, To Approve with 16,667 waiting in 0.7 s, on the server without the browser |

## Purchase

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| P01 | Buyer | Creates the order of an approved request for products | One request for quotation per vendor, linked both ways | must | unit test_order; browser O01 |
| P02 | Buyer | A product has no vendor | Asked for the vendor | | unit test_vendor_is_asked_for; browser O01 |
| P03 | Buyer | Clicks twice, or in two tabs | One order | must | unit test_order; browser O02 |
| P04 | Buyer | Request is not approved | Refused, also over RPC | must | unit test_not_approved |
| P05 | Requester, approver | Takes back or withdraws after the order was made | Refused until the order is cancelled | must | unit test_ordered_is_not_taken_back |
| P06 | Employee without Purchase | Calls Create RFQ over RPC | Refused | must | unit test_without_purchase_rights |

## Install, removal, coming from Enterprise

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| I01 | Administrator | Installs and uninstalls both modules | No error in the log; orders, contacts and products stay | must | tools/ci_test.sh, both modules and the app alone; hand: orders, contacts and products counted before and after |
| I03 | Manager | Opens the types and requests that came from Enterprise | Everything in docs/DESIGN.md's table is there | must | todo: the table is there, Migrate's part is not built |
