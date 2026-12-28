# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Approvals: Purchase",
    "summary": "An approved request for products becomes a request for quotation",
    "version": "19.0.1.3.0",
    "category": "Productivity",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-approvals",
    "license": "LGPL-3",
    "depends": ["pan_approvals", "purchase"],
    "data": [
        "security/pan_approvals_purchase_security.xml",
        "security/ir.model.access.csv",
        "views/pan_approval_order_views.xml",
        "views/pan_approval_views.xml",
        "views/purchase_order_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "auto_install": True,
    "installable": True,
}
