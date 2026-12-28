# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from odoo.exceptions import UserError

from .common import ApprovalCase

PIXEL = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJ"
    "RU5ErkJggg=="
)


class TestFiles(ApprovalCase):
    """The description and its files are what was approved, and stay it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kind = cls._type(cls.bram)

    def _draft(self, reason):
        return self._request(self.kind, submit=False, reason=reason)

    def test_what_can_change_later_is_refused(self):
        theirs = self._file("a.png", user=self.daan)
        mine = self._file("b.png")
        elsewhere = "https://example.com/a.png"
        for reason in (
            f'<p><img src="{elsewhere}"></p>',
            '<p><img src="//example.com/a.png"></p>',
            f'<p title="a>b"><img alt=">" src="{elsewhere}"></p>',
            f'<p style="background-image:url({elsewhere})">x</p>',
            f"<p style=\"background:url( '{elsewhere}' )\">x</p>",
            f'<p style="background:u\\72l({elsewhere})">x</p>',
            f"<p style=\"background:image-set('{elsewhere}' 1x)\">x</p>",
            '<video src="https://example.com/a.mp4"></video>',
            f'<video><source src="/web/content/{mine.id}/../../x"></video>',
            f'<p><img src="/web/image/{mine.id}/../../../x.png"></p>',
            f'<p><img src="/web/image/{mine.id}/%2e%2e/x.png"></p>',
            f'<p><img src="/web/image/{mine.id}?model=res.users&amp;id=2"></p>',
            f'<p><img src="/web/image/{mine.id}?xmlid=base.logo"></p>',
            f'<p><img src="https://example.com/web/image/{mine.id}"></p>',
            '<p><img src="/web/image/res.users/2/image_1920"></p>',
            '<p><img src="/web/image/999999999"></p>',
            f'<p><img src="/web/image/{theirs.id}"></p>',
            f'<p><a href="/web/content/{theirs.id}?download=true">a</a></p>',
        ):
            with self.subTest(reason):
                draft = self._draft(reason)
                with self.assertRaisesRegex(UserError, "can change later"):
                    draft.action_submit()

    def test_what_stays_is_fine(self):
        for reason in (
            '<p>See <a href="https://example.com">the shop</a></p>',
            '<p><img src="data:image/png;base64,iVBORw0KGgo="></p>',
            '<p style="color:red">x</p><table><tr><td>1</td></tr></table>',
        ):
            draft = self._draft(reason)
            draft.action_submit()
            self.assertEqual(draft.state, "submitted")

    def test_file_in_the_description(self):
        """Uploaded before the first save, in each way the editor writes it."""
        for reason in (
            '<p><img src="/web/image/%s-abc/a.png?access_token=x&amp;width=9"></p>',
            '<p><a class="o_file_box" href="/web/content/%s?download=true">a</a></p>',
            '<p style="background-image:url(/web/image/%s)">x</p>',
        ):
            with self.subTest(reason):
                file = self._file("a.txt")
                draft = self._draft(reason % file.id)
                draft.action_submit()
                self.assertEqual(draft.file_ids, file)
                self.assertEqual(file.res_id, draft.id)
                self.assertTrue(file.with_user(self.bram).has_access("read"))
                with self.assertRaises(UserError):
                    file.write({"raw": b"second"})

    def test_duplicate_has_its_own_pictures(self):
        picture = self._file("b.png")
        reason = f'<p><img src="/web/image/{picture.id}-abc/b.png?access_token=x"></p>'
        request = self._draft(reason)
        request.action_submit()
        copy = request.copy()
        copy.action_submit()
        self.assertEqual(request.file_ids, picture)
        self.assertEqual(copy.file_ids.raw, picture.raw)
        self.assertNotEqual(copy.file_ids, picture)
        found = re.search(r"/web/image/(\d+)", str(copy.reason))
        self.assertEqual(int(found[1]), copy.file_ids.id)

    def test_what_odoo_writes_by_itself(self):
        """The preview of a PDF, and the same content when the storage moves."""
        request = self._request(self.kind, file_ids=self._file().ids)
        file = request.file_ids
        file.write({"thumbnail": PIXEL})
        file.sudo().write({"raw": file.raw, "mimetype": file.mimetype})
        self.env["ir.config_parameter"].set_param("ir_attachment.location", "db")
        file.sudo()._migrate()
        self.assertTrue(file.sudo().db_datas)
        # bin_size reads a size instead of the content: that is not the same.
        size = file.with_context(bin_size=True).datas
        for vals in ({"raw": b"second"}, {"datas": size}, {"mimetype": "text/html"}):
            with self.assertRaises(UserError):
                file.with_context(bin_size=True).write(vals)
        self.assertEqual(file.raw, b"first")

    def test_history_says_what_was_asked(self):
        kind = self._type(self.bram, use_amount="required")
        request = self._request(
            kind, amount=100, reference="Q-1", reason="<p>Because it broke</p>"
        )
        request.action_draft()
        request.with_context(tracking_disable=True, mail_notrack=True).write(
            {"amount": 5000, "reason": "<p>For the trip</p>"}
        )
        request.with_context(tracking_disable=True).action_submit()
        history = self._history(request)
        for text in ("Because it broke", "For the trip", "Q-1", "A laptop"):
            self.assertIn(text, history)
        self.assertRegex(history, r"Amount: \D*100.00")
        self.assertRegex(history, r"Amount: \D*5,000.00")

    def test_history_is_short(self):
        """What was filled in, who is asked, and the description only when it changed."""
        kind = self._type(self.bram, use_amount="required")
        request = self._request(kind, amount=100, reason="<p>Because it broke</p>")

        def last():
            return self._history(request).split("Submitted")[1]

        found = re.findall(r"<li>([^:<]+)", last())
        self.assertEqual(
            found, ["Subject", "Approval Type", "Requested By", "Amount", "Approvers"]
        )
        self.assertIn("Because it broke", last())
        request.action_draft()
        request.amount = 200
        request.action_submit()
        self.assertIn("Description: not changed", last())
        self.assertNotIn("Because it broke", last())
        request.action_draft()
        request.reason = "<p>For the trip</p>"
        request.action_submit()
        self.assertIn("For the trip", last())
