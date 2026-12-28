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
| B02 | Manager | Opens the app right after installing | Eight types: General, Purchase, Business Trip, Contract, Borrow Items, Payment, Rental Car, Referral Reward; no requests | must | unit test_starter_types |
| B03 | Manager | Asks for a minimum that the named approvers cannot reach | Refused when saving, in words | | unit test_minimum_that_cannot_be_reached |
| B04 | Manager | Names a portal user as approver | Refused | | unit test_portal_user_is_no_approver |
| B05 | Manager | Changes the type while requests are waiting: lower minimum, other approver | A submitted request keeps what it was submitted under | must | unit test_submitted_requests_keep_the_old_rules |
| B07 | Manager | Archives a type | No longer a tile; its requests stay; a draft of it cannot be submitted | | unit test_archived_and_used_type |
| B09 | Manager | Fills in a number prefix | A request gets the next number when it is submitted first, and keeps it. A prefix that another type of the company has is refused; a duplicate of a type has none | | unit test_numbers, test_prefix_is_used_once |
| B10 | Manager | Looks at the history of a type | Who approves, in which order, the fields, the prefix and the company, when they changed and by whom | | unit test_who_may_approve_is_in_the_history, test_rules_are_in_the_history |

## Asking

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| E01 | Employee | Opens Approvals | Sees the types as tiles, New Request on each | must | browser E03 |
| E02 | Employee | Asks: tile, subject, amount, Submit | Submitted in under a minute; sees who has to answer, and how many | must | browser E04; unit test_from_tile_to_submitted, test_draft_shows_who_would_be_asked_now, test_approvals_needed |
| E03 | Employee | Submits without a required field, file or product, or with a period or amount that cannot be | Refused, names every one; of a period that is half filled in, which half | must | unit test_everything_missing_is_named, test_half_a_period, test_values_that_cannot_be; browser E07 |
| E04 | Employee | Adds a file before the request was saved | The file is on the request; approvers can open it | must | browser E04; unit test_file_from_before_the_first_save, test_who_reads |
| E06 | Employee | Type lets them choose approvers and they choose nobody | Refused: choose an approver | must | unit test_choose_approvers; browser E08 |
| E15 | Employee | Names two optional approvers | Either of them will do; next to a required one that one decides, and next to approvers of the type they do not count | | unit test_optional_approvers, test_optional_friend_does_not_count, test_optional_is_no_way_around_choosing, test_history_says_who_was_optional |
| E16 | Employee | Opens New Request, or changes the type of a draft | The subject is the name of the type, until somebody writes their own | | unit test_subject_starts_as_the_type |
| E07 | Employee | Looks at My Requests | Only their own, with the state | must | unit test_my_requests |
| E08 | Employee | Changes their mind before the answer | Cancel; approvers have nothing left to do | | unit test_cancel |
| E09 | Employee | Request is refused, fixes it and submits again | Back to Draft, change, Submit; same number; everybody answers again | must | unit test_refused_and_again, test_back_to_draft_opens_and_clears |
| E10 | Employee | Gets the outcome | A notification with who approved or refused, and why refused | must | unit test_outcome_is_told |
| E11 | Employee | Deletes a draft that was never submitted | Gone; what was submitted once they cannot delete | must | unit test_delete_and_duplicate |
| E12 | Employee | Pastes a picture in the description, submits, and duplicates the request | The picture is part of the request; the duplicate has its own | | unit test_file_in_the_description, test_duplicate_has_its_own_pictures |
| E13 | Employee | Presses New on My Requests | No fields that depend on the type before a type is chosen | | browser E19 |
| E14 | Employee | Works in Dutch | Every text of the app is Dutch, and so is the notification, also when the approver works in English | | unit test_every_text_has_dutch, test_message_in_the_language_of_who_gets_it |
| E17 | Employee | Opens a type that asks for things | The yellow bar names what is still needed, and stops when it is there; the same words as the refusal | | unit test_form_says_what_is_still_needed; browser H08 |
| E18 | Employee | Submits a type as it opened: no subject of their own, no description, nothing filled in | Refused, asks for a subject or a description. Any detail is enough | | unit test_request_that_says_nothing |
| E19 | Employee | Types something in Product that is no product | It is the description of the line. On a phone Odoo opens its own product search there, where nothing can be typed on the line. Part of a name and Tab picks the product, with its own description | | browser H09, H12 |
| E20 | Employee | Opens a type, touches nothing and goes to another address, or locks the phone | No draft is left; what was typed is kept | | browser H07, H11 |
| E21 | Employee | Changes the type of a draft | What the new type does not ask for is emptied; products and files stay, in sight | | unit test_another_type_empties_what_it_does_not_ask |

