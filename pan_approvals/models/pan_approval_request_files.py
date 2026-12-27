# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
import re

from lxml import etree, html
from markupsafe import Markup

from odoo import models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.orm.models import LOG_ACCESS_COLUMNS
from odoo.tools import format_amount, format_date, format_datetime, is_html_empty

from .guard import own
from .pan_approval_request import OURS

# The whole address of a file on this server. Not what a browser reads as another one: a path
# that goes up again, or another record in the query.
_QUERY = r"(?:access_token|download|unique|height|width|crop|quality)=[\w.~%-]*"
FILE = re.compile(
    r"/web/(?:image|content)/(\d+)(?:-\w+)?"
    r"(?:/(?!(?:\.|%2e){1,2}(?:[/?]|$))[^/?#\\\s]*)*"
    rf"(?:\?{_QUERY}(?:&{_QUERY})*)?",
    re.IGNORECASE,
)
CSS_ESCAPE = re.compile(r"\\(?:([0-9a-f]{1,6})\s?|(.))", re.IGNORECASE)
CSS_URL = re.compile(r"""url\(\s*(["']?)(.*?)\1\s*\)""", re.IGNORECASE)
CSS_LOADS = re.compile(r"(?:url|src|image|image-set)\s*\(", re.IGNORECASE)


def _css_urls(style):
    """What a style loads. Something that loads in a way we do not read counts as a url too."""
    style = CSS_ESCAPE.sub(
        lambda m: chr(min(int(m[1], 16), 0x10FFFF)) if m[1] else m[2], style
    )
    rest = CSS_URL.sub("", style)
    return [m[2] for m in CSS_URL.finditer(style)] + CSS_LOADS.findall(rest)


class PanApprovalRequest(models.Model):
    """The files of a request, the pictures in its description, and what its history keeps."""

    _inherit = "pan.approval.request"

    def _adopt_files(self):
        """A file that was uploaded before the first save has no record yet. Only the user's
        own: anything else would open a file they cannot read."""
        for request in self:
            for file in request.sudo().file_ids:
                if not request._adopt_file(file):
                    raise AccessError(
                        self.env._("You can only add files that you upload here.")
                    )

    def _adopt_file(self, file):
        """Whether this file is on the request, now or already."""
        self.ensure_one()
        here = {"res_model": self._name, "res_id": self.id}
        if (file.res_model, file.res_id) == (self._name, self.id):
            return True
        if (
            not file
            or file.res_id
            or file.res_field
            or file.create_uid != self.env.user
        ):
            return False
        file.write(here)
        return True

    def _gather_files(self):
        """Every file on the request counts, also one from the chatter or the description."""
        for request in self:
            for url in request._description_urls():
                found = FILE.fullmatch(url)
                file = self.env["ir.attachment"].sudo().browse(found and int(found[1]))
                if not request._adopt_file(file.exists()):
                    raise UserError(
                        self.env._(
                            "The description shows something that can change later: %s. "
                            "Paste the picture, or add it to Files.",
                            url[:80],
                        )
                    )
        files = (
            self.env["ir.attachment"]
            .sudo()
            .search([("res_model", "=", self._name), ("res_id", "in", self.ids)])
            .grouped("res_id")
        )
        for request in self:
            new = files.get(request.id, self.env["ir.attachment"]) - request.file_ids
            if new:
                own(request).file_ids = [Command.link(file.id) for file in new]

    def _description_urls(self):
        """What the description shows, and the files of this server it links to. A link to a
        page is only a link. The other ways to load something do not get past the field."""
        self.ensure_one()
        if not self.reason:
            return []
        urls = []
        root = html.fragment_fromstring(str(self.reason), create_parent="div")
        for element in root.iter(etree.Element):
            shown = _css_urls(element.get("style", ""))
            if element.get("src") is not None:
                shown.append(element.get("src"))
            urls += [u for u in shown if not u.strip().lower().startswith("data:")]
            if FILE.fullmatch(element.get("href", "").strip()):
                urls.append(element.get("href"))
        return [url.strip() for url in urls]

    def _copy_description_files(self, copy):
        """The pictures in the description of a duplicate are its own."""
        self.ensure_one()
        if not copy.reason:
            return

        def replace(match):
            file = self.env["ir.attachment"].sudo().browse(int(match[2])).exists()
            if (file.res_model, file.res_id) != (self._name, self.id):
                return match[0]
            return f"{match[1]}{file.copy({'res_id': copy.id}).id}"

        reason = re.sub(r"(/web/(?:image|content)/)(\d+)", replace, str(copy.reason))
        if reason != str(copy.reason):
            copy.reason = Markup(reason)

    # History

    def _log(self, bodies):
        """One line in the chatter of each request, in one insert. bodies: {id: text}"""
        if self:
            own(self)._message_log_batch(bodies)

    def _content_text(self):
        """What was filled in and who is asked, so that the history says it whatever changes
        later. The description again only when it is not the one of the Submit before."""
        self.ensure_one()
        skip = OURS.keys() | {
            "chosen_user_ids",  # they are approvers
            "optional_user_ids",
            "company_id",
            "currency_id",
            "line_ids",
            "reason",
            *LOG_ACCESS_COLUMNS,
        }
        content = self._content_fields() - skip
        items = [
            f"{field._description_string(self.env)}: {self._shown(field)}"
            for name, field in self._fields.items()
            if name in content and field.store and self[name]
        ]
        approvers = ", ".join(
            self.env._("%s (required)", line.user_id.name)
            if line.required
            else line.user_id.name
            for line in self.approver_ids
        )
        items.append(
            f"{self._fields['approver_ids']._description_string(self.env)}: {approvers}"
        )
        if self.needed < len(self.approver_ids):
            label = self._fields["needed"]._description_string(self.env)
            items.append(f"{label}: {self.needed}")
        items += [
            f"{line.quantity:g} {line.uom_id.name or ''} {line.name or ''}"
            for line in self.line_ids
        ]
        reason = Markup() if is_html_empty(self.reason) else self.reason
        reason_hash = hashlib.sha256(reason.encode()).hexdigest()
        if reason and reason_hash == self.submitted_reason:
            items.append(self.env._("Description: not changed"))
            reason = Markup()
        own(self).submitted_reason = reason_hash
        return (
            Markup("<ul>%s</ul>")
            % Markup().join(Markup("<li>%s</li>") % item for item in items)
            + reason
        )

    def _shown(self, field):
        value = self[field.name]
        if field.relational:
            return ", ".join(value.mapped("display_name"))
        if field.type == "monetary":
            return format_amount(self.env, value, self[field.get_currency_field(self)])
        if field.type == "datetime":
            return format_datetime(self.env, value)
        if field.type == "date":
            return format_date(self.env, value)
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value)
        return f"{value:g}" if field.type == "float" else value
