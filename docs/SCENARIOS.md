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
| B01 | Manager | Makes an approval type on one form: which fields, who answers, how many | Saved without developer mode; the type is a tile for every employee | must | todo |
| B02 | Manager | Opens the app right after installing | Four types: General, Purchase, Day Off Site, Contract; no requests | must | todo |
| B03 | Manager | Asks for a minimum that the named approvers cannot reach | Refused when saving, in words | | todo |
| B04 | Manager | Names a portal user as approver | Refused | | todo |
| B05 | Manager | Changes the type while requests are waiting: lower minimum, other approver | A submitted request keeps what it was submitted under | must | todo |
| B06 | Manager | Turns off Amount after requests used it | Old requests still show their amount | | todo |
| B07 | Manager | Archives a type | No longer a tile; its requests stay; a draft of it cannot be submitted | | todo |
| B08 | Manager | Deletes a type with requests | Refused | | todo |
| B09 | Manager | Fills in a number prefix | A request gets the next number when it is submitted first, and keeps it | | todo |

## Asking

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| E01 | Employee | Opens Approvals | Sees the types as tiles, New Request on each | must | todo |
| E02 | Employee | Asks: tile, subject, amount, Submit | Submitted in under a minute; sees who has to answer | must | todo |
| E03 | Employee | Submits without a required field, file or product | Refused, names every one that is missing | must | todo |
| E04 | Employee | Adds a file before the request was saved | The file is on the request; approvers can open it | must | todo |
| E05 | Employee | Submits, end date before start date, or a negative amount | Refused | | todo |
| E06 | Employee | Type lets them choose approvers and they choose nobody | Refused: choose an approver | must | todo |
| E07 | Employee | Looks at My Requests | Only their own, with the state | must | todo |
| E08 | Employee | Changes their mind before the answer | Cancel; approvers have nothing left to do | | todo |
| E09 | Employee | Request is refused, fixes it and submits again | Back to Draft, change, Submit; same number; everybody answers again | must | todo |
| E10 | Employee | Gets the outcome | A notification with who approved or refused, and why refused | must | todo |
| E11 | Employee | Deletes a draft that was never submitted | Gone; a request that was submitted once cannot be deleted by anybody | must | todo |
| E12 | Employee | Duplicates an approved request | A draft without answers, number or files | | todo |

## Answering

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| A01 | Approver | Opens To Approve | Exactly the requests that wait for them now | must | todo |
| A02 | Approver | Approves from the form, the list, the activity | Same result each time | must | todo |
| A03 | Approver | Refuses | Asked for a reason; it is on the request | must | todo |
| A04 | Approver | Minimum of two, one approved | Still Submitted; Approved after the second | must | todo |
| A05 | Approver | Required approver has not answered, minimum is reached | Still Submitted | must | todo |
| A06 | Approver | Approvers in order: second one looks | Not in their list and cannot answer until the first did | must | todo |
| A07 | Approver | Optional approver refuses, minimum can still be reached | Not refused yet | | todo |
| A08 | Approver | Required approver refuses, or the minimum can no longer be reached | Refused | must | todo |
| A09 | Approver | Withdraws their answer | Waits for them again; the request is Submitted; in the history | | todo |
| A10 | Approver | In order, withdraws after a later approver answered | Refused, with the name of who answered after | | todo |
| A11 | Approver | Marks the activity as done, or deletes or reassigns it, without an answer | Refused; the request keeps waiting for them | | todo |
| A12 | Approver | Asks something in the chatter | Requester is notified; the request keeps waiting | | todo |
| A13 | Approver | Is named by the type and is also the requester's manager or chosen | Asked once | | todo |

