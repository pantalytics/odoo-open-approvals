# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError

from .guard import is_own

REQUEST = "pan.approval.request"
CONTENT = {"body", "subject", "attachment_ids"}
FACTS = {
    "author_id",
    "author_guest_id",
    "create_uid",
    "date",
    "email_from",
    "message_type",
    "model",
    "parent_id",
    "res_id",
    "subtype_id",
    "tracking_value_ids",
}


class MailMessage(models.Model):
    """The history of a request is part of the approval: Odoo lets the author of a line in the
    chatter rewrite it over RPC, and the requester delete it."""

    _inherit = "mail.message"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not is_own(self.env):
            vals_list = [self._pan_as_comment(vals) for vals in vals_list]
        messages = super().create(vals_list)
        if not self.env.su and any(
            message.model == REQUEST and vals.get("model") != REQUEST
            for message, vals in zip(messages.sudo(), vals_list)
        ):
            raise AccessError(self.env._("Post a message on the request itself."))
        return messages

    def _pan_as_comment(self, vals):
        """What a user posts on a request is a comment of that user, of now."""
        if vals.get("model") != REQUEST:
            return vals
        partner = self.env.user.partner_id
        vals = {
            **vals,
            "author_id": partner.id,
            "email_from": partner.email_formatted,
            "date": fields.Datetime.now(),
            "tracking_value_ids": False,
            "author_guest_id": False,
        }
        if vals.get("message_type") != "user_notification":
            vals["message_type"] = "comment"
        return vals

    def write(self, vals):
        if vals.keys() & (CONTENT | FACTS):
            self._pan_check_history(FACTS & vals.keys())
            if vals.get("model") == REQUEST and not is_own(self.env):
                raise AccessError(
                    self.env._("The history of an approval request cannot be changed.")
                )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_pan_history(self):
        self._pan_check_history(False)

    def _pan_check_history(self, facts):
        if is_own(self.env):
            return
        partner = self.env.user.partner_id
        for message in self.sudo():
            if message.model != REQUEST or message.message_type == "user_notification":
                continue
            mine = message.message_type == "comment" and message.author_id == partner
            if message.message_type == "notification" or not (
                self.env.su or (mine and not facts)
            ):
                raise AccessError(
                    self.env._("The history of an approval request cannot be changed.")
                )
