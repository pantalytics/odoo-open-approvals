# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import Form

from .common import ApprovalCase


class TestAsk(ApprovalCase):
    def test_from_tile_to_submitted(self):
        kind = self._type(self.bram, use_amount="required")
        action = kind.with_user(self.anna).action_new_request()
        requests = self.env["pan.approval.request"].with_user(self.anna)
        with Form(requests.with_context(**action["context"])) as form:
            form.name = "A laptop"
            form.amount = 1200
            self.assertEqual(form.approver_user_ids.ids, self.bram.ids)
            self.assertEqual(form.needed, 1)
        request = form.record
        self.assertEqual((request.user_id, request.state), (self.anna, "draft"))
        request.action_submit()
        self.assertEqual(request.state, "submitted")
        self.assertEqual(self._reminded(request), self.bram)

    def test_everything_missing_is_named(self):
        uses = {
            f"use_{name}": "required"
            for name in (
                "date",
                "period",
                "amount",
                "quantity",
                "partner",
                "reference",
                "location",
                "products",
                "files",
            )
        }
        request = self._request(self._type(self.bram, **uses), submit=False)
        with self.assertRaisesRegex(
            UserError,
            "Date, Period, Amount, Quantity, Contact, Reference, Location, Products, Files",
        ):
            request.action_submit()
        now = datetime(2027, 1, 4, 9)
        request.write(
            {
                "date": now,
                "date_start": now,
                "date_end": now,
                "amount": 1,
                "quantity": 1,
                "partner_id": self.bram.partner_id.id,
                "reference": "A",
                "location": "Utrecht",
                "line_ids": [Command.create({"name": "Desk"})],
                "file_ids": self._file().ids,
            }
        )
        request.action_submit()
        self.assertEqual(request.state, "submitted")

    def test_half_a_period(self):
        kind = self._type(self.bram, use_period="required")
        day = datetime(2027, 1, 4, 9)
        for vals, text in (
            ({"date_start": day}, "Still needed: the end of the period"),
            ({"date_end": day}, "Still needed: the start of the period"),
            ({}, "Still needed: Period"),
        ):
            request = self._request(kind, submit=False, **vals)
            with self.assertRaisesRegex(UserError, text):
                request.action_submit()

    def test_form_says_what_is_still_needed(self):
        """The same words as Submit, and they go when it is filled in."""
        kind = self._type(
            choose_approvers="required", use_amount="required", use_files="required"
        )
        requests = self.env["pan.approval.request"].with_user(self.anna)
        with Form(requests.with_context(default_type_id=kind.id)) as form:
            self.assertEqual(
                form.problem,
                "Still needed: Amount, Files\nChoose who has to approve.",
            )
            form.amount = 5
            self.assertIn("Still needed: Files\n", form.problem)
            form.chosen_user_ids = self.bram
            self.assertEqual(form.problem, "Still needed: Files")
        request = form.record
        with self.assertRaisesRegex(UserError, "^Still needed: Files$"):
            request.action_submit()
        # One in the chatter counts at Submit, so it counts here.
        self._file(res_model=request._name, res_id=request.id)
        self.env.invalidate_all()
        self.assertFalse(request.problem)
        request.action_submit()
        self.assertFalse(request.problem)

    def test_request_that_says_nothing(self):
        kind = self._type(choose_approvers="required", use_amount="optional")
        start = {"name": " test", "chosen_user_ids": self.bram.ids}
        empty = self._request(kind, submit=False, reason="<p><br></p>", **start)
        self.assertEqual(empty.problem, "Still needed: a subject or a description")
        with self.assertRaisesRegex(UserError, "a subject or a description"):
            empty.action_submit()
        file = self._file()
        for vals in (
            {"name": "A laptop"},
            {"reason": "<p>Two days in Ghent</p>"},
            {"amount": 3},
            {"date": datetime(2027, 1, 4)},
            {"line_ids": [Command.create({"name": "Desk"})]},
            {"file_ids": file.ids},
        ):
            request = self._request(kind, **{**start, **vals})
            self.assertEqual(request.state, "submitted")

    def test_another_type_empties_what_it_does_not_ask(self):
        first = self._type(
            self.bram, use_amount="optional", use_period="optional", use_date="optional"
        )
        second = self._type(self.bram, name="Trip", use_date="optional")
        day = datetime(2027, 1, 4, 9)
        with Form(self.env["pan.approval.request"].with_user(self.anna)) as form:
            form.type_id = first
            form.amount = 250
            form.date = form.date_start = form.date_end = day
            form.type_id = second
        request = form.record
        self.assertFalse(request.amount or request.date_start or request.date_end)
        self.assertEqual(request.date, day)

    def test_link_is_not_a_file(self):
        kind = self._type(self.bram, use_files="required")
        link = self._file(raw=False, type="url", url="https://example.com/a.pdf")
        request = self._request(kind, submit=False, file_ids=link.ids)
        with self.assertRaisesRegex(UserError, "Files"):
            request.action_submit()

    def test_values_that_cannot_be(self):
        kind = self._type(self.bram)
        for vals in (
            {"date_start": datetime(2027, 1, 5), "date_end": datetime(2027, 1, 4)},
            {"amount": -1},
            {"quantity": -1},
            {"line_ids": [Command.create({"name": "Desk", "quantity": 0})]},
            {"line_ids": [Command.create({})]},
        ):
            request = self._request(kind, submit=False, **vals)
            with self.assertRaises(UserError):
                request.action_submit()

    def test_file_from_before_the_first_save(self):
        file = self._file()
        request = self._request(self._type(self.bram), file_ids=file.ids)
        self.assertEqual((file.res_model, file.res_id), (request._name, request.id))
        self.assertEqual(file.with_user(self.bram).raw, b"first")

    def test_file_from_the_chatter_counts_too(self):
        kind = self._type(self.bram, use_files="required")
        request = self._request(kind, submit=False)
        file = self._file(res_model=request._name, res_id=request.id)
        request.action_submit()
        self.assertEqual(request.file_ids, file)

    def test_file_taken_off_the_draft_stays_off(self):
        keep, drop = self._file("keep.pdf"), self._file("drop.pdf")
        request = self._request(
            self._type(self.bram), submit=False, file_ids=(keep + drop).ids
        )
        request.file_ids = [Command.unlink(drop.id)]
        request.action_submit()
        self.assertEqual(request.file_ids, keep)
        self.assertFalse(drop.exists())

    def test_choose_approvers(self):
        kind = self._type(choose_approvers="required")
        request = self._request(kind, submit=False)
        with self.assertRaisesRegex(UserError, "Choose who has to approve"):
            request.action_submit()
        request.chosen_user_ids = self.bram + self.carla
        request.action_submit()
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "submitted")  # each of them has to
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_optional_approvers(self):
        """The requester names two people: either of them will do."""
        kind = self._type(choose_approvers="required")
        either = (self.bram + self.carla).ids
        request = self._request(kind, optional_user_ids=either)
        self.assertEqual(request.needed, 1)
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")
        # Next to somebody who has to, that one decides.
        request = self._request(
            kind, chosen_user_ids=self.bram.ids, optional_user_ids=self.carla.ids
        )
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "submitted")
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "approved")
        # Chosen twice is required.
        request = self._request(
            kind, chosen_user_ids=self.bram.ids, optional_user_ids=either
        )
        lines = request.sudo().approver_ids
        self.assertEqual(lines.filtered("required").user_id, self.bram)

    def test_optional_friend_does_not_count(self):
        kind = self._type(self.bram, choose_approvers="optional")
        request = self._request(kind, optional_user_ids=self.daan.ids)
        self._as(request, self.daan).action_approve()
        self.assertEqual(request.state, "submitted")
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "approved")
        kind.choose_approvers = "no"
        request = self._request(kind, submit=False, optional_user_ids=self.daan.ids)
        with self.assertRaisesRegex(UserError, "has its own approvers"):
            request.action_submit()

    def test_optional_is_no_way_around_choosing(self):
        """The type wants its own approver and one more: an optional one decides nothing."""
        kind = self._type(
            self.bram, required=self.bram, choose_approvers="required", allow_own=False
        )
        for user in (self.anna, self.daan):
            request = self._request(kind, submit=False, optional_user_ids=user.ids)
            with self.assertRaisesRegex(UserError, "Choose who has to approve"):
                request.action_submit()
        request.chosen_user_ids = self.carla
        request.action_submit()
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        # Without approvers of the type: the requester alone is nobody.
        kind = self._type(choose_approvers="required")
        request = self._request(kind, submit=False, optional_user_ids=self.anna.ids)
        with self.assertRaisesRegex(UserError, "Choose who has to approve"):
            request.action_submit()

    def test_history_says_who_was_optional(self):
        kind = self._type(choose_approvers="required")
        request = self._request(
            kind, chosen_user_ids=self.bram.ids, optional_user_ids=self.carla.ids
        )
        request.action_draft()
        history = self._history(request)
        self.assertIn("Approvers: Bram (required), Carla<", history)
        self.assertIn("Approvals Needed: 1<", history)

    def test_choosing_does_not_move_the_types_approvers(self):
        kind = self._type(
            self.bram, self.carla, in_order=True, choose_approvers="optional"
        )
        for field in ("chosen_user_ids", "optional_user_ids"):
            request = self._request(kind, **{field: (self.carla + self.daan).ids})
            order = request.sudo().approver_ids.sorted("sequence").user_id
            self.assertEqual(order.mapped("name"), ["Daan", "Bram", "Carla"], field)

    def test_subject_starts_as_the_type(self):
        first, second = self._type(self.bram), self._type(self.bram, name="Trip")
        with Form(self.env["pan.approval.request"].with_user(self.anna)) as form:
            form.type_id = first
            self.assertEqual(form.name, "Test")
            form.type_id = second
            self.assertEqual(form.name, "Trip")
            form.name = "Two days in Ghent"
            form.type_id = first
            self.assertEqual(form.name, "Two days in Ghent")

    def test_refused_and_again(self):
        request = self._request(self._type(self.bram, self.carla, number_prefix="R"))
        number = request.number
        self._as(request, self.bram).action_approve()
        request.action_draft()
        self.assertFalse(self._answers(request))
        self.assertEqual(request.approver_user_ids, self.bram + self.carla)
        self.assertFalse(self._reminded(request))
        request.amount = 5
        request.action_submit()
        self.assertEqual(request.number, number)
        self.assertEqual(
            self._answers(request), {"Bram": "pending", "Carla": "pending"}
        )

    def test_cancel(self):
        request = self._request(self._type(self.bram))
        request.action_cancel()
        self.assertEqual(request.state, "cancelled")
        self.assertFalse(self._reminded(request))
        with self.assertRaises(UserError):
            self._as(request, self.bram).action_approve()

    def test_outcome_is_told(self):
        request = self._request(self._type(self.bram))
        self._as(request, self.bram).action_refuse("Too expensive")
        told = self.env["mail.message"].search(
            [
                ("message_type", "=", "user_notification"),
                ("res_id", "=", request.id),
                ("model", "=", request._name),
                ("partner_ids", "in", self.anna.partner_id.ids),
            ]
        )
        self.assertEqual(len(told), 1)
        self.assertIn("Too expensive", told.body)
        self.assertIn("Bram", told.body)

    def test_delete_and_duplicate(self):
        kind = self._type(self.bram, number_prefix="R")
        draft = self._request(kind, submit=False)
        draft.unlink()
        self.assertFalse(draft.exists())
        request = self._request(kind, file_ids=self._file().ids, amount=7)
        self._as(request, self.bram).action_approve()
        copy = request.copy()
        self.assertEqual((copy.state, copy.amount), ("draft", 7))
        self.assertFalse(copy.number or copy.file_ids or copy.submit_date)
        self.assertFalse(self._answers(copy) or copy.submit_round)
        for user in (self.anna, self.manager, self.env.ref("base.user_admin")):
            with self.assertRaises(UserError):
                request.with_user(user).unlink()
        with self.assertRaisesRegex(UserError, "A manager can delete it"):
            request.with_user(self.manager).sudo().unlink()
        request.action_draft()
        for user in (self.anna, self.manager):
            with self.assertRaises(UserError):
                request.with_user(user).unlink()
        # What was approved once stays, whatever happened to it since.
        request.action_cancel()
        with self.assertRaisesRegex(UserError, "never approved"):
            request.with_user(self.manager).unlink()
        request.action_draft()
        request.action_submit()
        self._as(request, self.bram).action_refuse("No")
        with self.assertRaisesRegex(UserError, "never approved"):
            request.with_user(self.manager).unlink()
        # For who has to be forgotten: a manager, and not what was approved.
        request = self._request(kind)
        request.action_cancel()
        with self.assertRaisesRegex(UserError, "A manager can delete it"):
            request.unlink()
        with self.assertRaises(UserError):
            request.with_user(self.officer).unlink()
        line = request.approver_ids
        request.with_user(self.manager).unlink()
        self.assertFalse((request | request).exists() or line.exists())

    def test_draft_shows_who_would_be_asked_now(self):
        kind = self._type(self.bram)
        request = self._request(kind, submit=False)
        kind.write(
            {
                "minimum": 1,
                "approver_ids": [Command.clear()]
                + [
                    Command.create({"user_id": self.carla.id, "required": False}),
                    Command.create({"user_id": self.daan.id, "required": False}),
                ],
            }
        )
        self.env.invalidate_all()
        self.assertEqual(request.approver_user_ids, self.carla + self.daan)
        request.action_submit()
        found = self.env["pan.approval.request"].search(
            [("approver_user_ids", "ilike", "Carla")]
        )
        self.assertIn(request, found)

    def test_approvals_needed(self):
        """Also who is required, not only the minimum."""
        kind = self._type(
            self.bram, self.carla, required=self.bram + self.carla, minimum=1
        )
        request = self._request(kind, submit=False)
        self.assertEqual(request.needed, 2)
        request.action_submit()
        self.assertEqual(request.needed, 2)
        kind = self._type(self.bram, self.carla, choose_approvers="optional", minimum=2)
        request = self._request(kind, chosen_user_ids=self.daan.ids)
        self.assertEqual(request.needed, 3)

    def test_chosen_approver_who_left(self):
        kind = self._type(self.bram, choose_approvers="optional")
        request = self._request(kind, submit=False, chosen_user_ids=self.daan.ids)
        self.daan.active = False
        self.env.invalidate_all()
        self.assertIn("Daan is no longer a user", request.problem)
        with self.assertRaisesRegex(UserError, "Daan is no longer a user"):
            request.action_submit()

    def test_currency_goes_with_the_company(self):
        other = self.env["res.company"].create(
            {"name": "Other", "currency_id": self.env.ref("base.JPY").id}
        )
        self.anna.company_ids += other
        kind = self._type(self.bram, company_id=other.id)
        requests = self.env["pan.approval.request"].with_user(self.anna)
        companies = [self.env.company.id, other.id]
        with Form(requests.with_context(allowed_company_ids=companies)) as form:
            form.name = "A laptop"
            form.type_id = kind
        self.assertEqual(form.record.company_id, other)
        self.assertEqual(form.record.currency_id, other.currency_id)