## Getting around it

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| X01 | Employee | Writes or creates with a state, a number, an answer or a minimum over RPC, also with default values in the context | Refused, also for a manager and with superuser rights | must | todo |
| X02 | Employee | Creates, changes or deletes an approver line over RPC | Refused, also for a manager | must | todo |
| X03 | Employee | Changes amount, lines, files, type or approvers after Submit, on the request or directly on the line or file | Refused | must | todo |
| X04 | Employee | Deletes or replaces a file by the attachment itself or by the chatter | Refused | must | todo |
| X05 | Employee | Moves a line of a draft onto a submitted request, or away from it | Refused | must | todo |
| X06 | Employee | Approves their own request: as approver, as the one who made it for somebody else, by delegation | Refused, unless the type allows it | must | todo |
| X07 | Employee | Makes a request in the name of a colleague | Refused; an officer can, and then cannot answer it | must | todo |
| X08 | Colleague | Calls Approve for somebody else, or makes a Refuse, Delegate or answer wizard with other ids | Refused; nothing of the batch is kept | must | todo |
| X09 | Employee | Imports a file with states, or uses mass edit | Refused as in X01 and X03 | must | todo |
| X10 | Employee | Changes or deletes the history, or writes a line in it as somebody else | Refused; a comment stays a comment of its own author | must | todo |
| X11 | Employee | Submits a request of a colleague, or takes it back or cancels it | Refused | must | todo |
| X12 | Employee | Attaches a file they cannot read by its id | Refused | must | todo |
| X13 | Employee | Reads requests, lines, approvers or files of others over RPC | Not found or refused | must | todo |
| X14 | Follower | Opens a request they follow | Can read and comment, cannot answer or change | must | todo |
| X15 | Employee | Puts a picture from another website in the description, to change it later | Refused at Submit | | todo |
| X16 | Employee | Guesses a private method over RPC, or passes our internal context key | Refused | must | todo |

## Absence and people who leave

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| L01 | Manager | Approver is ill: gives the answer to somebody else | The new one is asked; old and new name in the history | must | todo |
| L02 | Officer, approver, requester | Tries the same | Refused | must | todo |
| L03 | Employee | Submits while an approver on the type is archived | Refused, names who | must | todo |
| L04 | Manager | Approver is archived while a request waits | The request says who cannot answer; All Requests has a filter for it | must | todo |
| L05 | Employee | Type asks the manager, and the employee has none | Refused, says so | | todo |

## Rights and companies

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| R01 | Officer | Opens All Requests | All of the companies they may see; cannot answer for others | must | todo |
| R02 | Officer | Cancels a request of somebody who left | Cancelled; the requester is told | | todo |
| R03 | Employee | Opens Configuration or a type over RPC to change it | Not there; refused | | todo |
| R04 | User of company A | Looks for requests and types of company B | Not there | must | todo |
| R05 | Employee | Chooses an approver who has no access to that company | Refused, names who | | todo |
| R06 | Portal user | Any of it over RPC | Refused | | todo |

## Clumsy, two tabs, phone, large numbers

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| C01 | Approver | Double click on Approve | One answer, one line in the history | must | todo |
| C02 | Approver | Approves in one tab, then refuses in an old tab | Refused in words; the first answer stays | must | todo |
| C03 | Two approvers | Answer in the same second | Both count; the outcome is right | must | todo |
| C04 | Employee | Saves in an old tab after submitting in another | Refused; nothing changes | must | todo |
| C05 | Employee | Asks on a phone, 390 wide | Tile, fields and Submit without scrolling sideways | must | todo |
| C06 | Approver | Answers on a phone, 390 wide | Approve and Refuse are on the first screen | must | todo |
| C07 | Approver | Approves 500 requests in one action | Within seconds; the number of queries does not follow the number of requests | must | todo |
| C08 | Officer | Opens All Requests with 50,000 requests | Within a few seconds | | todo |

## Purchase

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| P01 | Buyer | Creates the order of an approved request for products | One request for quotation per vendor, linked both ways | must | todo |
| P02 | Buyer | A product has no vendor | Asked for the vendor | | todo |
| P03 | Buyer | Clicks twice, or in two tabs | One order | must | todo |
| P04 | Buyer | Request is not approved | Refused, also over RPC | must | todo |
| P05 | Requester, approver | Takes back or withdraws after the order was made | Refused until the order is cancelled | must | todo |
| P06 | Employee without Purchase | Calls Create RFQ over RPC | Refused | must | todo |

## Install, removal, coming from Enterprise

| Id | Who | What | Expected | Must | How |
|---|---|---|---|---|---|
| I01 | Administrator | Installs and uninstalls both modules | No error in the log; orders, contacts and products stay | must | todo |
| I02 | Administrator | Uninstalls Purchase only | Requests stay | | todo |
| I03 | Manager | Opens the types and requests that came from Enterprise | Everything in docs/DESIGN.md's table is there | must | todo |
| I04 | Administrator | Makes a neutralized copy | The app itself sends nothing there by a job; there is none | | todo |
