# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import UserError

from .common import ApprovalCase


class TestAnswer(ApprovalCase):
    def _waiting_for(self, user):
        return (
            self.env["pan.approval.request"]
            .with_user(user)
            .search([("to_answer", "=", True)])
        )

    def test_to_approve_is_what_waits_for_me(self):
        kind = self._type(self.bram, self.carla, minimum=2)
        first, second = self._request(kind), self._request(kind)
        self.assertEqual(self._waiting_for(self.bram), second + first)
        self.assertEqual(kind.with_user(self.bram).to_approve_count, 2)
        first.with_user(self.bram).action_approve()
        self.assertEqual(self._waiting_for(self.bram), second)
        self.assertFalse(self._waiting_for(self.anna))
        self.assertFalse(self._waiting_for(self.officer))

    def test_minimum(self):
        request = self._request(self._type(self.bram, self.carla, self.daan, minimum=2))
        request.with_user(self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        request.with_user(self.carla).action_approve()
        self.assertEqual(request.state, "approved")
        self.assertEqual(self._answers(request)["Daan"], "not_needed")
        self.assertFalse(self._reminded(request))
        with self.assertRaisesRegex(UserError, "is Approved"):
            request.with_user(self.daan).action_refuse("No")

    def test_required(self):
        kind = self._type(self.bram, self.carla, required=self.carla)
        request = self._request(kind)
        request.with_user(self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        request.with_user(self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_refusal(self):
        optional = self._request(self._type(self.bram, self.carla))
        optional.with_user(self.bram).action_refuse("No")
        self.assertEqual(optional.state, "submitted")
        optional.with_user(self.carla).action_refuse("No")
        self.assertEqual(optional.state, "refused")

        both = self._request(self._type(self.bram, self.carla, minimum=2))
        both.with_user(self.bram).action_refuse("No")
        self.assertEqual(both.state, "refused")
        self.assertEqual(self._answers(both)["Carla"], "not_needed")

        required = self._request(self._type(self.bram, self.carla, required=self.bram))
        required.with_user(self.bram).action_refuse("No")
        self.assertEqual(required.state, "refused")

    def test_in_order(self):
        kind = self._type(self.bram, self.carla, in_order=True, minimum=2)
        request = self._request(kind)
        self.assertEqual(
            self._answers(request), {"Bram": "pending", "Carla": "waiting"}
        )
        self.assertEqual(self._reminded(request), self.bram)
        self.assertFalse(self._waiting_for(self.carla))
        with self.assertRaisesRegex(UserError, "not waiting for you yet"):
            request.with_user(self.carla).action_approve()
        request.with_user(self.bram).action_approve()
        self.assertEqual(self._reminded(request), self.carla)
        request.with_user(self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_in_order_after_a_refusal(self):
        request = self._request(self._type(self.bram, self.carla, in_order=True))
        request.with_user(self.bram).action_refuse("Not mine")
        self.assertEqual(self._answers(request)["Carla"], "pending")

    def test_refuse_asks_for_a_reason(self):
        request = self._request(self._type(self.bram)).with_user(self.bram)
        for reason in (False, "", "  "):
            action = request.action_refuse(reason)
            self.assertEqual(action["res_model"], "pan.approval.refuse")
            self.assertEqual(request.state, "submitted")
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.bram)
            .with_context(**action["context"])
            .create({"reason": "Too expensive"})
        )
        wizard.action_refuse()
        line = request.approver_ids
        self.assertEqual((line.state, line.reason), ("refused", "Too expensive"))
        self.assertIn("Too expensive", self._history(request))

    def test_withdraw(self):
        request = self._request(self._type(self.bram, self.carla))
        request.with_user(self.bram).action_approve()
        request.with_user(self.bram).action_withdraw()
        self.assertEqual(request.state, "submitted")
        self.assertEqual(
            self._answers(request), {"Bram": "pending", "Carla": "pending"}
        )
        self.assertEqual(self._reminded(request), self.bram + self.carla)
        self.assertIn("Withdrew", self._history(request))
        with self.assertRaisesRegex(UserError, "did not answer"):
            request.with_user(self.carla).action_withdraw()

    def test_withdraw_in_order(self):
        kind = self._type(self.bram, self.carla, in_order=True, minimum=2)
        request = self._request(kind)
        request.with_user(self.bram).action_approve()
        request.with_user(self.carla).action_approve()
        with self.assertRaisesRegex(UserError, "Carla answered after you"):
            request.with_user(self.bram).action_withdraw()
        request.with_user(self.carla).action_withdraw()
        request.with_user(self.bram).action_withdraw()
        self.assertEqual(
            self._answers(request), {"Bram": "pending", "Carla": "waiting"}
        )

    def test_reminder_stays_until_the_answer(self):
        request = self._request(self._type(self.bram))
        activity = request.sudo().activity_ids
        for user in (self.bram, self.anna):
            mine = activity.with_user(user)
            for attempt in (
                mine.action_done,
                mine.action_feedback,
                mine.action_archive,
                mine.unlink,
                lambda act=mine: act.write({"user_id": self.anna.id}),
            ):
                with self.assertRaises(UserError):
                    attempt()
        activity.with_user(self.bram).action_reschedule_nextweek()
        request.with_user(self.bram).action_approve()
        self.assertFalse(self._reminded(request))

    def test_question_reaches_the_requester(self):
        request = self._request(self._type(self.bram))
        message = request.with_user(self.bram).message_post(
            body="Which one?", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        self.assertIn(
            self.anna.partner_id, message.sudo().notification_ids.res_partner_id
        )
        self.assertEqual(request.state, "submitted")

    def test_double_click_and_old_tab(self):
        request = self._request(self._type(self.bram, self.carla, minimum=2))
        mine = request.with_user(self.bram)
        mine.action_approve()
        mine.action_approve()
        self.assertEqual(self._history(request).count("Approved"), 1)
        with self.assertRaisesRegex(UserError, "Withdraw your answer"):
            mine.action_refuse("Changed my mind")
        self.assertEqual(self._answers(request)["Bram"], "approved")
        request.with_user(self.carla).action_approve()
        mine.action_approve()  # a click after the decision changes nothing
        self.assertEqual(self._history(request).count("Approved"), 2)

    def test_batch_is_all_or_nothing(self):
        kind = self._type(self.bram)
        mine = self._request(kind)
        other = self._request(self._type(self.carla))
        with self.assertRaises(UserError), self.cr.savepoint():
            (mine + other).with_user(self.bram).action_approve()
        self.env.invalidate_all()
        self.assertEqual(mine.state, "submitted")
