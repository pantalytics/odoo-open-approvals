# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json

from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHttp(HttpCase):
    """The same doors as the browser: upload, delete a file, call a method."""

    def setUp(self):
        super().setUp()
        self.anna = new_test_user(self.env, "pan_anna")
        self.bram = new_test_user(self.env, "pan_bram")
        self.kind = self.env["pan.approval.type"].create(
            {"name": "Test", "approver_ids": [(0, 0, {"user_id": self.bram.id})]}
        )

    def _call(self, path, **params):
        response = self.url_open(
            path,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
            headers={"Content-Type": "application/json"},
        )
        return response.json()

    def _method(self, method, *args, model="pan.approval.request", **kwargs):
        return self._call(
            f"/web/dataset/call_kw/{model}/{method}",
            model=model,
            method=method,
            args=args,
            kwargs=kwargs,
        )

    def test_files_and_methods(self):
        self.authenticate("pan_anna", "pan_anna")
        vals = {"name": "A laptop", "type_id": self.kind.id}
        request_id = self._method("create", [vals])["result"][0]
        request = self.env["pan.approval.request"].browse(request_id)
        file = self.env["ir.attachment"].create(
            {
                "name": "a.txt",
                "raw": b"a",
                "res_model": request._name,
                "res_id": request_id,
            }
        )
        self._method("action_submit", [request_id])
        self.assertEqual(request.file_ids, file)

        self._call("/mail/attachment/delete", attachment_id=file.id)
        self.assertTrue(file.exists())
        own = {"context": {"pan_approvals_own": True}}
        for method, args in (
            ("write", ([request_id], {"state": "approved"})),
            ("_settle", ([request_id],)),
            ("_answer", ([request_id], "approved")),
            ("action_approve", ([request_id],)),
        ):
            self.assertIn("error", self._method(method, *args, **own))
        self.env.invalidate_all()
        self.assertEqual(request.state, "submitted")

        self.authenticate("pan_bram", "pan_bram")
        seen = {"context": {"pan_submit_rounds": [[request_id, request.submit_round]]}}
        self._method("action_approve", [request_id], **seen)
        self.env.invalidate_all()
        self.assertEqual(request.state, "approved")
