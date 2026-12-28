# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tools.safe_eval import safe_eval

from .common import MANAGER, ApprovalCase


class TestPeople(ApprovalCase):
    def _delegate(self, request, old, new, user=None):
        self.env["pan.approval.delegate"].with_user(user or self.manager).create(
            {
                "request_id": request.id,
                "old_user_id": old.id,
                "new_user_id": new.id,
                "reason": "Ill",
            }
        ).action_delegate()

    def test_delegate(self):
        request = self._request(self._type(self.bram, required=self.bram))
        self._delegate(request, self.bram, self.carla)
        line = request.approver_ids
        self.assertEqual((line.user_id, line.instead_of_id), (self.carla, self.bram))
        self.assertTrue(line.required)
        self.assertEqual(self._reminded(request), self.carla)
        history = self._history(request)
        self.assertIn("Carla answers instead of Bram: Ill", history)
        with self.assertRaises(AccessError):
            self._as(request, self.bram).action_approve()
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_delegate_that_cannot_be(self):
        kind = self._type(self.bram, self.carla, minimum=2)
        request = self._request(kind)
        portal = self._user("portal", "base.group_portal")
        with self.assertRaisesRegex(UserError, "is an approver already"):
            self._delegate(request, self.bram, self.carla)
        with self.assertRaisesRegex(UserError, "no access"):
            self._delegate(request, self.bram, portal)
        with self.assertRaisesRegex(UserError, "nothing to answer"):
            self._delegate(request, self.daan, self.officer)
        self._as(request, self.bram).action_approve()
        with self.assertRaisesRegex(UserError, "nothing to answer"):
            self._delegate(request, self.bram, self.daan)

    def test_approver_delegates_their_own_answer(self):
        request = self._request(self._type(self.bram, self.carla, minimum=2))
        self.assertTrue(request.with_user(self.bram).can_delegate)
        self.assertFalse(request.with_user(self.anna).can_delegate)
        with self.assertRaisesRegex(AccessError, "for somebody else"):
            self._delegate(request, self.carla, self.daan, user=self.bram)
        for new in (self.anna, self._user("portal", "base.group_portal"), self.carla):
            with self.assertRaises(UserError):
                self._delegate(request, self.bram, new, user=self.bram)
        self._delegate(request, self.bram, self.daan, user=self.bram)
        self.assertEqual(
            self._answers(request), {"Daan": "pending", "Carla": "pending"}
        )
        self.assertIn("Daan answers instead of Bram: Ill", self._history(request))
        self.assertFalse(request.with_user(self.bram).has_access("read"))
        with self.assertRaises(UserError):
            self._delegate(request, self.bram, self.manager, user=self.bram)

    def test_manager_does_not_take_the_answer(self):
        request = self._request(self._type(self.bram))
        with self.assertRaisesRegex(UserError, "Another manager"):
            self._delegate(request, self.bram, self.manager)
        other = self._user("moos", MANAGER)
        self._delegate(request, self.bram, self.manager, user=other)
        self.assertEqual(self._answers(request), {"Mees": "pending"})

    def test_reason_to_delegate(self):
        request = self._request(self._type(self.bram))
        for reason in (False, "  "):
            with self.assertRaisesRegex(UserError, "Give a reason"):
                request.with_user(self.manager)._delegate(self.bram, self.daan, reason)

    def test_approver_does_not_follow_the_draft(self):
        request = self._request(self._type(self.bram, self.carla))
        # Carla follows by themselves, or because the requester wants it.
        draft = self._request(self._type(self.bram, self.carla), submit=False)
        draft.message_subscribe(self.carla.partner_id.ids)
        draft.action_submit()
        for each in (request, draft):
            followers = each.sudo().message_partner_ids
            self.assertLessEqual((self.bram + self.carla).partner_id, followers)
            each.action_draft()
        self.assertEqual(request.sudo().message_partner_ids, self.anna.partner_id)
        self.assertFalse(request.with_user(self.bram).has_access("read"))
        self.assertIn(self.carla.partner_id, draft.sudo().message_partner_ids)
        self.assertNotIn(self.bram.partner_id, draft.sudo().message_partner_ids)

    def test_approver_loses_the_company(self):
        other = self.env["res.company"].create({"name": "Other"})
        request = self._request(self._type(self.bram))
        self.bram.write({"company_ids": [(6, 0, other.ids)], "company_id": other.id})
        self.env.invalidate_all()
        self.assertIn("Bram has no access to", request.problem)
        for record in (request, request.approver_ids):
            self.assertFalse(
                record.with_user(self.bram).has_access("read"), record._name
            )
        with self.assertRaises(AccessError):
            self._as(request, self.bram).action_approve()

    def test_approver_left_before(self):
        kind = self._type(self.bram, self.carla)
        self.bram.active = False
        request = self._request(kind, submit=False)
        self.assertIn("Bram is no longer a user", request.problem)
        with self.assertRaisesRegex(UserError, "Bram is no longer a user"):
            request.action_submit()

    def test_approver_left_while_waiting(self):
        request = self._request(self._type(self.bram, required=self.bram))
        self.assertFalse(request.problem)
        self.bram.active = False
        self.env.invalidate_all()
        self.assertIn("Bram is no longer a user", request.problem)
        search = self.env.ref("pan_approvals.pan_approval_request_view_search")
        node = etree.fromstring(search.arch).find(".//filter[@name='approver_gone']")
        gone = safe_eval(node.get("domain"))
        requests = self.env["pan.approval.request"].with_user(self.manager)
        self.assertEqual(requests.search(gone), request)
        self._delegate(request, self.bram, self.carla)
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_manager_without_employees(self):
        """Without the Employees app the setting is not on the form, and never passes."""
        kind = self._type(use_manager="required")
        request = self._request(kind, submit=False)
        if "hr.employee" not in self.env:
            self.assertFalse(kind.has_employees)
        with self.assertRaisesRegex(UserError, "Anna has no manager in Employees"):
            request.action_submit()

    def test_manager_from_employees(self):
        if "hr.employee" not in self.env:
            return  # tools/ci_test.sh runs a second time with Employees
        employees = self.env["hr.employee"]
        boss = employees.create({"name": "Bram", "user_id": self.bram.id})
        employees.create(
            {"name": "Anna", "user_id": self.anna.id, "parent_id": boss.id}
        )
        # Named by the type as well: asked once, and required.
        request = self._request(
            self._type(self.carla, self.bram, use_manager="required")
        )
        lines = request.approver_ids.sorted("sequence")
        self.assertEqual(lines.user_id, self.bram + self.carla)
        self.assertEqual(lines.mapped("required"), [True, False])
