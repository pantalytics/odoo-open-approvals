# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def migrate(cr, version):
    """What is approved now was approved, also when it is cancelled later."""
    cr.execute(
        "UPDATE pan_approval_request SET was_approved = true WHERE state = 'approved'"
    )