## Answering

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| A01 | Approver | Opens To Approve | Exactly the requests that wait for them now | must | unit test_to_approve_is_what_waits_for_me; browser E10 |
| A02 | Approver | Approves from the form, the list, the activity | Same result each time | must | browser E11, E13 to E16 |
| A03 | Approver | Refuses | Asked for a reason; it is on the request. Only spaces is no reason. The same from the activity in the chatter, in the list and on a phone | must | unit test_refuse_asks_for_a_reason, test_actions_have_views; browser E12, H04 to H06 |
| A04 | Approver | Minimum of two, one approved | Still Submitted; Approved after the second | must | unit test_minimum |
| A05 | Approver | Required approver has not answered, minimum is reached | Still Submitted | must | unit test_required |
| A06 | Approver | Approvers in order: second one looks | Not in their list and cannot answer until the first did | must | unit test_in_order |
| A07 | Approver | Optional approver refuses, minimum can still be reached | Not refused yet | | unit test_refusal |
| A08 | Approver | Required approver refuses, or the minimum can no longer be reached | Refused | must | unit test_refusal |
| A09 | Approver | Withdraws their answer | Waits for them again; the request is Submitted; in the history. Refused when a later approver in the order answered already | | unit test_withdraw, test_withdraw_in_order |
| A11 | Approver | Marks the activity as done, or deletes or reassigns it, without an answer | Refused; the request keeps waiting for them | | unit test_reminder_stays_until_the_answer |
| A12 | Approver | Answers on a screen that is older than the request: it went back to draft, was changed and submitted again | Nothing is answered; is told so and sees the new one. On the form, the activity, the list, the card and in a Refuse window that was open | must | browser C06; unit test_changed_after_it_was_opened, test_answer_that_does_not_say_what_it_saw |
| A13 | Approver | Looks for what they answered before | To Approve, filter Answered by Me | | browser E20 |
| A14 | Approver | Reads a request after it went back to draft | Refused, unless they followed it already | | unit test_approver_does_not_follow_the_draft |
| A15 | Approver | Opens a request with a PDF | Odoo makes its preview; no error | must | browser E04, E18; unit test_what_odoo_writes_by_itself |

