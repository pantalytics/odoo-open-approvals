# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class PanApprovalRequest(models.Model):
    """Who has to answer a request, from its type."""

    _inherit = "pan.approval.request"

    def _makers(self):
        """The people whose own request this is, also when somebody made it for them."""
        self.ensure_one()
        return self.user_id | self.create_uid | self.submitted_by_id

    def _why_not_ask(self, user):
        """Why this user cannot answer, as a list of at most one reason."""
        self.ensure_one()
        user = user.sudo()
        if not user.active:
            return [self.env._("%s is no longer a user and cannot approve.", user.name)]
        if user.share or self.company_id not in user.company_ids:
            return [
                self.env._(
                    "%(user)s has no access to %(company)s and cannot approve.",
                    user=user.name,
                    company=self.company_id.name,
                )
            ]
        return []

    def _manager(self):
        """The requester's manager in Employees, when that app is installed."""
        self.ensure_one()
        if "hr.employee" not in self.env:
            return self.env["res.users"]
        employee = self.env["hr.employee"].sudo()
        return employee.search(
            [
                ("user_id", "=", self.user_id.id),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        ).parent_id.user_id

    def _approvers_to_ask(self):
        """The approver lines this request gets when it is submitted now, and what is wrong
        with them. In this order: who the requester chose, the manager, the type's own."""
        self.ensure_one()
        kind = self.type_id.sudo()
        problems = []
        asked = {}
        manager = self.env["res.users"]

        def ask(user, required, counts=True):
            line = asked.setdefault(
                user, {"user_id": user.id, "required": False, "counts": False}
            )
            line["required"] |= required
            line["counts"] |= counts

        chosen = self.sudo().chosen_user_ids._origin
        optional = self.sudo().optional_user_ids._origin
        if kind.choose_approvers != "no":
            for user in chosen | optional:
                # Next to approvers of the type a friend does not count for its minimum.
                ask(user, user in chosen, counts=not kind.names_approvers)
        elif chosen or optional:
            problems.append(self.env._("This approval type has its own approvers."))
        if kind.use_manager != "no":
            manager = self._manager()
            if manager:
                ask(manager, kind.use_manager == "required")
            else:
                problems.append(
                    self.env._(
                        "%s has no manager in Employees.", self.user_id.sudo().name
                    )
                )
        for line in kind.approver_ids:
            ask(line.user_id, line.required)
        # Who the type names keeps the place it has there: the requester does not move them.
        named = manager | kind._approver_order()
        first = [user for user in asked if user not in named]
        asked = {user: asked[user] for user in [*first, *named]}

        makers = self._makers() if self.id else self._makers() | self.env.user
        for user in list(asked):
            problems += self._why_not_ask(user)
            if user in makers and not kind.allow_own:
                if asked[user]["required"]:
                    problems.append(
                        self.env._(
                            "%s cannot approve their own request.", user.sudo().name
                        )
                    )
                else:
                    del asked[user]
        if kind.choose_approvers == "required":
            # Next to approvers of the type an optional one decides nothing.
            wanted = chosen if kind.names_approvers else chosen | optional
            if not any(user in asked for user in wanted):
                problems.append(self.env._("Choose who has to approve."))
        lines = [{**vals, "sequence": n} for n, vals in enumerate(asked.values(), 1)]
        counted = [vals for vals in lines if vals["counts"]]
        if len(counted) < kind.minimum and not problems:
            problems.append(
                self.env._(
                    "Approvals needed: %(minimum)s. People who can give one: %(count)s.",
                    minimum=kind.minimum,
                    count=len(counted),
                )
            )
        return lines, problems

    @api.model
    def _count_needed(self, lines, minimum):
        """How many have to say yes: everybody who is required, and who else the minimum asks."""
        required = [line for line in lines if line["required"]]
        counted = [line for line in required if line["counts"]]
        return len(required) + max(0, minimum - len(counted))
