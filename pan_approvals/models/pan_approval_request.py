# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command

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
}
OFFICER = "pan_approvals.group_pan_approvals_officer"
PICTURE = re.compile(r"/web/image/(\d+)")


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
    )

    approver_ids = fields.One2many(
        "pan.approval.approver", "request_id", "Approvers", readonly=True, copy=False
    )
    minimum = fields.Integer("Minimum Approvals", readonly=True, copy=False)
    in_order = fields.Boolean("Approvers in Order", readonly=True, copy=False)
    allow_own = fields.Boolean("Own Requests", readonly=True, copy=False)
    submitted_by_id = fields.Many2one(
        "res.users", "Submitted By", readonly=True, copy=False, ondelete="restrict"
    )
    submit_date = fields.Datetime("Submitted On", readonly=True, copy=False)
    decision_date = fields.Datetime("Decided On", readonly=True, copy=False)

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

    is_mine = fields.Boolean(compute="_compute_rights")
    to_answer = fields.Boolean(
        "Waiting for My Answer", compute="_compute_rights", search="_search_to_answer"
    )
    can_withdraw = fields.Boolean(compute="_compute_rights")
    can_cancel = fields.Boolean(compute="_compute_rights")
    problem = fields.Text(compute="_compute_problem")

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
        officer = me.has_group(OFFICER)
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

    @api.depends("state", "type_id", "user_id", "chosen_user_ids", "approver_ids.state")
    def _compute_problem(self):
        for request in self:
            problems = []
            if request.state == "draft" and request.type_id:
                problems = request._approvers_to_ask()[1]
            elif request.state == "submitted":
                open_lines = request.sudo().approver_ids.filtered(
                    lambda a: a.state in ("pending", "waiting")
                )
                for user in open_lines.user_id:
                    problems += request._why_not_ask(user)
            request.problem = "\n".join(problems) or False

    # Screen

    @api.onchange("type_id")
    def _onchange_type_id(self):
        company = self.type_id.company_id
        if company and company != self.company_id:
            self.company_id = company
        if self.type_id.choose_approvers == "no":
            self.chosen_user_ids = False

    @api.onchange("company_id")
    def _onchange_company_id(self):
        self.currency_id = self.company_id.currency_id

    @api.onchange("type_id", "user_id", "chosen_user_ids", "company_id")
    def _onchange_approvers(self):
        """Who will be asked, before the first save."""
        asked = self._approvers_to_ask()[0] if self.type_id else []
        self.approver_ids = [
            Command.clear(),
            *[Command.create(vals) for vals in asked],
        ]
        self.minimum = self.type_id.minimum

    # Writing

    @api.model
    def _content_fields(self):
        """Everything but what the chatter and the activities keep on a record: a field that
        another module adds is content too."""
        free = set(self.env["mail.thread"]._fields) | set(
            self.env["mail.activity.mixin"]._fields
        )
        return set(self._fields) - free

    def _check_values(self, vals):
        if is_own(self.env):
            return
        if any(vals.get(name) not in (None, [], start) for name, start in OURS.items()):
            raise AccessError(
                self.env._(
                    "The status, the number and the approvers of a request are only changed "
                    "with its buttons."
                )
            )
        user = vals.get("user_id")
        if (
            user
            and user != self.env.uid
            and not (self.env.user.has_group(OFFICER) or self.env.su)
        ):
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
        for vals in vals_list:
            self._check_values(vals)
        # Said here, because the context can have a default for each of them.
        clean = {} if is_own(self.env) else OURS
        requests = super().create([{**vals, **clean} for vals in vals_list])
        for request in requests:
            request._check_values({"user_id": request.user_id.id})
        requests._adopt_files()
        own(requests)._sync_approvers()
        return requests

    def write(self, vals):
        if is_own(self.env):
            return super().write(vals)
        if vals.keys() & OURS.keys():
            raise AccessError(
                self.env._(
                    "The status, the number and the approvers of a request are only changed "
                    "with its buttons."
                )
            )
        content = vals.keys() & self._content_fields()
        if content:
            self._check_values(vals)
            self._check_draft()
        files = self.sudo().file_ids if "file_ids" in vals else None
        res = super().write(vals)
        if files:
            # Taken off the draft is gone, or Submit would find it on the record again.
            (files - self.sudo().file_ids).unlink()
        if "file_ids" in vals:
            self._adopt_files()
        if content & {"type_id", "user_id", "company_id", "chosen_user_ids"}:
            own(self)._sync_approvers()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_never_submitted(self):
        if any(request.submit_date or request.state != "draft" for request in self):
            raise UserError(
                self.env._("A request that was submitted cannot be deleted. Cancel it.")
            )

    def unlink(self):
        # The history of a draft goes with it.
        self.check_access("unlink")
        self._unlink_never_submitted()
        return super(PanApprovalRequest, own(self)).unlink()

    def _adopt_files(self):
        """A file that was uploaded before the first save has no record yet. Only the user's
        own: anything else would open a file they cannot read."""
        for request in self:
            for file in request.sudo().file_ids:
                if (file.res_model, file.res_id) == (self._name, request.id):
                    continue
                if file.res_id or file.res_field or file.create_uid != self.env.user:
                    raise AccessError(
                        self.env._("You can only add files that you upload here.")
                    )
                file.write({"res_model": self._name, "res_id": request.id})

    def _gather_files(self):
        """Every file on the request counts, also one from the chatter."""
        for request in self:
            self._check_pictures(request)
        files = (
            self.env["ir.attachment"]
            .sudo()
            .search([("res_model", "=", self._name), ("res_id", "in", self.ids)])
            .grouped("res_id")
        )
        for request in self:
            found = files.get(request.id, self.env["ir.attachment"])
            new = found - request.file_ids
            if new:
                own(request).file_ids = [Command.link(file.id) for file in new]

    def _check_pictures(self, request):
        """A picture in the description that lives elsewhere can change after the approval."""
        for src in re.findall(
            r"""<img[^>]*?\ssrc=["']([^"']*)""", str(request.reason or "")
        ):
            if src.startswith("data:"):
                continue
            found = PICTURE.match(src)
            file = self.env["ir.attachment"].sudo()
            file = file.browse(int(found[1])).exists() if found else file
            if file and not file.res_id and file.create_uid == self.env.user:
                file.write({"res_model": self._name, "res_id": request.id})
            elif (file.res_model, file.res_id) != (self._name, request.id):
                raise UserError(
                    self.env._(
                        "Add the pictures of the description as files, or paste them."
                    )
                )

    # History

    def _log(self, bodies):
        """One line in the chatter of each request, in one insert. bodies: {id: text}"""
        if self:
            own(self)._message_log_batch(bodies)

    def _content_text(self):
        """What the history has to keep of the products and files."""
        self.ensure_one()
        items = [
            f"{line.quantity:g} {line.uom_id.name or ''} {line.name or ''}"
            for line in self.line_ids
        ] + self.file_ids.mapped("name")
        if not items:
            return Markup()
        return Markup("<ul>%s</ul>") % Markup().join(
            Markup("<li>%s</li>") % item for item in items
        )
