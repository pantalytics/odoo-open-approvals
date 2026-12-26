# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64

from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged

OFFICER = "pan_approvals.group_pan_approvals_officer"
MANAGER = "pan_approvals.group_pan_approvals_manager"


@tagged("post_install", "-at_install")
class ApprovalCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))
        cls.anna = cls._user("anna")  # asks
        cls.bram = cls._user("bram")  # approves
        cls.carla = cls._user("carla")  # approves
        cls.daan = cls._user("daan")  # a colleague
        cls.officer = cls._user("olga", OFFICER)
        cls.manager = cls._user("mees", MANAGER)

    @classmethod
    def _user(cls, login, groups="base.group_user", **vals):
        return new_test_user(
            cls.env, login=f"pan_{login}", name=login.title(), groups=groups, **vals
        )

    @classmethod
    def _type(cls, *approvers, required=(), **vals):
        """A type with these approvers, in this order."""
        return cls.env["pan.approval.type"].create(
            {
                "name": "Test",
                "approver_ids": [
                    Command.create(
                        {
                            "user_id": user.id,
                            "required": user in required,
                            "sequence": n,
                        }
                    )
                    for n, user in enumerate(approvers)
                ],
                **vals,
            }
        )

    def _request(self, kind, user=None, submit=True, **vals):
        request = (
            self.env["pan.approval.request"]
            .with_user(user or self.anna)
            .create({"name": "A laptop", "type_id": kind.id, **vals})
        )
        if submit:
            request.action_submit()
        return request

    def _file(self, name="quote.pdf", user=None, **vals):
        return (
            self.env["ir.attachment"]
            .with_user(user or self.anna)
            .create({"name": name, "raw": b"first", **vals})
        )

    def _answers(self, request):
        return {a.user_id.name: a.state for a in request.sudo().approver_ids}

    def _reminded(self, request):
        """Who has a reminder on this request."""
        self.env.invalidate_all()
        return request.sudo().activity_ids.user_id

    def _history(self, request):
        return "\n".join(
            str(m.body)
            for m in request.sudo().message_ids
            if m.message_type == "notification"
        )

    @staticmethod
    def _b64(content):
        return base64.b64encode(content).decode()
