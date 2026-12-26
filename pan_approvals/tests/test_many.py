# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from .common import ApprovalCase


class TestMany(ApprovalCase):
    def _approve(self, count):
        kind = self._type(self.bram)
        requests = (
            self.env["pan.approval.request"]
            .with_user(self.anna)
            .create([{"name": f"R{n}", "type_id": kind.id} for n in range(count)])
        )
        requests.action_submit()
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.cr.sql_log_count
        requests.with_user(self.bram).action_approve()
        self.env.flush_all()
        self.assertEqual(set(requests.mapped("state")), {"approved"})
        return self.cr.sql_log_count - before

    def test_queries_do_not_follow_the_number(self):
        self._approve(2)  # fills the caches
        few, many = self._approve(10), self._approve(110)
        self.assertLess(many - few, 50, f"{few} queries for 10, {many} for 110")

    def test_one_message_for_all_of_them(self):
        kind = self._type(self.bram)
        requests = self._request(kind) + self._request(kind) + self._request(kind)
        domain = [
            ("message_type", "=", "user_notification"),
            ("partner_ids", "in", self.anna.partner_id.ids),
        ]
        before = self.env["mail.message"].search_count(domain)
        requests.with_user(self.bram).action_approve()
        self.assertEqual(self.env["mail.message"].search_count(domain), before + 1)
