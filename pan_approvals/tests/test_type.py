# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form

from .common import ApprovalCase


class TestType(ApprovalCase):
    def test_starter_types(self):
        names = ("general", "purchase", "day_off_site", "contract")
        for name in names:
            kind = self.env.ref(f"pan_approvals.type_{name}")
            self.assertTrue(kind.active and kind.image)
            self.assertEqual(kind.choose_approvers, "required")

    def test_made_on_one_form(self):
        with Form(self.env["pan.approval.type"].with_user(self.manager)) as form:
            form.name = "Training"
            form.minimum = 2
            form.use_amount = "required"
            for user in (self.bram, self.carla):
                with form.approver_ids.new() as line:
                    line.user_id = user
        request = self._request(form.record, submit=False, amount=300)
        self.assertEqual(self._answers(request), {"Bram": "new", "Carla": "new"})

    def test_minimum_that_cannot_be_reached(self):
        with self.assertRaisesRegex(ValidationError, "2 approvals and has 1"):
            self._type(self.bram, minimum=2)
        with self.assertRaises(ValidationError):
            self._type(self.bram, minimum=0)
        with self.assertRaises(ValidationError):
            self._type()

    def test_portal_user_is_no_approver(self):
        portal = self._user("portal", "base.group_portal")
        with self.assertRaisesRegex(ValidationError, "not an internal user"):
            self._type(portal)

    def test_submitted_requests_keep_the_old_rules(self):
        kind = self._type(self.bram, self.carla, minimum=2)
        request = self._request(kind)
        kind.approver_ids.filtered(
            lambda a: a.user_id == self.carla
        ).user_id = self.daan
        kind.approver_ids = [Command.create({"user_id": self.manager.id})]
        kind.write({"minimum": 1, "allow_own": True})
        request.with_user(self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        self.assertFalse(request.allow_own)
        request.with_user(self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_archived_and_used_type(self):
        kind = self._type(self.bram)
        self._request(kind)
        draft = self._request(kind, submit=False)
        kind.active = False
        with self.assertRaisesRegex(UserError, "no longer used"):
            draft.action_submit()
        with self.assertRaisesRegex(UserError, "Archive it"):
            kind.unlink()

    def test_numbers(self):
        kind = self._type(self.bram, number_prefix="REQ")
        draft = self._request(kind, submit=False)
        self.assertFalse(draft.number)
        draft.action_submit()
        self.assertEqual(draft.number, "REQ0001")
        draft.action_draft()
        draft.action_submit()
        self.assertEqual(draft.number, "REQ0001")
        kind.number_prefix = "AP"
        self.assertEqual(self._request(kind).number, "AP0002")
        self.assertFalse(self._request(self._type(self.bram)).number)

    def test_who_may_approve_is_in_the_history(self):
        kind = self._type(self.bram, self.carla)
        as_manager = kind.with_user(self.manager)
        bram, carla = as_manager.approver_ids
        before = kind.message_ids
        as_manager.write(
            {
                "approver_ids": [
                    Command.update(
                        bram.id, {"user_id": self.daan.id, "required": True}
                    ),
                    Command.delete(carla.id),
                ]
            }
        )
        added = kind.message_ids - before
        history = " ".join(added.mapped("body"))
        self.assertEqual(added.author_id, self.manager.partner_id)
        for text in ("removed: Bram", "added: Daan, required", "removed: Carla"):
            self.assertIn(text, history)
