# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command

from .guard import own
from .pan_approval_request import OFFICER

MANAGER = "pan_approvals.group_pan_approvals_manager"
OPEN = ("pending", "waiting")


class PanApprovalRequest(models.Model):
    """Submitting, answering and what follows from an answer.

    Each method checks who calls it, takes the requests for itself, and only then works with
    our own rights. A method that a button calls is a method anybody can call over RPC.
    """

    _inherit = "pan.approval.request"

    def _take(self):
        """Nobody else changes these until we are done. The update makes a second transaction
        that waited start again: a lock alone would let it go on with what it read before."""
        self.check_access("read")
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT id FROM pan_approval_request WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
            [self.ids],
        )
        self.env.cr.execute(
            "UPDATE pan_approval_request SET write_date = write_date WHERE id = ANY(%s)",
            [self.ids],
        )
        self.env.invalidate_all()

    def _check_mine(self):
        if any(self.env.user not in request._makers() for request in self.sudo()):
            raise AccessError(self.env._("Only the requester can do this."))

    def _check_state(self, *states):
        names = dict(self._fields["state"]._description_selection(self.env))
        for request in self:
            if request.state not in states:
                raise UserError(
                    self.env._(
                        "%(request)s is %(state)s.",
                        request=request.display_name,
                        state=names[request.state],
                    )
                )

    def _check_not_used(self):
        """For modules that make something of an approved request."""

    # The requester

    def action_submit(self):
        self._take()
        self._check_mine()
        self._check_state("draft")
        self._gather_files()
        now = fields.Datetime.now()
        for request in self:
            lines = request._check_complete()
            kind = request.type_id.sudo()
            own(request).write(
                {
                    "state": "submitted",
                    "number": request.number or kind._next_number(),
                    "submit_date": now,
                    "submitted_by_id": self.env.uid,
                    "decision_date": False,
                    "minimum": kind.minimum,
                    "in_order": kind.in_order,
                    "allow_own": kind.allow_own,
                    "approver_ids": [
                        Command.clear(),
                        *[Command.create({**v, "state": "waiting"}) for v in lines],
                    ],
                }
            )
        self._log(
            {
                r.id: self.env._("Submitted") + r.sudo()._content_text()
                if r.line_ids or r.file_ids
                else self.env._("Submitted")
                for r in self
            }
        )
        self._settle()

    def _check_complete(self):
        """Everything the type asks for is there. Returns the approver lines."""
        self.ensure_one()
        kind = self.type_id.sudo()
        if not kind.active:
            raise UserError(self.env._("%s is no longer used.", kind.name))
        missing = [
            self.type_id._fields[f"use_{name}"]._description_string(self.env)
            for name in (
                "date",
                "period",
                "amount",
                "quantity",
                "partner",
                "reference",
                "location",
                "products",
                "files",
            )
            if kind[f"use_{name}"] == "required" and not self._is_filled(name)
        ]
        if missing:
            raise UserError(self.env._("Still needed: %s", ", ".join(missing)))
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

    def _is_filled(self, name):
        if name == "period":
            return self.date_start and self.date_end
        if name == "products":
            return self.line_ids
        if name == "files":
            return self.sudo().file_ids.filtered(lambda f: f.type == "binary")
        return self[f"{name}_id" if name == "partner" else name]

    def action_draft(self):
        self._take()
        self._check_mine()
        self._check_state("submitted", "approved", "refused", "cancelled")
        self._check_not_used()
        own(self).write(
            {"state": "draft", "decision_date": False, "submitted_by_id": False}
        )
        own(self)._sync_approvers()
        self._log(
            {r.id: self.env._("Back to draft: all answers are cleared") for r in self}
        )
        self._sync_activities()

    def action_cancel(self):
        self._take()
        if not self.env.user.has_group(OFFICER):
            self._check_mine()
        self._check_state("draft", "submitted", "approved")
        self._check_not_used()
        requests = own(self)
        requests.write({"state": "cancelled", "decision_date": fields.Datetime.now()})
        requests.approver_ids.filtered(lambda a: a.state in OPEN).state = "not_needed"
        self._log({r.id: self.env._("Cancelled") for r in self})
        self._sync_activities()
        self._tell_requesters(self.env._("Cancelled"))

    # The approver

    def _my_lines(self):
        """The approver line of this user on each request. Nobody answers for somebody else."""
        self._take()
        lines = own(self).approver_ids.filtered(lambda a: a.user_id == self.env.user)
        for request in self - self.browse(lines.request_id.ids):
            raise AccessError(
                self.env._("You are not an approver of %s.", request.display_name)
            )
        return lines

    def _answer(self, state, reason=False):
        lines = self._my_lines()
        lines = lines.filtered(lambda a: a.state != state)  # a second click
        requests = self.browse(lines.request_id.ids)
        requests._check_state("submitted")
        for line in lines:
            request = line.request_id
            if line.state != "pending":
                raise UserError(
                    self.env._(
                        "Withdraw your answer on %s first.", request.display_name
                    )
                    if line.state in ("approved", "refused")
                    else self.env._(
                        "%s is not waiting for you yet.", request.display_name
                    )
                )
            if not request.allow_own and self.env.user in request._makers():
                raise UserError(self.env._("You cannot approve your own request."))
        lines.write(
            {"state": state, "answer_date": fields.Datetime.now(), "reason": reason}
        )
        text = (
            self.env._("Approved")
            if state == "approved"
            else self.env._("Refused: %s", reason)
        )
        requests._log({r.id: text for r in requests})
        requests._settle()

    def action_approve(self):
        self._answer("approved")

    def action_refuse(self, reason=False):
        """Without a reason: the window that asks for it."""
        if isinstance(reason, str) and reason.strip():
            return self._answer("refused", reason.strip())
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Refuse"),
            "res_model": "pan.approval.refuse",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_ids": self.ids},
        }

    def action_withdraw(self):
        lines = self._my_lines()
        self._check_state("submitted", "approved", "refused")
        self._check_not_used()
        for line in lines:
            request = line.request_id
            if line.state not in ("approved", "refused"):
                raise UserError(
                    self.env._("You did not answer %s.", request.display_name)
                )
            later = request.approver_ids.filtered(
                lambda a: (
                    a.sequence > line.sequence and a.state in ("approved", "refused")
                )
            )
            if request.in_order and later:
                raise UserError(
                    self.env._("%s answered after you.", later[:1].user_id.name)
                )
        requests = lines.request_id
        lines.write({"answer_date": False, "reason": False})
        (
            lines | requests.approver_ids.filtered(lambda a: a.state == "not_needed")
        ).state = "waiting"
        requests.write({"state": "submitted", "decision_date": False})
        self._log({r.id: self.env._("Withdrew the answer") for r in self})
        self._settle()

    # The manager

    def _delegate(self, old, new, reason):
        """Somebody else answers instead of an approver who cannot."""
        self.ensure_one()
        self._take()
        if not self.env.user.has_group(MANAGER):
            raise AccessError(self.env._("Only a manager of Approvals can delegate."))
        self._check_state("submitted")
        if self.env.user in self._makers():
            raise UserError(
                self.env._("Another manager has to delegate on your own request.")
            )
        line = own(self).approver_ids.filtered(lambda a: a.user_id == old)
        if line.state not in OPEN:
            raise UserError(self.env._("%s has nothing to answer.", old.name))
        for problem in self._why_not_ask(new):
            raise UserError(problem)
        if new in line.request_id.approver_ids.user_id:
            raise UserError(self.env._("%s is an approver already.", new.name))
        if not self.allow_own and new in self._makers():
            raise UserError(
                self.env._("%s cannot approve their own request.", new.name)
            )
        line.write({"user_id": new.id, "instead_of_id": (line.instead_of_id or old).id})
        text = self.env._(
            "%(new)s answers instead of %(old)s: %(reason)s",
            new=new.name,
            old=old.name,
            reason=reason,
        )
        self._log({self.id: text})
        self._sync_activities()

    # What follows

    def _settle(self):
        """The state of each request after an answer, and who is asked next."""
        lines_in = defaultdict(list)
        requests_in = defaultdict(list)
        for request in own(self):
            lines = request.approver_ids.sorted(lambda a: (a.sequence, a.id))
            counted = lines.filtered(lambda a: not a.chosen) or lines
            still_open = lines.filtered(lambda a: a.state in OPEN)
            refused = lines.filtered(lambda a: a.state == "refused")
            approved = counted.filtered(lambda a: a.state == "approved")
            if (
                any(refused.mapped("required"))
                or len(counted - refused) < request.minimum
            ):
                state = "refused"
            elif len(approved) >= request.minimum and not any(
                line.required and line.state != "approved" for line in lines
            ):
                state = "approved"
            else:
                turn = still_open[:1] if request.in_order else still_open
                lines_in["pending"] += turn.ids
                lines_in["waiting"] += (still_open - turn).ids
                continue
            lines_in["not_needed"] += still_open.ids
            requests_in[state].append(request.id)

        approvers = own(self.env["pan.approval.approver"])
        for state, ids in lines_in.items():
            approvers.browse(ids).filtered(lambda a: a.state != state).state = state
        for state, ids in requests_in.items():
            decided = own(self.browse(ids))
            decided.write({"state": state, "decision_date": fields.Datetime.now()})
        self._sync_activities()
        names = dict(self._fields["state"]._description_selection(self.env))
        for state, ids in requests_in.items():
            self.browse(ids)._tell_requesters(names[state])

    def _sync_activities(self):
        """One reminder for everybody whose turn it is, and none for anybody else."""
        kind = self.env.ref("pan_approvals.mail_activity_type_approval")
        activities = own(self.env["mail.activity"])
        wanted = {
            (line.request_id.id, line.user_id.id)
            for line in own(self).approver_ids
            if line.state == "pending" and line.request_id.state == "submitted"
        }
        have = activities.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "in", self.ids),
                ("activity_type_id", "=", kind.id),
            ]
        )
        keep = have.filtered(lambda a: (a.res_id, a.user_id.id) in wanted)
        (have - keep).unlink()
        new = wanted - {(a.res_id, a.user_id.id) for a in keep}
        if not new:
            return
        model = self.env["ir.model"]._get_id(self._name)
        activities.with_context(mail_activity_quick_update=True).create(
            [
                {
                    "res_model_id": model,
                    "res_id": request_id,
                    "user_id": user_id,
                    "activity_type_id": kind.id,
                    "automated": True,
                }
                for request_id, user_id in sorted(new)
            ]
        )
        asked = defaultdict(list)
        for request_id, user_id in sorted(new):
            asked[user_id].append(request_id)
        for user_id, ids in asked.items():
            self.browse(ids)._tell(
                self.env["res.users"].browse(user_id), self.env._("To Approve")
            )

    def _tell_requesters(self, what):
        for user, requests in self.sudo().grouped("user_id").items():
            requests._tell(user, what)

    def _tell(self, user, what):
        """One message to one person, however many requests it is about."""
        user = user.sudo()
        if user == self.env.user or not user.active or not self:
            return
        requests = own(self)
        if len(requests) == 1:
            reasons = [
                Markup("<p>%s: %s</p>") % (line.user_id.name, line.reason)
                for line in requests.approver_ids
                if line.state == "refused"
            ]
            requests.message_notify(
                partner_ids=user.partner_id.ids,
                subject=f"{what}: {requests.display_name}",
                body=Markup("<p>%s: %s</p>") % (what, requests.display_name)
                + Markup().join(reasons),
            )
            return
        shown = Markup().join(
            Markup("<li><a href='%s'>%s</a></li>")
            % (f"/odoo/{self._name}/{request.id}", request.display_name)
            for request in requests[:20]
        )
        more = len(requests) - 20
        self.env["mail.thread"].sudo().message_notify(
            partner_ids=user.partner_id.ids,
            subject=f"{what}: {len(requests)}",
            body=Markup("<ul>%s</ul>") % shown
            + (self.env._("And %s more", more) if more > 0 else ""),
        )
