# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.mail.tools.discuss import Store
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
        self._as(first, self.bram).action_approve()
        self.assertEqual(self._waiting_for(self.bram), second)
        self.assertFalse(self._waiting_for(self.anna))
        self.assertFalse(self._waiting_for(self.officer))

    def test_says_what_was_answered(self):
        """In a list the next request is under the pointer by then."""
        kind = self._type(self.bram)
        request = self._as(self._request(kind, name="Whiteboard"), self.bram)
        told = request.action_approve()
        self.assertEqual(told["tag"], "pan_approval_answered")
        self.assertEqual(told["params"], {"message": "Approved: Whiteboard"})
        self.assertFalse(request.action_approve())  # the second click did nothing
        many = self._request(kind)
        for _n in range(5):
            many += self._request(kind)
        told = self._as(many, self.bram).action_approve()
        self.assertEqual(told["params"], {"message": "Approved: 6"})
        request = self._as(self._request(kind, name="Chair"), self.bram)
        wizards = self.env["pan.approval.refuse"].with_user(self.bram)
        action = request.action_refuse()
        wizard = wizards.with_context(**action["context"]).create({"reason": "No"})
        told = wizard.action_refuse()
        self.assertEqual(told["params"], {"message": "Refused: Chair"})

    def test_actions_have_views(self):
        """An activity runs what the method returns itself: Odoo does not add the views then."""
        request = self._as(self._request(self._type(self.bram)), self.bram)
        kind = request.type_id
        for action in (
            request.action_refuse(),
            kind.action_new_request(),
            kind.action_to_approve(),
        ):
            self.assertIn("form", [kind for _id, kind in action["views"]])

    def test_minimum(self):
        request = self._request(self._type(self.bram, self.carla, self.daan, minimum=2))
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")
        self.assertEqual(self._answers(request)["Daan"], "not_needed")
        self.assertFalse(self._reminded(request))
        with self.assertRaisesRegex(UserError, "is Approved"):
            self._as(request, self.daan).action_refuse("No")

    def test_required(self):
        kind = self._type(self.bram, self.carla, required=self.carla)
        request = self._request(kind)
        self._as(request, self.bram).action_approve()
        self.assertEqual(request.state, "submitted")
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_refusal(self):
        optional = self._request(self._type(self.bram, self.carla))
        self._as(optional, self.bram).action_refuse("No")
        self.assertEqual(optional.state, "submitted")
        self._as(optional, self.carla).action_refuse("No")
        self.assertEqual(optional.state, "refused")

        both = self._request(self._type(self.bram, self.carla, minimum=2))
        self._as(both, self.bram).action_refuse("No")
        self.assertEqual(both.state, "refused")
        self.assertEqual(self._answers(both)["Carla"], "not_needed")

        required = self._request(self._type(self.bram, self.carla, required=self.bram))
        self._as(required, self.bram).action_refuse("No")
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
            self._as(request, self.carla).action_approve()
        self._as(request, self.bram).action_approve()
        self.assertEqual(self._reminded(request), self.carla)
        self._as(request, self.carla).action_approve()
        self.assertEqual(request.state, "approved")

    def test_in_order_after_a_refusal(self):
        request = self._request(self._type(self.bram, self.carla, in_order=True))
        self._as(request, self.bram).action_refuse("Not mine")
        self.assertEqual(self._answers(request)["Carla"], "pending")

    def test_refuse_asks_for_a_reason(self):
        request = self._as(self._request(self._type(self.bram)), self.bram)
        for reason in (False, "", "  "):
            action = request.action_refuse(reason)
            self.assertEqual(action["res_model"], "pan.approval.refuse")
            self.assertEqual(request.state, "submitted")
        wizards = self.env[action["res_model"]].with_user(self.bram)
        wizards = wizards.with_context(**action["context"])
        with self.assertRaisesRegex(UserError, "Give a reason"):
            wizards.create({"reason": "   "}).action_refuse()
        self.assertEqual(request.state, "submitted")
        wizards.create({"reason": " Too expensive "}).action_refuse()
        line = request.approver_ids
        self.assertEqual((line.state, line.reason), ("refused", "Too expensive"))
        self.assertIn("Too expensive", self._history(request))

    def test_withdraw(self):
        request = self._request(self._type(self.bram, self.carla))
        self._as(request, self.bram).action_approve()
        request.with_user(self.bram).action_withdraw()
        self.assertEqual(request.state, "submitted")
        self.assertEqual(
            self._answers(request), {"Bram": "pending", "Carla": "pending"}
        )
        self.assertFalse(any(request.approver_ids.mapped("answer_date")))
        self.assertEqual(self._reminded(request), self.bram + self.carla)
        self.assertIn("Withdrew", self._history(request))
        with self.assertRaisesRegex(UserError, "did not answer"):
            request.with_user(self.carla).action_withdraw()

    def test_withdraw_in_order(self):
        kind = self._type(self.bram, self.carla, in_order=True, minimum=2)
        request = self._request(kind)
        self._as(request, self.bram).action_approve()
        self._as(request, self.carla).action_approve()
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
        self._as(request, self.bram).action_approve()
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
        mine = self._as(request, self.bram)
        mine.action_approve()
        mine.action_approve()
        self.assertEqual(self._history(request).count("Approved"), 1)
        with self.assertRaisesRegex(UserError, "Withdraw your answer"):
            mine.action_refuse("Changed my mind")
        self.assertEqual(self._answers(request)["Bram"], "approved")
        self._as(request, self.carla).action_approve()
        mine.action_approve()  # a click after the decision changes nothing
        self.assertEqual(self._history(request).count("Approved"), 2)

    def test_batch_is_all_or_nothing(self):
        kind = self._type(self.bram)
        mine = self._request(kind)
        other = self._request(self._type(self.carla))
        with self.assertRaises(UserError), self.cr.savepoint():
            self._as(mine + other, self.bram).action_approve()
        self.env.invalidate_all()
        self.assertEqual(mine.state, "submitted")

    def test_withdraw_a_refusal(self):
        """The reason goes with the answer."""
        request = self._request(self._type(self.bram))
        self._as(request, self.bram).action_refuse("Too expensive")
        request.with_user(self.bram).action_withdraw()
        self.assertFalse(request.approver_ids.reason)
        self.assertFalse(request.decision_date)

    def test_chosen_answer_first(self):
        """Who the requester adds comes before the approvers of the type."""
        kind = self._type(self.bram, choose_approvers="optional", in_order=True)
        request = self._request(kind, chosen_user_ids=self.carla.ids)
        self.assertEqual(
            self._answers(request), {"Carla": "pending", "Bram": "waiting"}
        )

    def test_approver_is_told(self):
        request = self._request(self._type(self.bram, self.carla, in_order=True))
        told = self._told(request, self.bram)
        self.assertEqual(len(told), 1)
        self.assertIn("To Approve", told.body)
        self.assertFalse(self._told(request, self.carla))

    def test_changed_after_it_was_opened(self):
        """An old screen, a second tab, a card in a list: the answer is about what it shows."""
        request = self._request(self._type(self.bram), amount=100)
        old = self._as(request, self.bram)
        window = old.action_refuse()
        request.action_draft()
        request.amount = 9000
        request.action_submit()
        action = old.action_approve()
        self.assertEqual(action["tag"], "display_notification")
        self.assertIn("A laptop", action["params"]["message"])
        refusal = (
            self.env["pan.approval.refuse"]
            .with_user(self.bram)
            .with_context(**window["context"])
            .create({"reason": "Too expensive"})
        )
        self.assertEqual(refusal.action_refuse()["tag"], "display_notification")
        # One of many that changed: none of them is answered.
        other = self._request(self._type(self.bram))
        rounds = [*old.env.context["pan_submit_rounds"], [other.id, 1]]
        both = (request + other).with_user(self.bram)
        both.with_context(pan_submit_rounds=rounds).action_approve()
        self.assertEqual(self._answers(request + other), {"Bram": "pending"})
        self.assertEqual(set((request + other).mapped("state")), {"submitted"})
        action = self._as(request, self.bram).action_approve()
        self.assertEqual(action["tag"], "pan_approval_answered")
        self.assertEqual(request.state, "approved")

    def test_answer_that_does_not_say_what_it_saw(self):
        request = self._request(self._type(self.bram)).with_user(self.bram)
        for context in (
            {},
            {"pan_submit_rounds": 1},
            {"pan_submit_rounds": [["a", 1]]},
        ):
            with self.assertRaisesRegex(UserError, "Open the request first"):
                request.with_context(**context).action_approve()
        old = request.with_context(pan_submit_rounds=[[request.id + 1, 1]])
        self.assertEqual(old.action_approve()["tag"], "display_notification")
        self.assertEqual(request.state, "submitted")

    def test_activity_made_by_hand(self):
        """Only Submit asks for an approval. One that is there anyway can be closed."""
        request = self._request(self._type(self.bram))
        kind = self.env.ref("pan_approvals.mail_activity_type_approval")
        activities = self.env["mail.activity"].with_user(self.anna)
        vals = {
            "res_model_id": self.env["ir.model"]._get_id(request._name),
            "res_id": request.id,
            "user_id": self.carla.id,
        }
        with self.assertRaisesRegex(UserError, "Submit a request"):
            activities.create({**vals, "activity_type_id": kind.id})
        todo = self.env.ref("mail.mail_activity_data_todo")
        other = activities.create({**vals, "activity_type_id": todo.id})
        with self.assertRaisesRegex(UserError, "Submit a request"):
            other.write({"activity_type_id": kind.id})
        by_system = activities.sudo().create({**vals, "activity_type_id": kind.id})
        by_system.with_user(self.carla).action_done()
        self.assertEqual(self._reminded(request), self.bram + self.carla)

    def test_activity_that_a_rule_made(self):
        """Only the reminder of who has to answer gets Approve and Refuse. An activity of an
        automation rule, or on a record of another app, opens and closes as any other."""
        request = self._request(self._type(self.bram))
        kind = self.env["mail.activity.type"].create(
            {"name": "Check", "category": "pan_approval"}
        )
        contact = self.env["res.partner"].create({"name": "Contact"})
        made = contact.activity_schedule(
            activity_type_id=kind.id, user_id=self.carla.id
        ) + request.sudo().activity_schedule(
            activity_type_id=kind.id, user_id=self.carla.id
        )
        shown = Store().add(made.with_user(self.carla) + request.sudo().activity_ids)
        rounds = {
            a["id"]: a.get("pan_submit_round")
            for a in shown.get_result()["mail.activity"]
        }
        self.assertFalse(any(rounds[activity.id] for activity in made))
        reminder = request.sudo().activity_ids - made
        self.assertEqual(rounds[reminder.id], request.submit_round)
        made.with_user(self.carla).action_done()

    def test_message_in_the_language_of_who_gets_it(self):
        self.env["res.lang"]._activate_lang("nl_NL")
        self.env["ir.module.module"].search(
            [("name", "=", "pan_approvals")]
        )._update_translations(["nl_NL"])
        self.anna.lang = "nl_NL"
        request = self._request(self._type(self.bram)).with_context(lang="en_US")
        self._as(request, self.bram).action_approve()
        self.assertIn("Goedgekeurd", self._told(request, self.anna).body)
        self.assertIn("Approved", self._history(request))
