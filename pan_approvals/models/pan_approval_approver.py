# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError

from .guard import is_own

ANSWERS = [
    ("waiting", "Waiting"),
    ("pending", "To Approve"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("not_needed", "Not Needed"),
]


class PanApprovalApprover(models.Model):
    """Who has to answer a request, and what they said. The methods of the request make and
    change these; nobody has the right to write one."""

    _name = "pan.approval.approver"
    _description = "Approver"
    _order = "sequence, id"
    _rec_name = "user_id"

    request_id = fields.Many2one(
        "pan.approval.request", required=True, index=True, ondelete="cascade"
    )
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one(
        "res.users", "Approver", required=True, index=True, ondelete="restrict"
    )
    required = fields.Boolean()
    counts = fields.Boolean("Counts for the Minimum", default=True)
    made_follower = fields.Boolean(help="Follows because they were asked.")
    state = fields.Selection(ANSWERS, "Status", required=True, default="waiting")
    answer_date = fields.Datetime("Answered On")
    reason = fields.Text()
    instead_of_id = fields.Many2one("res.users", "Instead Of", ondelete="restrict")

    _unique_user = models.Constraint(
        "UNIQUE(request_id, user_id)", "Somebody is on this request twice."
    )

    def _check_own(self):
        if not is_own(self.env):
            raise AccessError(
                self.env._(
                    "Approvers and their answers are only changed with Submit, Approve, "
                    "Refuse, Withdraw and Delegate."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        self._check_own()
        return super().create(vals_list)

    def write(self, vals):
        self._check_own()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_own(self):
        self._check_own()

    def _stop_following(self):
        """Who only follows because they were asked does not read the draft after it."""
        for user, lines in self.filtered("made_follower").grouped("user_id").items():
            lines.request_id.message_unsubscribe(user.sudo().partner_id.ids)
        self.made_follower = False
