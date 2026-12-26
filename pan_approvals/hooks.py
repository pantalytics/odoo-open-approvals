# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """The starter types go with their table. Deleting them as records first, as Odoo does with
    what a module shipped, fails on the requests that use them. Their numbers are Odoo's own."""
    env["ir.model.data"].search(
        [("module", "=", "pan_approvals"), ("model", "=", "pan.approval.type")]
    ).unlink()
    env["ir.sequence"].search([("code", "=", "pan.approval.type")]).unlink()
