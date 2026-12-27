# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

USE = [("no", "None"), ("optional", "Optional"), ("required", "Required")]


class PanApprovalType(models.Model):
    _name = "pan.approval.type"
    _description = "Approval Type"
    _inherit = ["mail.thread"]
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True, tracking=True)
    description = fields.Char(translate=True)
    image = fields.Image(max_width=128, max_height=128)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", string="Company", index=True, tracking=True
    )

    use_date = fields.Selection(USE, "Date", required=True, default="no", tracking=True)
    use_period = fields.Selection(
        USE, "Period", required=True, default="no", tracking=True
    )
    use_amount = fields.Selection(
        USE, "Amount", required=True, default="no", tracking=True
    )
    use_quantity = fields.Selection(
        USE, "Quantity", required=True, default="no", tracking=True
    )
    use_partner = fields.Selection(
        USE, "Contact", required=True, default="no", tracking=True
    )
    use_reference = fields.Selection(
        USE, "Reference", required=True, default="no", tracking=True
    )
    use_location = fields.Selection(
        USE, "Location", required=True, default="no", tracking=True
    )
    use_products = fields.Selection(
        USE, "Products", required=True, default="no", tracking=True
    )
    use_files = fields.Selection(
        USE, "Files", required=True, default="optional", tracking=True
    )

    approver_ids = fields.One2many(
        "pan.approval.type.approver", "type_id", "Approvers", copy=True
    )
    use_manager = fields.Selection(
        USE,
        "Employee's Manager",
        required=True,
        default="no",
        tracking=True,
        help="The manager of the requester, as set in Employees.",
    )
    choose_approvers = fields.Selection(
        USE,
        "Chosen by Requester",
        required=True,
        default="no",
        tracking=True,
        help="Required: at least one, who has to approve next to the approvers of the "
        "type. Who the requester chooses only counts for the minimum when the type has no "
        "approvers of its own.",
    )
    minimum = fields.Integer(
        "Minimum Approvals", required=True, default=1, tracking=True
    )
    in_order = fields.Boolean(
        "Approvers in Order", tracking=True, help="One is asked after the other."
    )
    allow_own = fields.Boolean(
        "Own Requests",
        tracking=True,
        help="Approvers can answer requests they made themselves.",
    )
    number_prefix = fields.Char(
        copy=False, tracking=True, help="For example REQ. Empty: no numbers."
    )
    sequence_id = fields.Many2one(
        "ir.sequence", "Numbers", copy=False, readonly=True, groups="base.group_system"
    )

    names_approvers = fields.Boolean(compute="_compute_names_approvers")
    has_employees = fields.Boolean(compute="_compute_has_employees")
    to_approve_count = fields.Integer(compute="_compute_to_approve_count")

    @api.depends("approver_ids", "use_manager")
    def _compute_names_approvers(self):
        for kind in self:
            kind.names_approvers = bool(kind.approver_ids) or kind.use_manager != "no"

    def _compute_has_employees(self):
        self.has_employees = "hr.employee" in self.env

    @api.depends_context("uid")
    def _compute_to_approve_count(self):
        counts = dict(
            self.env["pan.approval.request"]._read_group(
                [("to_answer", "=", True), ("type_id", "in", self.ids)],
                ["type_id"],
                ["__count"],
            )
        )
        for kind in self:
            kind.to_approve_count = counts.get(kind._origin, 0)

    @api.constrains("minimum", "approver_ids", "use_manager", "choose_approvers")
    def _check_minimum(self):
        for kind in self:
            if kind.minimum < 1:
                raise ValidationError(
                    self.env._("%s: at least one approval is needed.", kind.name)
                )
            named = len(kind.approver_ids) + (kind.use_manager != "no")
            if named < kind.minimum and (named or kind.choose_approvers != "required"):
                raise ValidationError(
                    self.env._(
                        "%(type)s: approvals needed: %(minimum)s, approvers: %(count)s.",
                        type=kind.name,
                        minimum=kind.minimum,
                        count=named,
                    )
                )

    @api.constrains("number_prefix", "company_id")
    def _check_number_prefix(self):
        """Two types with one prefix would give the same number twice."""
        for kind in self.filtered("number_prefix"):
            domain = [("id", "!=", kind.id), ("number_prefix", "=", kind.number_prefix)]
            if kind.company_id:
                domain.append(("company_id", "in", [kind.company_id.id, False]))
            others = self.sudo().with_context(active_test=False)
            for other in others.search(domain, limit=1):
                raise ValidationError(
                    self.env._(
                        "%(type)s has the prefix %(prefix)s already.",
                        type=other.name,
                        prefix=kind.number_prefix,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        kinds = super().create(vals_list)
        kinds._sync_sequence()
        return kinds

    def write(self, vals):
        res = super().write(vals)
        if "number_prefix" in vals or "name" in vals:
            self._sync_sequence()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_unused(self):
        requests = self.env["pan.approval.request"].sudo()
        for kind in requests.search([("type_id", "in", self.ids)], limit=1).type_id:
            raise UserError(self.env._("%s has requests. Archive it.", kind.name))

    def _sync_sequence(self):
        """The prefix is the setting, the sequence behind it is ours."""
        for kind in self.sudo().filtered("number_prefix"):
            vals = {
                "name": self.env._("Approvals: %s", kind.name),
                "code": "pan.approval.type",
                "prefix": kind.number_prefix,
                "company_id": False,
            }
            if kind.sequence_id:
                kind.sequence_id.write(vals)
            else:
                kind.sequence_id = (
                    self.env["ir.sequence"].sudo().create({**vals, "padding": 4})
                )

    def _next_number(self):
        self.ensure_one()
        kind = self.sudo()
        return kind.number_prefix and kind.sequence_id.next_by_id()

    def _approver_order(self):
        return self.approver_ids.sorted(lambda a: (a.sequence, a.id)).user_id

    def _log_new_orders(self):
        orders = self.env.cr.precommit.data.pop("pan_approval_order", {})
        bodies = {}
        for kind in self.browse(orders).exists():
            new = kind._approver_order()
            old = orders[kind.id]
            if (new & old).ids != (old & new).ids:
                bodies[kind.id] = self.env._(
                    "Approvers in Order: %s", ", ".join(new.mapped("name"))
                )
        if bodies:
            self.browse(bodies)._message_log_batch(bodies)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        return [
            {**vals, "name": self.env._("%s (copy)", kind.name)}
            if "name" not in (default or {})
            else vals
            for kind, vals in zip(self, vals_list)
        ]

    def action_new_request(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("New Request"),
            "res_model": "pan.approval.request",
            "view_mode": "form",
            "context": {"default_type_id": self.id},
        }

    def action_to_approve(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "pan_approvals.pan_approval_request_action_to_approve"
        )
        action["domain"] = [("to_answer", "=", True), ("type_id", "=", self.id)]
        return action


class PanApprovalTypeApprover(models.Model):
    _name = "pan.approval.type.approver"
    _description = "Approver of a Type"
    _order = "sequence, id"

    type_id = fields.Many2one(
        "pan.approval.type", required=True, index=True, ondelete="cascade"
    )
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one(
        "res.users",
        "Approver",
        required=True,
        ondelete="restrict",
        domain="[('share', '=', False)]",
        context={"active_test": False},
    )
    user_active = fields.Boolean(related="user_id.active", string="Active User")
    required = fields.Boolean(default=True)

    _unique_user = models.Constraint(
        "UNIQUE(type_id, user_id)", "Somebody is on this approval type twice."
    )

    @api.constrains("user_id")
    def _check_user(self):
        for line in self:
            if line.user_id.share:
                raise ValidationError(
                    self.env._(
                        "%s is not an internal user and cannot approve.",
                        line.user_id.name,
                    )
                )

    # Who may approve is as important as the approval: each change is in the history of the type.

    def _describe(self):
        self.ensure_one()
        if self.required:
            return self.env._("%s, required", self.user_id.name)
        return self.user_id.name

    def _log_approvers(self, changes):
        """`changes`: a list of (type, text)."""
        bodies = defaultdict(list)
        for kind, text in changes:
            bodies[kind.id].append(text)
        if bodies:
            self.env["pan.approval.type"].browse(bodies)._message_log_batch(
                {id_: Markup("<br/>").join(texts) for id_, texts in bodies.items()}
            )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._log_approvers(
            [
                (x.type_id, self.env._("Approver added: %s", x._describe()))
                for x in lines
            ]
        )
        return lines

    def _log_order(self):
        """The order counts when they answer one after the other. Dragging one writes each of
        them, so the history gets one line at the end."""
        orders = self.env.cr.precommit.data.setdefault("pan_approval_order", {})
        if not orders:
            self.env.cr.precommit.add(self.env["pan.approval.type"]._log_new_orders)
        for kind in self.type_id:
            orders.setdefault(kind.id, kind._approver_order())

    def write(self, vals):
        if "sequence" in vals:
            self._log_order()
        before = {line: (line.type_id, line._describe()) for line in self}
        res = super().write(vals)
        changes = []
        for line, (kind, text) in before.items():
            if (line.type_id, line._describe()) != (kind, text):
                changes += [
                    (kind, self.env._("Approver removed: %s", text)),
                    (
                        line.type_id,
                        self.env._("Approver added: %s", line._describe()),
                    ),
                ]
        self._log_approvers(changes)
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_log(self):
        self._log_approvers(
            [
                (x.type_id, self.env._("Approver removed: %s", x._describe()))
                for x in self
            ]
        )
