# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tools.safe_eval import safe_eval

from .common import ApprovalCase


class TestRights(ApprovalCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kind = cls._type(cls.bram)

    def _found(self, model, user, record):
        return record in self.env[model].with_user(user).search([])

    def test_who_reads(self):
        request = self._request(
            self.kind,
            line_ids=[Command.create({"name": "Desk"})],
            file_ids=self._file().ids,
        )
        records = (request, request.line_ids, request.approver_ids)
        for user, reads in (
            (self.anna, True),
            (self.bram, True),
            (self.officer, True),
            (self.manager, True),
            (self.daan, False),
        ):
            for record in records:
                self.assertEqual(
                    self._found(record._name, user, record), reads, user.name
                )
                self.assertEqual(record.with_user(user).has_access("read"), reads)
            self.assertEqual(request.file_ids.with_user(user).has_access("read"), reads)
        self.assertFalse(request.with_user(self.daan)._filtered_access("read"))
        request.with_user(self.daan).message_subscribe(self.daan.partner_id.ids)
        self.assertNotIn(self.daan.partner_id, request.sudo().message_partner_ids)

    def test_my_requests(self):
        mine = self._request(self.kind)
        theirs = self._request(self._type(self.anna), user=self.daan)
        action = self.env.ref("pan_approvals.pan_approval_request_action_mine")
        domain = safe_eval(action.domain, {"uid": self.anna.id})
        self.assertEqual(theirs.with_user(self.anna).name, "A laptop")
        found = self.env["pan.approval.request"].with_user(self.anna).search(domain)
        self.assertEqual(found, mine)

    def test_approver_does_not_see_a_draft(self):
        draft = self._request(self.kind, submit=False)
        self.assertFalse(draft.with_user(self.bram).has_access("read"))

    def test_follower_reads_and_comments(self):
        request = self._request(self.kind)
        request.message_subscribe(self.daan.partner_id.ids)
        as_daan = request.with_user(self.daan)
        self.assertEqual(as_daan.name, "A laptop")
        as_daan.message_post(body="Nice", message_type="comment")
        for attempt in (
            as_daan.action_approve,
            as_daan.action_draft,
            as_daan.action_cancel,
            lambda: as_daan.write({"name": "Other"}),
        ):
            with self.assertRaises(UserError):
                attempt()

    def test_officer_cancels(self):
        request = self._request(self.kind)
        request.with_user(self.officer).action_cancel()
        self.assertEqual(request.state, "cancelled")
        self.assertTrue(
            self.env["mail.message"].search_count(
                [
                    ("message_type", "=", "user_notification"),
                    ("res_id", "=", request.id),
                    ("partner_ids", "in", self.anna.partner_id.ids),
                ]
            )
        )

    def test_types_are_the_managers(self):
        for user in (self.anna, self.officer):
            kind = self.kind.with_user(user)
            self.assertEqual(kind.name, "Test")
            for attempt in (
                lambda k=kind: k.write({"minimum": 1, "allow_own": True}),
                lambda k=kind: k.approver_ids.write({"user_id": user.id}),
                kind.unlink,
                lambda k=kind: k.create({"name": "Mine"}),
            ):
                with self.assertRaises(AccessError):
                    attempt()

    def test_portal(self):
        portal = self._user("portal", "base.group_portal")
        request = self._request(self.kind)
        for record in (request, request.approver_ids, self.kind):
            self.assertFalse(record.with_user(portal).has_access("read"))
        with self.assertRaises(AccessError):
            request.with_user(portal).action_approve()

    def test_companies(self):
        other = self.env["res.company"].create({"name": "Other"})
        eva = self._user("eva", company_id=other.id, company_ids=[other.id])
        kind = self._type(eva, company_id=other.id)
        self.assertFalse(self._found("pan.approval.type", self.anna, kind))
        self.assertTrue(self._found("pan.approval.type", eva, self.kind))
        request = self._request(self._type(self.bram))
        eva_officer = self._user(
            "otto",
            "pan_approvals.group_pan_approvals_officer",
            company_id=other.id,
            company_ids=[other.id],
        )
        request = self._request(
            self._type(self.bram), line_ids=[Command.create({"name": "Desk"})]
        )
        for record in (request, request.approver_ids, request.line_ids):
            self.assertFalse(self._found(record._name, eva_officer, record))
        mine = self._request(self.kind, submit=False)
        with self.assertRaises(AccessError), self.cr.savepoint():
            mine.write({"company_id": other.id})
        with self.assertRaises(UserError):
            self._request(kind)

        mixed = self._request(self._type(eva), submit=False)
        with self.assertRaisesRegex(UserError, "Eva has no access to"):
            mixed.action_submit()
