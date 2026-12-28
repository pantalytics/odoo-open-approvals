# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from .guard import is_own


class PanApprovalLine(models.Model):
    _name = "pan.approval.line"
    _description = "Product to Approve"
    _order = "sequence, id"
    _rec_name = "name"
    _check_company_auto = True

    request_id = fields.Many2one(
        "pan.approval.request", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="request_id.company_id")
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        "product.product", ondelete="restrict", check_company=True
    )
    name = fields.Text(
        "Description", compute="_compute_name", store=True, readonly=False
    )
    quantity = fields.Float(default=1.0, digits="Product Unit", required=True)
    uom_id = fields.Many2one(
        "uom.uom",
        "Unit",
        compute="_compute_uom_id",
        store=True,
        readonly=False,
        ondelete="restrict",
    )

    @api.depends("product_id")
    def _compute_name(self):
        for line in self:
            if line.product_id:
                line.name = line.product_id.display_name
            elif not line.name:
                line.name = False

    @api.depends("product_id")
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.product_id.uom_id or line.uom_id

    def _check_open(self):
        if not is_own(self.env):
            self.request_id._check_draft()

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_open()
        return lines

    def write(self, vals):
        self._check_open()
        if any(
            line.request_id.id != vals.get("request_id", line.request_id.id)
            for line in self
        ):
            raise UserError(self.env._("A product stays on its own request."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_open(self):
        self._check_open()

    def _check_complete(self):
        for line in self:
            if not (line.product_id or line.name) or line.quantity <= 0:
                raise UserError(
                    self.env._("Every product needs a description and a quantity.")
                )
