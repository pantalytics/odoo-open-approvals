# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_approvals.tests.common import ApprovalCase
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestPurchase(ApprovalCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = cls._user("buyer", "purchase.group_purchase_user")
        partners = cls.env["res.partner"]
        cls.vendor = partners.create({"name": "Vendor"})
        cls.other_vendor = partners.create({"name": "Other vendor"})
        products = cls.env["product.product"]
        cls.laptop = products.create(
            {
                "name": "Laptop",
                "seller_ids": [
                    Command.create({"partner_id": cls.vendor.id, "price": 900})
                ],
            }
        )
        cls.desk = products.create({"name": "Desk"})
        cls.kind = cls._type(
            cls.bram, creates_order=True, use_products="required", number_prefix="REQ"
        )

    def _products(self, *products, approve=True, **vals):
        request = self._request(
            self.kind,
            line_ids=[
                Command.create({"product_id": product.id, "quantity": 2})
                for product in products
            ],
            **vals,
        )
        if approve:
            request.with_user(self.bram).action_approve()
        return request

    def test_starter_type(self):
        self.assertTrue(self.env.ref("pan_approvals.type_purchase").creates_order)

    def test_order(self):
        request = self._products(self.laptop)
        self.assertEqual(request.line_ids.vendor_id, self.vendor)
        as_buyer = request.with_user(self.buyer)
        self.assertTrue(as_buyer.to_order)
        action = as_buyer.action_create_order()
        order = self.env["purchase.order"].browse(action["res_id"])
        line = order.order_line
        self.assertEqual((order.partner_id, order.state), (self.vendor, "draft"))
        self.assertEqual((order.origin, order.user_id), (request.number, self.buyer))
        self.assertEqual(
            (line.product_id, line.product_qty, line.price_unit), (self.laptop, 2, 900)
        )
        self.assertEqual(request.order_count, 1)
        self.assertEqual(order.with_user(self.buyer).pan_approval_count, 1)
        self.assertEqual(
            order.with_user(self.buyer).action_pan_view_approvals()["res_id"],
            request.id,
        )
        self.assertIn(order.name, self._history(request))
        # A second click, or a second tab.
        self.assertFalse(as_buyer.to_order)
        self.assertEqual(as_buyer.action_create_order()["res_id"], order.id)
        self.assertEqual(request.order_count, 1)

    def test_vendor_is_asked_for(self):
        request = self._products(self.laptop, self.desk).with_user(self.buyer)
        action = request.action_create_order()
        self.assertEqual(action["res_model"], "pan.approval.order")
        with self.assertRaisesRegex(UserError, "Choose a vendor"):
            request._create_orders()
        wizard = (
            self.env["pan.approval.order"]
            .with_user(self.buyer)
            .with_context(**action["context"])
            .create({"vendor_id": self.other_vendor.id})
        )
        wizard.action_create_order()
        self.assertEqual(request._orders().partner_id, self.vendor + self.other_vendor)

    def test_not_approved(self):
        request = self._products(self.laptop, approve=False)
        self.assertFalse(request.with_user(self.buyer).has_access("read"))
        with self.assertRaises(AccessError):
            request.with_user(self.buyer).action_create_order()
        request.message_subscribe(self.buyer.partner_id.ids)
        with self.assertRaisesRegex(UserError, "is Submitted"):
            request.with_user(self.buyer).action_create_order()
        wizard = (
            self.env["pan.approval.order"]
            .with_user(self.buyer)
            .create({"request_id": request.id, "vendor_id": self.vendor.id})
        )
        with self.assertRaisesRegex(UserError, "is Submitted"):
            wizard.action_create_order()

    def test_type_that_creates_no_orders(self):
        request = self._products(self.laptop)
        self.kind.creates_order = False
        with self.assertRaises(UserError):
            request.with_user(self.env.ref("base.user_admin")).action_create_order()

    def test_without_purchase_rights(self):
        request = self._products(self.laptop)
        for user in (self.anna, self.bram, self.manager):
            with self.assertRaises(AccessError):
                request.with_user(user).action_create_order()

    def test_ordered_is_not_taken_back(self):
        request = self._products(self.laptop)
        request.with_user(self.buyer).action_create_order()
        for attempt in (
            request.action_draft,
            request.action_cancel,
            request.with_user(self.bram).action_withdraw,
        ):
            with self.assertRaisesRegex(UserError, "was ordered"):
                attempt()
        order = request._orders()
        order.button_cancel()
        self.assertTrue(request.with_user(self.buyer).to_order)
        request.with_user(self.bram).action_withdraw()
        self.assertEqual(request.state, "submitted")

    def test_order_line_is_ours(self):
        request = self._products(self.laptop)
        request.with_user(self.buyer).action_create_order()
        order_line = request.sudo().line_ids.purchase_line_id
        draft = self._products(self.desk, approve=False)
        draft.action_draft()
        with self.assertRaises(UserError):
            draft.line_ids.write({"purchase_line_id": order_line.id})
        with self.assertRaises(UserError):
            self.env["pan.approval.line"].with_user(self.anna).create(
                {
                    "request_id": draft.id,
                    "product_id": self.desk.id,
                    "purchase_line_id": order_line.id,
                }
            )

    def test_text_line_cannot_be_ordered(self):
        with self.assertRaisesRegex(UserError, "Choose a product"):
            self._request(self.kind, line_ids=[Command.create({"name": "Something"})])

    def test_purchase_order_in_general(self):
        """An order that has nothing to do with approvals works as before."""
        order = (
            self.env["purchase.order"]
            .with_user(self.buyer)
            .create(
                {
                    "partner_id": self.vendor.id,
                    "order_line": [Command.create({"product_id": self.desk.id})],
                }
            )
        )
        order.button_confirm()
        self.assertEqual(order.pan_approval_count, 0)
