# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from .guard import is_own


class MailActivityType(models.Model):
    _inherit = "mail.activity.type"

    category = fields.Selection(
        selection_add=[("pan_approval", "Approval")],
        ondelete={"pan_approval": "set default"},
    )


class MailActivity(models.Model):
    """The reminder of an approver goes when they answer, not before."""

    _inherit = "mail.activity"

    def _pan_check_approval(self):
        if self.env.su or is_own(self.env):
            return
        if any(a.active and a.activity_category == "pan_approval" for a in self.sudo()):
            raise UserError(self.env._("Approve or refuse the request."))

    def write(self, vals):
        if vals.keys() & {
            "active",
            "activity_type_id",
            "res_id",
            "res_model_id",
            "user_id",
        }:
            self._pan_check_approval()
        return super().write(vals)

    def _action_done(self, feedback=False, attachment_ids=None):
        self._pan_check_approval()
        return super()._action_done(feedback=feedback, attachment_ids=attachment_ids)

    @api.ondelete(at_uninstall=False)
    def _unlink_pan_approval(self):
        self._pan_check_approval()
