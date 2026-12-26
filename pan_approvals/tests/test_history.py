# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime

from odoo.exceptions import UserError

from .common import ApprovalCase


class TestHistory(ApprovalCase):
    """The lines in the chatter say who agreed to what: nobody rewrites them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.kind = cls._type(cls.bram)

    def _refused(self, attempt):
        with self.assertRaises(UserError), self.cr.savepoint():
            attempt()

    def test_lines_stay(self):
        request = self._request(self.kind)
        request.with_user(self.bram).action_approve()
        messages = request.sudo().message_ids
        lines = messages.filtered(lambda m: m.message_type == "notification")
        before = self._history(request)
        self.assertIn("Approved", before)
        for line in lines:
            for user in (self.anna, self.bram, self.manager, self.admin):
                as_user = line.with_user(user)
                for vals in (
                    {"body": "Refused"},
                    {"author_id": self.daan.partner_id.id},
                    {"date": datetime(2020, 1, 1)},
                    {"message_type": "comment"},
                    {"res_id": 0},
                ):
                    self._refused(lambda m=as_user, v=vals: m.write(v))
                self._refused(as_user.unlink)
            self._refused(line.unlink)  # superuser rights
        self.assertEqual(self._history(request), before)

    def test_forged_line(self):
        request = self._request(self.kind)
        boss = self.bram.partner_id
        mine = request.with_user(self.anna)
        posted = mine.message_post(
            body="Approved", author_id=boss.id, message_type="notification"
        )
        made = (
            self.env["mail.message"]
            .with_user(self.anna)
            .create(
                {
                    "model": request._name,
                    "res_id": request.id,
                    "body": "Approved",
                    "author_id": boss.id,
                    "message_type": "notification",
                    "date": datetime(2020, 1, 1),
                }
            )
        )
        for message in (posted + made).sudo():
            self.assertEqual(message.author_id, self.anna.partner_id)
            self.assertEqual(message.message_type, "comment")
            self.assertGreater(message.date, datetime(2026, 1, 1))
        self._refused(lambda: posted.write({"author_id": boss.id}))
        self._refused(
            lambda: (
                self.env["mail.message"]
                .with_user(self.anna)
                .with_context(default_model=request._name, default_res_id=request.id)
                .create({"body": "Approved", "message_type": "notification"})
            )
        )
        self.assertNotIn("Approved", self._history(request))

    def test_comment_of_the_author(self):
        request = self._request(self.kind)
        comment = request.with_user(self.bram).message_post(
            body="Which one?", message_type="comment"
        )
        self._refused(lambda: comment.with_user(self.anna).write({"body": "Yes"}))
        self._refused(comment.with_user(self.anna).unlink)
        comment.with_user(self.bram).write({"body": "Which laptop?"})
        self.assertIn("Which laptop?", comment.body)

    def test_other_records_are_left_alone(self):
        partner = self.env["res.partner"].create({"name": "Contact"})
        message = partner.message_post(body="Note")
        message.write({"body": "Other note"})
        message.unlink()
        self.assertFalse(message.exists())
