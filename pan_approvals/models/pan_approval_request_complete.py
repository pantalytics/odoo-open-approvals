# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models
from odoo.exceptions import UserError
from odoo.orm.models import LOG_ACCESS_COLUMNS
from odoo.tools import is_html_empty

from .pan_approval_request import OURS

# What a type can ask for, and the field of the request that has it. `period` has two.
ASKED = {
    "date": "date",
    "period": "date_start",
    "amount": "amount",
    "quantity": "quantity",
    "partner": "partner_id",
    "reference": "reference",
    "location": "location",
    "products": "line_ids",
    "files": "file_ids",
}


class PanApprovalRequest(models.Model):
    """What a request needs before it can be submitted. The form says it while somebody fills it
    in, Submit refuses without it: both from `_still_needed`."""

    _inherit = "pan.approval.request"

    def _check_complete(self):
        """Everything the type asks for is there. Returns the approver lines."""
        self.ensure_one()
        kind = self.type_id.sudo()
        if not kind.active:
            raise UserError(self.env._("%s is no longer used.", kind.name))
        if missing := self._still_needed():
            raise UserError(missing)
        if self.date_start and self.date_end and self.date_end < self.date_start:
            raise UserError(self.env._("The period ends before it starts."))
        if self.amount < 0 or self.quantity < 0:
            raise UserError(self.env._("An amount or quantity cannot be negative."))
        self.line_ids._check_complete()
        lines, problems = self._approvers_to_ask()
        if problems or not lines:
            raise UserError(
                "\n".join(problems) or self.env._("Nobody is there to approve this.")
            )
        return lines

    def _still_needed(self):
        """What is not filled in yet, in words, or False."""
        self.ensure_one()
        kind = self.type_id.sudo()
        missing = [
            self._name_missing(name)
            for name in ASKED
            if kind[f"use_{name}"] == "required" and not self._is_filled(name)
        ]
        if not missing and self._says_nothing():
            missing = [self.env._("a subject or a description")]
        return missing and self.env._("Still needed: %s", ", ".join(missing))

    def _name_missing(self, name):
        if name == "period" and self.date_start:
            return self.env._("the end of the period")
        if name == "period" and self.date_end:
            return self.env._("the start of the period")
        return self.type_id._fields[f"use_{name}"]._description_string(self.env)

    def _is_filled(self, name):
        if name == "period":
            return self.date_start and self.date_end
        if name == "files":
            return self._has_file()
        return self[ASKED[name]]

    def _has_file(self):
        """Also one from the chatter: Submit takes it along."""
        if self.sudo().file_ids.filtered(lambda f: f.type == "binary"):
            return True
        here = [("res_model", "=", self._name), ("res_id", "=", self._origin.id)]
        files = self.env["ir.attachment"].sudo()
        return bool(
            self._origin
            and files.search_count([*here, ("type", "=", "binary")], limit=1)
        )

    def _says_nothing(self):
        """The subject is still the name of the type, and nothing else was filled in: an
        approver would not know what it is about. Who has to approve does not say it."""
        name = (self.name or "").strip().lower()
        if name not in ("", (self.type_id.sudo().name or "").strip().lower()):
            return False
        no_detail = OURS.keys() | {
            "name",
            "type_id",
            "user_id",
            "company_id",
            "currency_id",
            "chosen_user_ids",
            "optional_user_ids",
            "reason",
            *LOG_ACCESS_COLUMNS,
        }
        filled = any(
            self[field]
            for field in self._content_fields() - no_detail
            if self._fields[field].store
        )
        return not (filled or not is_html_empty(self.reason) or self._has_file())

    @api.onchange("type_id")
    def _onchange_type_empties(self):
        """What another type asked for would stay on the screen and be asked for. Products and
        files stay: they are work, and in sight."""
        if not self.type_id:
            return
        for name, field in ASKED.items():
            if field not in ("line_ids", "file_ids"):
                if self.type_id[f"use_{name}"] == "no":
                    self[field] = False
        if self.type_id.use_period == "no":
            self.date_end = False
