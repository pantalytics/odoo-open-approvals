# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError, UserError

from .common import ApprovalCase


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
            request.with_user(self.bram).action_approve()
        request.with_user(self.carla).action_approve()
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
        request.with_user(self.bram).action_approve()
        with self.assertRaisesRegex(UserError, "nothing to answer"):
            self._delegate(request, self.bram, self.daan)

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
        self.assertIn('name="approver_gone"', search.arch)
        gone = [
            ("state", "=", "submitted"),
            (
                "approver_ids",
                "any",
                [
                    ("state", "in", ["pending", "waiting"]),
                    ("user_id.active", "=", False),
                ],
            ),
        ]
        requests = self.env["pan.approval.request"].with_user(self.manager)
        self.assertEqual(requests.search(gone), request)
        self._delegate(request, self.bram, self.carla)
        request.with_user(self.carla).action_approve()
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
