# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from odoo.addons.pan_approvals.models.guard import own
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.service.model import get_public_method

from .common import OFFICER, ApprovalCase


class TestAround(ApprovalCase):
    """Somebody who tries to get a yes that nobody gave, over RPC."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.kind = cls._type(cls.bram)

    def _refused(self, attempt):
        with self.assertRaises(UserError), self.cr.savepoint():
            attempt()

    def test_state_and_answers_are_not_written(self):
        now = datetime(2027, 1, 4)
        request = self._request(self.kind)
        attempts = [
            {"state": "approved"},
            {"state": "draft"},
            {"number": "REQ1"},
            {"minimum": 0},
            {"in_order": True},
            {"allow_own": True},
            {"submit_date": False},
            {"submitted_by_id": self.daan.id},
            {"decision_date": now},
            {"approver_ids": [Command.clear()]},
            {"approver_ids": [Command.create({"user_id": self.anna.id})]},
            {
                "approver_ids": [
                    Command.update(request.approver_ids.id, {"state": "approved"})
                ]
            },
        ]
        for user in (self.anna, self.bram, self.manager, self.admin):
            draft = self._request(self.kind, user=user, submit=False)
            for vals in attempts:
                for target in (request.with_user(user), draft, draft.sudo()):
                    self._refused(lambda t=target, v=vals: t.write(v))
        self.assertEqual(self._answers(request), {"Bram": "pending"})

    def test_created_as_approved(self):
        requests = self.env["pan.approval.request"].with_user(self.anna)
        vals = {"name": "Mine", "type_id": self.kind.id}
        line = Command.create({"user_id": self.anna.id, "state": "approved"})
        for extra in (
            {"state": "approved"},
            {"minimum": 1},
            {"allow_own": True},
            {"approver_ids": [line]},
            {"submit_date": datetime(2027, 1, 4)},
        ):
            self._refused(lambda e=extra: requests.create({**vals, **e}))
            self._refused(lambda e=extra: requests.sudo().create({**vals, **e}))
        request = requests.with_context(
            default_state="approved", default_allow_own=True, default_number="X"
        ).create(vals)
        self.assertEqual(request.state, "draft")
        self.assertFalse(request.allow_own or request.number)
        self.assertFalse(self._answers(request))
        self._refused(lambda: request.copy({"state": "approved"}))

    def test_approver_lines(self):
        request = self._request(self.kind)
        line = request.approver_ids
        lines = self.env["pan.approval.approver"]
        for user in (self.anna, self.bram, self.manager, self.admin):
            vals = {"request_id": request.id, "user_id": user.id, "state": "approved"}
            self._refused(lambda u=user, v=vals: lines.with_user(u).create(v))
            for new in (
                {"state": "approved"},
                {"user_id": user.id},
                {"required": False},
            ):
                self._refused(lambda u=user, n=new: line.with_user(u).write(n))
            self._refused(lambda u=user: line.with_user(u).unlink())
        self._refused(lambda: line.sudo().write({"state": "approved"}))
        self._refused(lambda: lines.sudo().create({**vals, "user_id": self.daan.id}))
        self._refused(lambda: line.sudo().unlink())

    def test_our_context_key_from_outside(self):
        request = self._request(self.kind)
        for value in (True, 1, "own", "<object object>"):
            self._refused(
                lambda v=value: request.with_context(pan_approvals_own=v).write(
                    {"state": "approved"}
                )
            )

    def test_only_these_methods_answer_the_outside(self):
        """A method without an underscore is open to everybody: a new one belongs in this list,
        with its own check of who calls it."""
        ours = {
            "action_submit",
            "action_draft",
            "action_cancel",
            "action_approve",
            "action_refuse",
            "action_withdraw",
        }
        if "purchase.order" in self.env:
            ours |= {"action_create_order", "action_view_orders"}
        Request = self.env.registry["pan.approval.request"]
        found = {
            name
            for klass in Request.__mro__
            if "pan_approvals" in klass.__module__
            for name in vars(klass)
            if callable(getattr(Request, name)) and not name.startswith("_")
        }
        self.assertEqual(found - ours, {"create", "write", "unlink", "copy"})
        for name in ("_answer", "_settle", "_delegate", "_adopt_file", "_log"):
            with self.assertRaises(AccessError):
                get_public_method(self.env["pan.approval.request"], name)

    def test_own_request_as_approver(self):
        kind = self._type(self.anna, self.bram)
        request = self._request(kind)
        self.assertEqual(self._answers(request), {"Bram": "pending"})
        self._refused(self._as(request, self.anna).action_approve)
        # Also when a line of theirs is there, for example one that came with a migration.
        own(self.env["pan.approval.approver"]).create(
            {"request_id": request.id, "user_id": self.anna.id, "state": "pending"}
        )
        with self.assertRaisesRegex(UserError, "your own request"):
            self._as(request, self.anna).action_approve()

    def test_own_request_when_required(self):
        request = self._request(self._type(self.anna, required=self.anna), submit=False)
        self.assertIn("cannot approve their own", request.problem)
        with self.assertRaisesRegex(UserError, "Anna cannot approve their own"):
            request.action_submit()

    def test_own_request_when_nobody_else_is_left(self):
        request = self._request(self._type(self.anna), submit=False)
        with self.assertRaisesRegex(UserError, "needed: 1. People who can give one: 0"):
            request.action_submit()

    def test_own_request_by_choosing_oneself(self):
        kind = self._type(choose_approvers="required")
        request = self._request(kind, submit=False, chosen_user_ids=self.anna.ids)
        self._refused(request.action_submit)

    def test_own_request_when_allowed(self):
        request = self._request(self._type(self.anna, allow_own=True))
        self._as(request, self.anna).action_approve()
        self.assertEqual(request.state, "approved")

    def test_friend_on_top_of_the_types_approvers(self):
        """Somebody the requester adds does not count for the minimum of the type."""
        kind = self._type(self.bram, self.carla, choose_approvers="optional")
        request = self._request(kind, chosen_user_ids=self.daan.ids)
        self._as(request, self.daan).action_approve()
        self.assertEqual(request.state, "submitted")
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "approved")

    def test_friend_instead_of_the_types_approver(self):
        """The only approver of the type asks: the friend they choose is not enough."""
        kind = self._type(self.bram, choose_approvers="optional")
        request = self._request(
            kind, user=self.bram, submit=False, chosen_user_ids=self.daan.ids
        )
        self.assertIn("People who can give one: 0", request.problem)
        self._refused(request.action_submit)

    def test_friend_when_the_type_does_not_ask(self):
        request = self._request(self.kind, submit=False, chosen_user_ids=self.daan.ids)
        self._refused(request.action_submit)

    def test_made_for_a_colleague(self):
        requests = self.env["pan.approval.request"]
        vals = {"name": "For you", "type_id": self.kind.id, "user_id": self.daan.id}
        self._refused(lambda: requests.with_user(self.anna).create(vals))
        self._refused(
            lambda: (
                requests.with_user(self.anna)
                .with_context(default_user_id=self.daan.id)
                .create({"name": "For you", "type_id": self.kind.id})
            )
        )
        mine = self._request(self.kind, submit=False)
        self._refused(lambda: mine.write({"user_id": self.daan.id}))
        # An officer can, and then cannot answer it.
        kind = self._type(self.officer, self.bram)
        request = requests.with_user(self.officer).create({**vals, "type_id": kind.id})
        request.action_submit()
        self.assertEqual(request.user_id, self.daan)
        self.assertEqual(self._answers(request), {"Bram": "pending"})
        self._refused(self._as(request, self.officer).action_approve)

    def test_answer_for_somebody_else(self):
        request = self._request(self.kind)
        for user in (
            self.anna,
            self.daan,
            self.carla,
            self.officer,
            self.manager,
            self.admin,
        ):
            as_user = self._as(request, user)
            self._refused(as_user.action_approve)
            self._refused(lambda r=as_user: r.action_refuse("No"))
            self._refused(as_user.action_withdraw)
        self._refused(self._as(request, self.env.ref("base.user_root")).action_approve)
        self._refused(self._as(request, self.anna).sudo().action_approve)
        self.assertEqual(self._answers(request), {"Bram": "pending"})

    def test_wizards_with_ids_of_others(self):
        request = self._request(self.kind)
        refuse = {"request_ids": request.ids, "reason": "No"}
        wizards = self.env["pan.approval.refuse"]
        for user in (self.anna, self.manager):
            mine = self._as(request, user).env[wizards._name]
            self._refused(mine.create(refuse).action_refuse)
        self._refused(lambda: wizards.with_user(self.daan).create(refuse))
        delegate = {
            "request_id": request.id,
            "old_user_id": self.bram.id,
            "new_user_id": self.anna.id,
            "reason": "Ill",
        }
        wizards = self.env["pan.approval.delegate"]
        for user in (self.anna, self.officer):
            for new in (self.anna, self.daan):
                vals = {**delegate, "new_user_id": new.id}
                self._refused(wizards.with_user(user).create(vals).action_delegate)
        self._refused(wizards.with_user(self.daan).create(delegate).action_delegate)
        # The approver and a manager can, but not to the requester.
        self._refused(wizards.with_user(self.bram).create(delegate).action_delegate)
        self._refused(wizards.with_user(self.manager).create(delegate).action_delegate)
        self.assertEqual(self._answers(request), {"Bram": "pending"})

    def test_manager_and_their_own_request(self):
        request = self._request(self.kind, user=self.manager)
        wizard = (
            self.env["pan.approval.delegate"]
            .with_user(self.manager)
            .create(
                {
                    "request_id": request.id,
                    "old_user_id": self.bram.id,
                    "new_user_id": self.daan.id,
                    "reason": "Ill",
                }
            )
        )
        with self.assertRaisesRegex(UserError, "Another manager"):
            wizard.action_delegate()

    def test_request_of_a_colleague(self):
        draft = self._request(self.kind, submit=False)
        request = self._request(self.kind)
        for user in (self.daan, self.bram, self.officer, self.manager):
            self._refused(draft.with_user(user).action_submit)
            self._refused(request.with_user(user).action_draft)
            self._refused(lambda u=user: draft.with_user(u).write({"amount": 1}))
            self._refused(draft.with_user(user).unlink)
        for user in (self.daan, self.bram):
            self._refused(request.with_user(user).action_cancel)

    def test_import_and_mass_edit(self):
        request = self._request(self.kind)
        xmlid = "__import__.pan_request"
        self.env["ir.model.data"].create(
            {
                "module": "__import__",
                "name": "pan_request",
                "model": request._name,
                "res_id": request.id,
            }
        )
        for user in (self.anna, self.admin):
            requests = self.env["pan.approval.request"].with_user(user)
            for header, row in (
                (
                    ["name", "type_id/.id", "state"],
                    ["Mine", str(self.kind.id), "Approved"],
                ),
                (["id", "state"], [xmlid, "Approved"]),
                (["id", "amount"], [xmlid, "5000"]),
            ):
                result = requests.load(header, [row])
                self.assertFalse(result["ids"], header)
        draft = self._request(self.kind, submit=False)
        self._refused(lambda: (draft + request).write({"amount": 5000}))
        self.env.invalidate_all()
        self.assertEqual((request.state, request.amount), ("submitted", 0))

    def test_file_somebody_cannot_read(self):
        secret = self._file("salary.pdf", user=self.daan)
        for ids in (secret.ids,):
            self._refused(lambda i=ids: self._request(self.kind, file_ids=i))
            draft = self._request(self.kind, submit=False)
            self._refused(lambda i=ids, d=draft: d.write({"file_ids": i}))
        other = self._request(
            self.kind, user=self.daan, file_ids=self._file(user=self.daan).ids
        )
        self._refused(
            lambda: self._request(self.kind, file_ids=other.sudo().file_ids.ids)
        )

    def test_officer_rights_do_not_answer(self):
        self.assertTrue(self.officer.has_group(OFFICER))
        request = self._request(self.kind)
        self.assertFalse(request.with_user(self.officer).to_answer)
