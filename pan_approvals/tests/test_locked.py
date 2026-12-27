# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError
from odoo.fields import Command

from .common import ApprovalCase


class TestLocked(ApprovalCase):
    """What was submitted stays as it is, whoever asks and by whichever door."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.kind = cls._type(cls.bram)

    def _submitted(self, **vals):
        return self._request(
            self.kind,
            amount=100,
            line_ids=[Command.create({"name": "Desk", "quantity": 2})],
            file_ids=self._file().ids,
            **vals,
        )

    def _refused(self, *attempts):
        for attempt in attempts:
            with self.assertRaises(UserError), self.cr.savepoint():
                attempt()

    def test_content(self):
        for state in ("submitted", "approved"):
            request = self._submitted()
            if state == "approved":
                self._as(request, self.bram).action_approve()
            self.assertEqual(request.state, state)
            line, file = request.line_ids, request.file_ids
            other_type = self._type(self.bram)
            for user in (self.anna, self.manager, self.admin):
                as_user = request.with_user(user)
                for vals in (
                    {"amount": 5000},
                    {"name": "Two laptops"},
                    {"reason": "<p>Other</p>"},
                    {"type_id": other_type.id},
                    {"user_id": self.daan.id},
                    {"currency_id": self.env.ref("base.USD").id},
                    {"chosen_user_ids": [Command.link(self.daan.id)]},
                    {"optional_user_ids": [Command.link(self.daan.id)]},
                    {"line_ids": [Command.create({"name": "Chair"})]},
                    {"line_ids": [Command.update(line.id, {"quantity": 99})]},
                    {"line_ids": [Command.clear()]},
                    {"file_ids": [Command.clear()]},
                ):
                    self._refused(lambda r=as_user, v=vals: r.write(v))
                self._refused(
                    lambda u=user, x=line: x.with_user(u).write({"quantity": 99}),
                    lambda u=user, x=line: x.with_user(u).unlink(),
                    lambda u=user, r=request: (
                        self.env["pan.approval.line"]
                        .with_user(u)
                        .create({"request_id": r.id, "name": "Chair"})
                    ),
                    lambda u=user, x=file: x.with_user(u).write({"raw": b"second"}),
                    lambda u=user, x=file: x.with_user(u).write({"name": "other.pdf"}),
                    lambda u=user, x=file: x.with_user(u).write({"res_id": 0}),
                    lambda u=user, x=file: x.with_user(u).unlink(),
                )
            # The chatter deletes a file with superuser rights.
            self._refused(
                file.sudo()._delete_and_notify,
                lambda r=request: r.sudo().write({"amount": 1}),
                lambda x=line: x.sudo().write({"quantity": 1}),
            )
            self.env.invalidate_all()
            self.assertEqual((request.amount, line.quantity), (100, 2))
            self.assertEqual(file.raw, b"first")

    def test_line_moved_between_requests(self):
        submitted = self._submitted()
        draft = self._request(
            self.kind, submit=False, line_ids=[Command.create({"name": "Chair"})]
        )
        theirs = self._request(self.kind, user=self.daan, submit=False)
        self._refused(
            lambda: draft.line_ids.write({"request_id": submitted.id}),
            lambda: submitted.line_ids.write({"request_id": draft.id}),
            lambda: draft.line_ids.write({"request_id": theirs.id}),
            lambda: draft.line_ids.sudo().write({"request_id": theirs.id}),
        )
        self.env.invalidate_all()
        self.assertEqual(submitted.line_ids.name, "Desk")

    def test_file_added_later_is_not_what_was_approved(self):
        request = self._submitted()
        later = self._file("later.pdf", res_model=request._name, res_id=request.id)
        self.assertEqual(len(request.file_ids), 1)
        later.unlink()

    def test_deleting_the_message_does_not_delete_the_file(self):
        request = self._request(self.kind, submit=False)
        file = self._file(res_model=request._name, res_id=request.id)
        message = request.message_post(
            body="Here it is", message_type="comment", attachment_ids=file.ids
        )
        request.action_submit()
        self._refused(
            lambda: request._message_update_content(message, body="", attachment_ids=[])
        )
        self.assertTrue(file.exists())

    def test_back_to_draft_opens_and_clears(self):
        request = self._submitted()
        self._as(request, self.bram).action_approve()
        request.action_draft()
        self.assertEqual((request.state, self._answers(request)), ("draft", {}))
        self.cr.precommit.run()  # what was made in this transaction is not tracked
        request.write({"amount": 5000})
        request.line_ids.quantity = 3
        self.env.flush_all()
        self.cr.precommit.run()  # the tracking
        history = self._history(request)
        self.assertIn("all answers are cleared", history)
        self.assertIn("quote.pdf", history)
        self.assertIn("Desk", history)
        tracked = request.sudo().message_ids.tracking_value_ids
        self.assertIn(
            (100, 5000), [(t.old_value_float, t.new_value_float) for t in tracked]
        )

    def test_picture_from_elsewhere(self):
        request = self._request(
            self.kind,
            submit=False,
            reason='<p>See <img src="https://example.com/price.png"></p>',
        )
        self._refused(request.action_submit)
        theirs = self._file("a.png", user=self.daan)
        request.reason = f'<p><img src="/web/image/{theirs.id}"></p>'
        self._refused(request.action_submit)
        mine = self._file("b.png")
        request.reason = f'<p><img src="/web/image/{mine.id}-abc/b.png"></p>'
        request.action_submit()
        self.assertEqual(request.file_ids, mine)

    def test_a_field_of_another_module_is_locked_too(self):
        content = self.env["pan.approval.request"]._content_fields()
        self.assertTrue({"amount", "reason", "file_ids", "type_id"} <= content)
        self.assertFalse(
            {"message_ids", "activity_ids", "message_follower_ids"} & content
        )
