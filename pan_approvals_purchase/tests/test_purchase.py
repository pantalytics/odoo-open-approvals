# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_approvals.tests.common import ApprovalCase
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, tagged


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
        seller = {"partner_id": cls.vendor.id, "price": 900, "company_id": False}
        cls.laptop, cls.desk_of_vendor = products.create(
            [
                {"name": name, "seller_ids": [Command.create(seller)]}
                for name in ("Laptop", "Desk of Vendor")
            ]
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

    def test_line_that_is_left_out(self):
        """The others are ordered now, this one later, and nothing twice."""
        lines = [
            {"product_id": self.laptop.id, "quantity": 2},
            {"name": "Something green"},
        ]
        request = self._request(self.kind, line_ids=[Command.create(x) for x in lines])
        self._as(request, self.bram).action_approve()
        laptop, green = request.sudo().line_ids
        as_buyer = request.with_user(self.buyer)
        action = as_buyer.action_create_order()
        wizards = self.env["pan.approval.order"].with_user(self.buyer)
        with Form(wizards.with_context(**action["context"])) as form:
            with form.line_ids.edit(0) as shown:
                shown.leave_out = True
        wizard, old_tab = form.record, self._wizard(action)
        old_tab.line_ids.leave_out = True
        wizard.action_create_order()
        order = request._orders()
        self.assertEqual(order.order_line.product_id, self.laptop)
        self.assertFalse(green.purchase_line_ids)
        self.assertIn("Left out for now: Something green", self._history(request))
        # It stays under To Order, and the laptop is not ordered again.
        self.assertTrue(as_buyer.to_order)
        self.assertIn(request, as_buyer.search([("to_order", "=", True)]))
        with self.assertRaisesRegex(UserError, "nothing to order"):
            old_tab.action_create_order()
        rest = self._wizard(as_buyer.action_create_order())
        self.assertEqual(rest.line_ids.line_id, green)
        rest.line_ids.product_id = self.laptop
        rest.action_create_order()
        self.assertEqual(len(request._orders()), 2)
        self.assertEqual(len(laptop.purchase_line_ids), 1)
        self.assertEqual(len(green.purchase_line_ids), 1)
        self.assertFalse(as_buyer.to_order)
        with self.assertRaisesRegex(UserError, "was ordered"):
            request.action_draft()

    def test_actions_have_views(self):
        request = self._products(self.laptop, self.desk).with_user(self.buyer)
        self.assertEqual(request.action_create_order()["views"], [(False, "form")])
        views = request.action_view_orders()["views"]
        self.assertEqual(views, [(False, "list"), (False, "form")])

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

    def _alternative(self, order):
        """The same RFQ at another vendor, made with Odoo's own button."""
        if "purchase.requisition.create.alternative" not in self.env:
            self.skipTest("Purchase Agreements is not installed")
        wizards = self.env["purchase.requisition.create.alternative"]
        wizard = wizards.with_user(self.buyer).create(
            {
                "origin_po_id": order.id,
                "partner_ids": self.other_vendor.ids,
                "copy_products": True,
            }
        )
        wizard.action_create_alternative()
        return order.alternative_po_ids - order

    def test_alternative_is_ordered_instead(self):
        request = self._products(self.laptop)
        order = self._order(request)
        other = self._alternative(order)
        self.assertEqual(other.pan_approval_count, 1)
        order.button_cancel()
        other.button_confirm()
        self.assertEqual(other.state, "purchase")
        as_buyer = request.with_user(self.buyer)
        self.assertFalse(as_buyer.to_order)
        to_order = as_buyer.search([("to_order", "=", True)])
        self.assertNotIn(request, to_order)
        order.button_draft()
        with self.assertRaisesRegex(UserError, "ordered twice"):
            order.with_context(skip_alternative_check=True).button_confirm()

    def test_one_of_the_alternatives(self):
        """Both can wait next to each other; the second one is not ordered on top."""
        order = self._order(self._products(self.laptop, self.desk_of_vendor))
        other = self._alternative(order)
        sure = {"skip_alternative_check": True}  # Keep Alternatives
        order.with_context(**sure).button_confirm()
        with (
            self.assertRaisesRegex(UserError, "ordered twice"),
            self.cr.savepoint(),
        ):
            other.with_context(**sure).button_confirm()
        # A part here and a part there, as Compare Order Lines does it.
        order = self._order(self._products(self.laptop, self.desk_of_vendor))
        other = self._alternative(order)
        order.order_line[0].action_choose()
        other.order_line[1].action_choose()
        order.with_context(**sure).button_confirm()
        other.with_context(**sure).button_confirm()
        self.assertEqual((order + other).mapped("state"), ["purchase", "purchase"])
        order.order_line[0].product_qty = 2
        with self.assertRaisesRegex(UserError, "ordered twice"):
            order.order_line[1].product_qty = 1

    def test_vendor_that_was_approved(self):
        """The buyer cannot choose another vendor in the window: it would not be used."""
        line = {"name": "Oak desk", "vendor_id": self.vendor.id}
        request = self._request(self.kind, line_ids=[Command.create(line)])
        self._as(request, self.bram).action_approve()
        action = request.with_user(self.buyer).action_create_order()
        wizards = self.env["pan.approval.order"].with_user(self.buyer)
        with Form(wizards.with_context(**action["context"])) as form:
            with form.line_ids.edit(0) as shown:
                shown.product_id = self.desk
                self.assertEqual(shown.vendor_id, self.vendor)
                with self.assertRaisesRegex(AssertionError, "readonly"):
                    shown.vendor_id = self.other_vendor
        form.save().action_create_order()
        self.assertEqual(request._orders().partner_id, self.vendor)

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
