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
                    Command.create(
                        {"partner_id": cls.vendor.id, "price": 900, "company_id": False}
                    )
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
            self._as(request, self.bram).action_approve()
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
        with self.assertRaisesRegex(
            UserError, "Choose a product and a vendor for Desk"
        ):
            request._create_orders()
        wizard = self._wizard(action)
        self.assertEqual(wizard.line_ids.product_id, self.desk)
        # Nobody orders something else than what was approved.
        wizard.line_ids.product_id = self.laptop
        wizard.line_ids.vendor_id = self.other_vendor
        wizard.action_create_order()
        ordered = request._orders().order_line.product_id
        self.assertEqual(ordered, self.laptop + self.desk)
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
            .create({"request_id": request.id})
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
        order_line = request.sudo().line_ids.purchase_line_ids
        draft = self._products(self.desk, approve=False)
        draft.action_draft()
        with self.assertRaises(UserError):
            draft.line_ids.write({"purchase_line_ids": order_line.ids})
        with self.assertRaises(UserError):
            self.env["pan.approval.line"].with_user(self.anna).create(
                {
                    "request_id": draft.id,
                    "product_id": self.desk.id,
                    "purchase_line_ids": order_line.ids,
                }
            )

        # The same from the side of the order.
        link = {"pan_approval_line_ids": draft.line_ids.ids}
        with self.assertRaises(AccessError):
            order_line.with_user(self.buyer).write(link)
        with self.assertRaises(AccessError):
            order_line.order_id.with_user(self.buyer).order_line = [
                Command.create({"product_id": self.desk.id, **link})
            ]

    def _wizard(self, action):
        wizards = self.env["pan.approval.order"].with_user(self.buyer)
        return wizards.with_context(**action["context"]).create({})

    def _order(self, request):
        request.with_user(self.buyer).action_create_order()
        return request._orders().with_user(self.buyer)

    def test_line_that_is_only_described(self):
        """The buyer chooses the product; what was asked for stays on the order."""
        request = self._request(
            self.kind,
            line_ids=[Command.create({"name": "Standing desk, oak", "quantity": 3})],
        )
        self._as(request, self.bram).action_approve()
        as_buyer = request.with_user(self.buyer)
        self.assertTrue(as_buyer.to_order)
        action = as_buyer.action_create_order()
        self.assertEqual(action["res_model"], "pan.approval.order")
        wizard = self._wizard(action)
        self.assertFalse(wizard.line_ids.product_id)
        with self.assertRaisesRegex(UserError, "Choose a product and a vendor"):
            wizard.action_create_order()
        wizard.line_ids.product_id = self.laptop
        self.assertEqual(wizard.line_ids.vendor_id, self.vendor)
        wizard.action_create_order()
        line = request._orders().order_line
        self.assertEqual((line.product_id, line.product_qty), (self.laptop, 3))
        self.assertEqual(line.name, "Standing desk, oak")
        self.assertFalse(as_buyer.to_order)
        self.assertIn("Standing desk, oak: Laptop", self._history(request))

    def test_merged_orders(self):
        """Odoo puts two RFQs into one, and cancels the other: nothing is ordered twice."""
        requests = [
            self._products(self.laptop),
            self._products(self.laptop),
            self._products(self.laptop, self.laptop),
        ]
        orders = self.env["purchase.order"].with_user(self.buyer)
        for request in requests:
            orders |= self._order(request)
        orders.action_merge()
        kept = orders.filtered(lambda o: o.state != "cancel")
        self.assertEqual(len(kept), 1)
        self.assertEqual(sum(kept.order_line.mapped("product_qty")), 8)
        for request in requests:
            self.assertFalse(request.with_user(self.buyer).to_order)
            self.assertEqual(self._order(request), kept)
        kept.button_confirm()
        self.assertEqual(kept.state, "purchase")
        # The one that was cancelled has the same request behind it.
        with self.assertRaisesRegex(UserError, "ordered twice"):
            (orders - kept)[:1].button_draft()

    def test_merged_order_with_the_same_product_twice(self):
        """The order that stays has two lines that Odoo adds up before it merges."""
        first = self._order(self._products(self.laptop, self.laptop))
        request = first.sudo().order_line.pan_approval_line_ids.request_id
        second = self._order(self._products(self.laptop))
        (first + second).action_merge()
        self.assertFalse(request.with_user(self.buyer).to_order)
        self.assertEqual(sum(first.order_line.mapped("product_qty")), 6)

    def test_cancelled_order_comes_back(self):
        request = self._products(self.laptop)
        old = self._order(request)
        old.button_cancel()
        new = self._order(request)
        self.assertNotEqual(old, new)
        for attempt in (old.button_draft, lambda: old.write({"state": "purchase"})):
            with (
                self.assertRaisesRegex(UserError, "ordered twice"),
                self.cr.savepoint(),
            ):
                attempt()
        new.button_cancel()
        old.button_draft()
        old.button_confirm()
        self.assertEqual(old.state, "purchase")

    def test_order_of_a_request_that_is_not_approved_any_more(self):
        for change in ("draft", "refused"):
            with self.subTest(change):
                request = self._products(self.laptop)
                order = self._order(request)
                order.button_cancel()
                if change == "draft":
                    request.action_draft()
                else:
                    request.with_user(self.bram).action_withdraw()
                    self._as(request, self.bram).action_refuse("No")
                with (
                    self.assertRaisesRegex(UserError, "not approved any more"),
                    self.cr.savepoint(),
                ):
                    order.button_draft()
                self.assertEqual(order.state, "cancel")

    def test_order_belongs_to_the_company_of_the_request(self):
        yen = self.env.ref("base.JPY")
        yen.active = True
        other = self.env["res.company"].create({"name": "Other", "currency_id": yen.id})
        self.buyer.company_ids += other
        for user in (self.anna, self.bram):
            user.company_ids += other
        self.env = self.env(
            context={
                **self.env.context,
                "allowed_company_ids": [self.env.company.id, other.id],
            }
        )
        request = self._request(
            self.kind,
            company_id=other.id,
            line_ids=[Command.create({"product_id": self.laptop.id})],
        )
        self._as(request, self.bram).action_approve()
        order = self._order(request)
        self.assertEqual((order.company_id, order.currency_id), (other, yen))

    def test_two_buyers_wait_for_each_other(self):
        request = self._products(self.laptop)
        taken = []
        Request = self.env.registry["pan.approval.request"]
        lock = Request._lock_rows
        self.patch(
            Request, "_lock_rows", lambda r: (taken.append(r.ids), lock(r)) and None
        )
        self._order(request)
        self.assertIn(request.ids, taken)
        taken.clear()
        order = request._orders()
        order.button_confirm()
        self.assertIn(request.ids, taken)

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
