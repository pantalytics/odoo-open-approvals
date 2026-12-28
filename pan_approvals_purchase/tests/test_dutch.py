# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_approvals.tests import test_dutch
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestDutchPurchase(test_dutch.TestDutch):
    allow_inherited_tests_method = True  # Odoo leaves them out otherwise
    module = "pan_approvals_purchase"