## Getting around it

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| X01 | Employee | Writes or creates with a state, a number, an answer or a minimum over RPC, also with default values in the context | Refused, also for a manager and with superuser rights | must | unit test_state_and_answers_are_not_written, test_created_as_approved |
| X02 | Employee | Creates, changes or deletes an approver line over RPC | Refused, also for a manager | must | unit test_approver_lines |
| X03 | Employee | Changes amount, lines, files, type or approvers after Submit, on the request or directly on the line or file | Refused. After Back to Draft and a new Submit, the history says what was asked for each time, without what is empty or did not change in the description | must | unit test_content, test_history_says_what_was_asked, test_history_is_short; browser E05 |
| X04 | Employee | Deletes or replaces a file by the attachment itself or by the chatter | Refused | must | unit test_content, test_deleting_the_message_does_not_delete_the_file, test_files_and_methods, test_file_in_the_description |
| X05 | Employee | Moves a line onto another request, also a draft of a colleague; or moves a request to a company they are not in | Refused | must | unit test_line_moved_between_requests, test_companies; browser C04 |
| X06 | Employee | Approves their own request: as approver, as the one who made it for somebody else, by delegation | Refused, unless the type allows it | must | unit the tests test_own_request_*, test_made_for_a_colleague, test_wizards_with_ids_of_others |
| X07 | Employee | Makes a request in the name of a colleague | Refused; an officer can, and then cannot answer it | must | unit test_made_for_a_colleague |
| X08 | Colleague | Calls Approve for somebody else, or makes a Refuse, Delegate or answer wizard with other ids | Refused; nothing of the batch is kept | must | unit test_answer_for_somebody_else, test_wizards_with_ids_of_others, test_batch_is_all_or_nothing |
| X09 | Employee | Imports a file with states, or uses mass edit | Refused as in X01 and X03 | must | unit test_import_and_mass_edit |
| X10 | Employee | Changes or deletes the history, or writes a line in it as somebody else | Refused; a comment stays a comment of its own author | must | unit test_lines_stay, test_forged_line, test_comment_of_the_author |
| X11 | Employee | Submits a request of a colleague, or takes it back or cancels it | Refused | must | unit test_request_of_a_colleague |
| X12 | Employee | Attaches a file they cannot read by its id | Refused | must | unit test_file_somebody_cannot_read |
| X13 | Employee | Reads requests, lines, approvers or files of others over RPC | Not found or refused | must | unit test_who_reads, test_approver_does_not_see_a_draft |
| X14 | Follower | Opens a request they follow | Can read and comment, cannot answer or change | must | unit test_follower_reads_and_comments |
| X15 | Employee | Puts something in the description that can change later: a picture or video from another website, in a style, by a path that goes up, a file of a colleague | Refused at Submit, says what | must | unit test_picture_from_elsewhere, test_what_can_change_later_is_refused |
| X16 | Employee | Guesses a private method over RPC, or passes our internal context key | Refused | must | unit test_our_context_key_from_outside, test_only_these_methods_answer_the_outside, test_files_and_methods |
| X17 | Employee | Is the only approver of the type, asks, and chooses a friend | Refused: the friend does not count for the type | must | unit test_friend_instead_of_the_types_approver, test_friend_on_top_of_the_types_approvers |
| X18 | Employee | Makes an Approval activity by hand for a colleague | Refused | | unit test_activity_made_by_hand |
| X19 | Administrator | An automation rule makes an Approval activity, on a request or on a contact | The record opens; it has Odoo's own buttons, not Approve and Refuse | | unit test_activity_that_a_rule_made; browser E23 |

## Absence and people who leave

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| L01 | Manager | Approver is ill: gives the answer to somebody else | The new one is asked; old and new name in the history | must | unit test_delegate, test_delegate_that_cannot_be |
| L02 | Officer, requester, colleague | Tries the same | Refused | must | unit test_wizards_with_ids_of_others |
| L03 | Employee | Submits while an approver on the type is archived | Refused, names who | must | unit test_approver_left_before |
| L04 | Manager | Approver is archived while a request waits | The request says who cannot answer; All Requests has a filter for it | must | unit test_approver_left_while_waiting |
| L05 | Employee | Type asks the manager, and the employee has none | Refused, says so | | unit test_manager_without_employees, test_manager_from_employees |
| L06 | Approver | Goes on holiday: delegates their own answer | The new one is asked; they do not see the request any more. Not to the requester or somebody who is asked already | | unit test_approver_delegates_their_own_answer; browser E21 |
| L07 | Manager | Delegates the answer of a colleague to themselves | Refused; another manager can | must | unit test_manager_does_not_take_the_answer |
| L08 | Employee | Chose an approver who is archived before Submit | Refused, names who | | unit test_chosen_approver_who_left |
| L09 | Manager | Approver loses the company of a request that waits | They cannot read or answer it; the request says so | must | unit test_approver_loses_the_company |

## Rights and companies

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| R01 | Officer | Opens All Requests | All of the companies they may see; cannot answer for others | must | unit test_who_reads, test_answer_for_somebody_else, test_companies |
| R02 | Officer | Cancels a request of somebody who left | Cancelled; the requester is told | | unit test_officer_cancels |
| R07 | Manager | Deletes a cancelled or refused request of somebody who has to be forgotten | Gone with its history; one that was ever approved, or by an officer, is refused | must | unit test_delete_and_duplicate |
| R08 | Manager | Looks for the requests of one approver, or of a period | Types a name in the search; filter Decided On | | browser E22 |
| R03 | Employee | Opens Configuration or a type over RPC to change it | Not there; refused | | unit test_types_are_the_managers; browser E03 |
| R04 | User of company A | Looks for requests and types of company B | Not there | must | unit test_companies |
| R05 | Employee | Chooses an approver who has no access to that company | Refused, names who | | unit test_companies |
| R06 | Portal user | Any of it over RPC | Refused | | unit test_portal |

