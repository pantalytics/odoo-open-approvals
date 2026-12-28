# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from contextlib import contextmanager
from uuid import uuid4

from psycopg2.errors import LockNotAvailable, SerializationFailure

from odoo import SUPERUSER_ID, api
from odoo.addons.pan_approvals.models.guard import own
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.sql_db import db_connect
from odoo.tests import BaseCase, get_db_name, new_test_user, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestAtOnce(BaseCase):
    """Two people at the same moment, each with their own connection to the database. What
    these tests make is really saved, and removed after them."""

    def setUp(self):
        super().setUp()
        with self._user_env(SUPERUSER_ID) as env:
            self.users = {
                name: new_test_user(env, f"pan_{name}_{uuid4().hex}").id
                for name in ("anna", "bram", "carla")
            }
            approvers = [self.users["bram"], self.users["carla"]]
            self.kind_id = (
                env["pan.approval.type"]
                .create(
                    {
                        "name": "At once",
                        "minimum": 2,
                        "approver_ids": [
                            Command.create({"user_id": id_, "required": False})
                            for id_ in approvers
                        ],
                    }
                )
                .id
            )
        self.addCleanup(self._clean)
        with self._user_env(self.users["anna"]) as env:
            request = env["pan.approval.request"].create(
                {
                    "name": "A laptop",
                    "type_id": self.kind_id,
                    "line_ids": [Command.create({"name": "Desk"})],
                }
            )
            request.action_submit()
            self.request_id = request.id

    def _clean(self):
        with self._user_env(SUPERUSER_ID) as env:
            admin = env.ref("base.user_admin")
            requests = env["pan.approval.request"].with_user(admin)
            requests = requests.search([("type_id", "=", self.kind_id)])
            own(requests).write({"state": "cancelled", "was_approved": False})
            requests.unlink()
            env["pan.approval.type"].browse(self.kind_id).unlink()
            users = env["res.users"].browse(self.users.values())
            partners = users.partner_id
            users.unlink()
            partners.unlink()

    @contextmanager
    def _user_env(self, user_id):
        with db_connect(get_db_name()).cursor() as cr:
            yield api.Environment(cr, user_id, {})

    def _request(self, env):
        request = env["pan.approval.request"].browse(self.request_id)
        rounds = [[request.id, request.sudo().submit_round]]
        return request.with_context(pan_submit_rounds=rounds)

    def _state(self):
        with self._user_env(SUPERUSER_ID) as env:
            return self._request(env).state

    def test_one_waits_for_the_other(self):
        """Whatever the second one does, it does not start before the first is ready."""
        doors = {
            "bram": (
                lambda r: r.action_approve(),
                lambda r: r.action_refuse("No"),
                lambda r: r.action_withdraw(),
            ),
            "anna": (
                lambda r: r.action_draft(),
                lambda r: r.action_cancel(),
                lambda r: r.action_submit(),
                lambda r: r.write({"amount": 5}),
                lambda r: r.line_ids.write({"quantity": 5}),
            ),
        }
        with self._user_env(self.users["carla"]) as first:
            self._request(first)._take()
            for name, attempts in doors.items():
                for number, attempt in enumerate(attempts):
                    with (
                        self.subTest(f"{name} {number}"),
                        self._user_env(self.users[name]) as env,
                    ):
                        env.cr.execute("SET LOCAL lock_timeout = '200ms'")
                        with self.assertRaises(LockNotAvailable):
                            attempt(self._request(env))
                        env.cr.rollback()

    def test_two_answers_at_once(self):
        """Neither sees the answer of the other: the second one starts again."""
        with self._user_env(self.users["bram"]) as late:
            request = self._request(late)
            self.assertEqual(
                request.state, "submitted"
            )  # reads, and so has its picture
            with self._user_env(self.users["carla"]) as env:
                self._request(env).action_approve()
            with self.assertRaises(SerializationFailure):
                request.action_approve()
            late.cr.rollback()
        with self._user_env(self.users["bram"]) as env:
            self._request(env).action_approve()
        self.assertEqual(self._state(), "approved")

    @mute_logger("odoo.sql_db")
    def test_answer_after_back_to_draft(self):
        with self._user_env(self.users["bram"]) as late:
            request = self._request(late)
            with self._user_env(self.users["anna"]) as env:
                self._request(env).action_draft()
            with self.assertRaises((SerializationFailure, UserError)):
                request.action_approve()
            late.cr.rollback()
        self.assertEqual(self._state(), "draft")
