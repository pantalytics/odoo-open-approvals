# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models
from odoo.exceptions import UserError

from .guard import is_own

# What Odoo itself writes on a file without changing what is in it.
HARMLESS = {"access_token", "index_content", "thumbnail"}


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _pan_check_approval_files(self):
        """A file that was submitted for approval stays as it is. Superuser rights do not help:
        the chatter deletes files with them."""
        if is_own(self.env):
            return
        ours = self.sudo().filtered(lambda a: a.res_model == "pan.approval.request")
        if not ours:
            return
        requests = self.env["pan.approval.request"].sudo().browse(ours.mapped("res_id"))
        requests = requests.exists()
        requests._lock_rows()
        locked = requests.filtered(lambda r: r.state != "draft")
        for file in locked.file_ids & ours:
            raise UserError(
                self.env._(
                    "%s was submitted for approval and stays as it is.", file.name
                )
            )

    def _pan_changes(self, name, value):
        """Odoo writes the same content again when an administrator moves the storage."""
        if name not in ("raw", "datas", "mimetype"):
            return True
        files = self.sudo().with_context({})  # bin_size would give the size
        return any(file[name] != value for file in files)

    def write(self, vals):
        if any(self._pan_changes(name, vals[name]) for name in vals.keys() - HARMLESS):
            self._pan_check_approval_files()
        return super().write(vals)

    def unlink(self):
        self._pan_check_approval_files()
        return super().unlink()
