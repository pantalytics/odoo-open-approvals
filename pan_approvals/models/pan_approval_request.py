# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from .guard import is_own, own

STATES = [
    ("draft", "To Submit"),
    ("submitted", "Submitted"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancelled", "Cancelled"),
]
# Only our methods write these, whoever asks. The value is what a new request has.
OURS = {
    "state": "draft",
    "number": False,
    "submit_date": False,
    "submitted_by_id": False,
    "decision_date": False,
    "minimum": 0,
    "in_order": False,
    "allow_own": False,
    "approver_ids": False,
    "submit_round": 0,
    "submitted_reason": False,
    "was_approved": False,
}
OFFICER = "pan_approvals.group_pan_approvals_officer"
MANAGER = "pan_approvals.group_pan_approvals_manager"


class PanApprovalRequest(models.Model):
    _name = "pan.approval.request"
    _description = "Approval Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _rec_names_search = ["name", "number"]
    _check_company_auto = True
    _mail_post_access = "read"

    name = fields.Char("Subject", required=True, tracking=True)
    number = fields.Char(readonly=True, copy=False, index="btree_not_null")
    type_id = fields.Many2one(
        "pan.approval.type",
        "Approval Type",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
        tracking=True,
    )
    user_id = fields.Many2one(
        "res.users",
        "Requested By",
        required=True,
        index=True,
        ondelete="restrict",
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]",
        copy=False,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        "res.currency",
        "Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
        tracking=True,
    )
    state = fields.Selection(
        STATES, "Status", required=True, readonly=True, default="draft", copy=False
    )

    date = fields.Datetime(tracking=True)
    date_start = fields.Datetime("From", tracking=True)
    date_end = fields.Datetime("To", tracking=True)
    amount = fields.Monetary(tracking=True)
    quantity = fields.Float(digits="Product Unit", tracking=True)
    partner_id = fields.Many2one(
        "res.partner",
        "Contact",
        ondelete="restrict",
        check_company=True,
        tracking=True,
    )
    reference = fields.Char(tracking=True)
    location = fields.Char(tracking=True)
    reason = fields.Html("Description")
    line_ids = fields.One2many("pan.approval.line", "request_id", "Products", copy=True)
    file_ids = fields.Many2many(
        "ir.attachment",
        "pan_approval_request_file_rel",
        "request_id",
        "attachment_id",
        "Files",
        copy=False,
        bypass_search_access=True,
    )
    chosen_user_ids = fields.Many2many(
        "res.users",
        "pan_approval_request_chosen_rel",
        "request_id",
        "user_id",
        "Ask Also",
        domain="[('share', '=', False), ('company_ids', 'in', company_id)]",
        context={"active_test": False},  # who left is named, not skipped
    )
    optional_user_ids = fields.Many2many(
        "res.users",
        "pan_approval_request_optional_rel",
        "request_id",
        "user_id",
        "Optional Approvers",
        domain="[('share', '=', False), ('company_ids', 'in', company_id)]",
        context={"active_test": False},
    )

    approver_ids = fields.One2many(
        "pan.approval.approver", "request_id", "Approvers", readonly=True, copy=False
    )
    minimum = fields.Integer("Minimum Approvals", readonly=True, copy=False)
    in_order = fields.Boolean("Approvers in Order", readonly=True, copy=False)
    allow_own = fields.Boolean("May Approve Own Requests", readonly=True, copy=False)
    submitted_by_id = fields.Many2one(
        "res.users", "Submitted By", readonly=True, copy=False, ondelete="restrict"
    )
    submit_date = fields.Datetime("Submitted On", readonly=True, copy=False)
    submit_round = fields.Integer(
        "Times Submitted",
        readonly=True,
        copy=False,
        help="An answer says which of these it is about: what it was asked for can have "
        "changed since.",
    )
    submitted_reason = fields.Char(
        readonly=True, copy=False, help="Hash of the description at the last Submit."
    )
    decision_date = fields.Datetime("Decided On", readonly=True, copy=False)
    was_approved = fields.Boolean(
        readonly=True, copy=False, help="Approved now, or before it was taken back."
    )

    use_date = fields.Selection(related="type_id.use_date", string="Use Date")
    use_period = fields.Selection(related="type_id.use_period", string="Use Period")
    use_amount = fields.Selection(related="type_id.use_amount", string="Use Amount")
    use_quantity = fields.Selection(
        related="type_id.use_quantity", string="Use Quantity"
    )
    use_partner = fields.Selection(related="type_id.use_partner", string="Use Partner")
    use_reference = fields.Selection(
        related="type_id.use_reference", string="Use Reference"
    )
    use_location = fields.Selection(
        related="type_id.use_location", string="Use Location"
    )
    use_products = fields.Selection(
        related="type_id.use_products", string="Use Products"
    )
    use_files = fields.Selection(related="type_id.use_files", string="Use Files")
    choose_approvers = fields.Selection(related="type_id.choose_approvers")
    names_approvers = fields.Boolean(related="type_id.names_approvers")

    is_mine = fields.Boolean(compute="_compute_rights")
    to_answer = fields.Boolean(
        "Waiting for My Answer", compute="_compute_rights", search="_search_to_answer"
    )
    can_withdraw = fields.Boolean(compute="_compute_rights")
    can_cancel = fields.Boolean(compute="_compute_rights")
    can_delegate = fields.Boolean(compute="_compute_rights")
    # On a draft: who would be asked now.
    approver_user_ids = fields.Many2many(
        "res.users",
        string="Asked",
        compute="_compute_approvers",
        search="_search_approver_user_ids",
        context={"active_test": False},
    )
    needed = fields.Integer("Approvals Needed", compute="_compute_approvers")
    problem = fields.Text(compute="_compute_approvers")

    @api.depends("number", "name")
    def _compute_display_name(self):
        for request in self:
            request.display_name = " ".join(
                filter(None, (request.number, request.name))
            )

    # What the user can do. Only for the buttons: each method checks by itself.

    @api.depends("state", "user_id", "approver_ids.state", "approver_ids.user_id")
    @api.depends_context("uid")
    def _compute_rights(self):
        me = self.env.user
        officer, manager = me.has_group(OFFICER), me.has_group(MANAGER)
        for request in self:
            line = request.approver_ids.filtered(lambda a: a.user_id == me)
            request.is_mine = me in request._makers()
            request.to_answer = request.state == "submitted" and line.state == "pending"
            request.can_withdraw = request.state in (
                "submitted",
                "approved",
                "refused",
            ) and line.state in ("approved", "refused")
            request.can_cancel = (request.is_mine or officer) and (
                request.state in ("submitted", "approved")
                or (request.state == "draft" and bool(request.submit_date))
            )
            request.can_delegate = (
                request.state == "submitted"
                and not request.is_mine
                and (manager or line.state in ("pending", "waiting"))
            )

    def _search_to_answer(self, operator, value):
        if operator != "in" or list(value) != [True]:
            return NotImplemented
        return [
            ("state", "=", "submitted"),
            (
                "approver_ids",
                "any",
                [("user_id", "=", self.env.uid), ("state", "=", "pending")],
            ),
        ]

    @api.depends(
        "state",
        "type_id",
        "user_id",
        "company_id",
        "chosen_user_ids",
        "optional_user_ids",
        "approver_ids.state",
        "approver_ids.user_id",
        "name",
        "date",
        "date_start",
        "date_end",
        "amount",
        "quantity",
        "partner_id",
        "reference",
        "location",
        "reason",
        "line_ids",
        "file_ids",
    )
    def _compute_approvers(self):
        for request in self:
            problems = []
            if request.state == "draft":
                lines = []
                if request.type_id:
                    lines, problems = request._approvers_to_ask()
                    if missing := request._still_needed():
                        problems = [missing, *problems]
                users = self.env["res.users"].browse([x["user_id"] for x in lines])
                minimum = request.type_id.minimum
            else:
                lines = request.sudo().approver_ids
                users, minimum = lines.user_id, request.minimum
            if request.state == "submitted":
                for line in lines:
                    if line.state in ("pending", "waiting"):
                        problems += request._why_not_ask(line.user_id)
            request.approver_user_ids = users
            request.needed = self._count_needed(lines, minimum)
            request.problem = "\n".join(problems) or False

    def _search_approver_user_ids(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            return NotImplemented
        return [("approver_ids.user_id", operator, value)]

    # Screen

    @api.onchange("type_id")
    def _onchange_type_id(self):
        company = self.type_id.company_id
        if company and company != self.company_id:
            self.company_id = company
        if self.type_id.choose_approvers == "no":
            self.chosen_user_ids = self.optional_user_ids = False
        # The subject starts as the type, until somebody writes a better one.
        kinds = self.env["pan.approval.type"].with_context(active_test=False)
        if not self.name or kinds.search_count([("name", "=", self.name)], limit=1):
            self.name = self.type_id.name

    @api.onchange("company_id")
    def _onchange_company_id(self):
        self.currency_id = self.company_id.currency_id

    # Writing

    @api.model
    def _content_fields(self):
        """Everything but what the chatter and the activities keep on a record: a field that
        another module adds is content too."""
        free = set(self.env["mail.thread"]._fields) | set(
            self.env["mail.activity.mixin"]._fields
        )
        return set(self._fields) - free

    def _check_ours(self, written):
        if written and not is_own(self.env):
            raise AccessError(
                self.env._(
                    "The status, the number and the approvers of a request are only changed "
                    "with its buttons."
                )
            )

    def _check_requester(self, users):
        """Only an officer asks for somebody else."""
        if self.env.su or users <= self.env.user or self.env.user.has_group(OFFICER):
            return
        raise AccessError(self.env._("You can only make requests of your own."))

    def _lock_rows(self):
        """Nobody else changes these requests until we are done. The update makes a second
        transaction that waited start again: a lock alone would let it go on with what it
        read before."""
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT id FROM pan_approval_request WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
            [self.ids],
            log_exceptions=False,  # Odoo tries again by itself
        )
        self.env.cr.execute(
            "UPDATE pan_approval_request SET write_date = write_date WHERE id = ANY(%s)",
            [self.ids],
            log_exceptions=False,  # Odoo tries again by itself
        )

    def _check_draft(self):
        """Before a change of the request, a line or a file. With the lock, or a change that
        started before Submit could still land after it."""
        self._lock_rows()
        if any(request.state != "draft" for request in self.sudo()):
            raise UserError(
                self.env._(
                    "What was submitted for approval stays as it is. Use Back to Draft to change it."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        self._check_ours(
            any(
                vals.get(name) not in (None, [], start)
                for vals in vals_list
                for name, start in OURS.items()
            )
        )
        # Said here, because the context can have a default for each of them.
        clean = {} if is_own(self.env) else OURS
        requests = super().create([{**vals, **clean} for vals in vals_list])
        self._check_requester(requests.user_id)
        requests._adopt_files()
        return requests

    def write(self, vals):
        if is_own(self.env):
            return super().write(vals)
        self._check_ours(vals.keys() & OURS.keys())
        content = vals.keys() & self._content_fields()
        if content:
            self._check_draft()
        files = self.sudo().file_ids if "file_ids" in vals else None
        res = super().write(vals)
        if vals.get("user_id"):
            self._check_requester(self.user_id)
        if content:
            self.check_access("write")  # not moved to where its user has no access
        if files:
            # Taken off the draft is gone, or Submit would find it on the record again.
            (files - self.sudo().file_ids).unlink()
        if "file_ids" in vals:
            self._adopt_files()
        return res

    def copy(self, default=None):
        copies = super().copy(default)
        for request, copy in zip(self, copies):
            request._copy_description_files(copy)
        return copies

    @api.ondelete(at_uninstall=False)
    def _unlink_allowed(self):
        """A draft nobody saw; and for a manager what did not become an approval."""
        manager = self.env.user.has_group(MANAGER)
        for request in self:
            if request.state == "draft" and not request.submit_date:
                continue
            closed = request.state in ("cancelled", "refused")
            if manager and closed and not request.was_approved:
                continue
            raise UserError(
                self.env._(
                    "A request that was submitted is not deleted. A manager can delete it "
                    "when it is cancelled or refused, and was never approved."
                )
            )

    def unlink(self):
        # The history goes with it.
        self.check_access("unlink")
        self._unlink_allowed()
        return super(PanApprovalRequest, own(self)).unlink()