## Clumsy, two tabs, phone, large numbers

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| C01 | Approver | Double click on Approve | One answer, one line in the history | must | browser E15; unit test_double_click_and_old_tab |
| C02 | Approver | Approves in one tab, then refuses in an old tab | Refused in words; the first answer stays | must | browser C01; unit test_double_click_and_old_tab |
| C03 | Two approvers | Answer in the same second | Both count; the outcome is right | must | browser C03, ten times; unit test_two_answers_at_once, test_one_waits_for_the_other |
| C04 | Employee | Saves in an old tab after submitting in another | Refused; nothing changes | must | browser C02 |
| C05 | Employee | Asks on a phone, 390 wide | Tile, fields and Submit without scrolling sideways | must | browser P01. Odoo's own chatter buttons are wider than 390, as on its other forms |
| C06 | Approver | Answers on a phone, 390 wide | Approve and Refuse are on the first screen | must | browser P02. On the form Refuse is behind the menu next to Approve, and in the activity |
| C07 | Approver | Approves 500 requests in one action | Within seconds; the number of queries does not follow the number of requests | must | unit test_queries_do_not_follow_the_number (Submit and Back to Draft too); hand: 0.6 s and 60 queries for 500, Back to Draft 43; Submit 608, because each takes a number |
| C08 | Officer | Opens All Requests with 50,000 requests | Within a few seconds | | hand: 50,500 requests, the list in 0.03 s, To Approve with 16,667 waiting in 1.0 s, on the server without the browser |
| C09 | Approver | Clicks again half a second after Approve, in the list or on a card | The next request is not answered and nothing opens; a message says what was answered. At a normal pace each row is answered, and rows can be ticked at once | must | browser H01 to H03, H13; unit test_says_what_was_answered; hand: the same on a server that takes 1.5 s |

## Purchase

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| P01 | Buyer | Creates the order of an approved request for products | One request for quotation per vendor, linked both ways | must | unit test_order; browser O01 |
| P02 | Buyer | A product has no vendor | Asked for the vendor | | unit test_vendor_is_asked_for; browser O01 |
| P03 | Buyer | Clicks twice, or in two tabs | One order | must | unit test_order; browser O02 |
| P04 | Buyer | Request is not approved | Refused, also over RPC | must | unit test_not_approved |
| P05 | Requester, approver | Takes back or withdraws after the order was made | Refused until the order is cancelled | must | unit test_ordered_is_not_taken_back |
| P06 | Employee without Purchase | Calls Create RFQ over RPC | Refused | must | unit test_without_purchase_rights |
| P07 | Employee | Asks for something that is no product yet | Submitted with a description only; the buyer chooses the product at Create RFQ | must | unit test_line_that_is_only_described; browser O04 |
| P08 | Buyer | Merges RFQs of several requests | Each request is ordered once, on the order that stays | must | unit test_merged_orders, test_merged_order_with_the_same_product_twice |
| P09 | Buyer | Cancels an RFQ, orders again, and sets the first one back to RFQ or confirms it | Refused: it would be ordered twice | must | unit test_cancelled_order_comes_back |
| P10 | Buyer | Sets a cancelled order back while its request is a draft again or refused | Refused | must | unit test_order_of_a_request_that_is_not_approved_any_more |
| P11 | Buyer | Makes an alternative of the RFQ (Purchase Agreements), confirms that one and cancels the first | Ordered once; confirming both is refused, also by a quantity afterwards | must | unit test_alternative_is_ordered_instead, test_one_of_the_alternatives |
| P12 | Buyer | Wants another vendor than the approved one in Create RFQ | Read-only: only what is missing is asked | | unit test_vendor_that_was_approved |
| P13 | Buyer | One line is no product yet | Leave Out: the others are ordered, the request stays under To Order for this line, the history says it; nothing is ordered twice | must | unit test_line_that_is_left_out; browser O05 |

## Install, removal, coming from Enterprise

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| I01 | Administrator | Installs and uninstalls both modules | No error in the log; the numbers of the types are gone too; orders, contacts and products stay | must | tools/ci_test.sh, both modules and the app alone; hand: orders, contacts and products counted before and after |
| I04 | Administrator | Updates from 19.0.1.2.0 with a draft, a waiting and an approved request, and a deleted starter type | Requests go on where they were; the deleted type stays away | must | hand |
| I03 | Manager | Opens the types and requests that came from Enterprise | Everything in docs/DESIGN.md's table is there | must | todo: the table is there, Migrate's part is not built |
