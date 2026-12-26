# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError

from .guard import is_own

REQUEST = "pan.approval.request"


class MailActivityType(models.Model):
    _inherit = "mail.activity.type"

    category = fields.Selection(
        selection_add=[("pan_approval", "Approval")],
        ondelete={"pan_approval": "set default"},
    )


class MailActivity(models.Model):
    """The reminder of an approver goes when they answer, not before."""

    _inherit = "mail.activity"

    def _pan_reminders(self):
        """The ones with a pending answer behind them. An automation rule can make others, also
        on another model."""
        ours = self.sudo().filtered(
            lambda a: (
                a.active
                and a.activity_category == "pan_approval"
                and a.res_model == REQUEST
            )
        )
        requests = self.env[REQUEST].sudo().browse(ours.mapped("res_id"))
        waits = {
            (line.request_id.id, line.user_id)
            for line in requests.exists().approver_ids
            if line.state == "pending"
        }
        return ours.filtered(lambda a: (a.res_id, a.user_id) in waits)

    def _pan_check_approval(self):
        if not (self.env.su or is_own(self.env)) and self._pan_reminders():
            raise UserError(self.env._("Approve or refuse the request."))

    def _pan_check_by_hand(self):
        """Only Submit asks for an approval: one made by hand has no request behind it."""
        if self.env.su or is_own(self.env):
            return
        if any(a.activity_category == "pan_approval" for a in self.sudo()):
            raise UserError(self.env._("Submit a request to ask for an approval."))

    @api.model_create_multi
    def create(self, vals_list):
        activities = super().create(vals_list)
        activities._pan_check_by_hand()
        return activities

    def _to_store_defaults(self, target):
        return super()._to_store_defaults(target) + [
            Store.Attr(
                "pan_submit_round",
                lambda a: a.env[REQUEST].sudo().browse(a.res_id).submit_round,
                predicate=lambda a: bool(a._pan_reminders()),
            )
        ]

    def write(self, vals):
        if vals.keys() & {
            "active",
            "activity_type_id",
            "res_id",
            "res_model_id",
            "user_id",
        }:
            self._pan_check_approval()
        res = super().write(vals)
        if "activity_type_id" in vals:
            self._pan_check_by_hand()
        return res

    def _action_done(self, feedback=False, attachment_ids=None):
        self._pan_check_approval()
        return super()._action_done(feedback=feedback, attachment_ids=attachment_ids)

    @api.ondelete(at_uninstall=False)
    def _unlink_pan_approval(self):
        self._pan_check_approval()


class MailActivitySchedule(models.TransientModel):
    _inherit = "mail.activity.schedule"

    # Odoo's own domain, without what only Submit can make.
    activity_type_id = fields.Many2one(
        domain="[('category', '!=', 'pan_approval'), "
        "'|', ('res_model', '=', False), ('res_model', '=', res_model)]"
    )
