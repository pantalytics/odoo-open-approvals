# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Open Approvals",
    "summary": "Approval requests with approvers, a minimum number, an order, and a history nobody can change",
    "version": "19.0.1.2.0",
    "category": "Productivity",
    "author": "Pantalytics B.V.",
    "website": "https://github.com/pantalytics/odoo-open-approvals",
    "license": "LGPL-3",
    "depends": ["mail", "product"],
    "data": [
        "security/pan_approvals_security.xml",
        "security/ir.model.access.csv",
        "data/pan_approvals_data.xml",
        "views/pan_approval_answer_views.xml",
        "views/pan_approval_request_views.xml",
        "views/pan_approval_type_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": ["pan_approvals/static/src/**/*"],
    },
    "installable": True,
    "application": True,
    "uninstall_hook": "uninstall_hook",
}
