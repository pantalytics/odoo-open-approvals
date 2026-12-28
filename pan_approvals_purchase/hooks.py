# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """The starter type for purchases, when it is still there."""
    kind = env.ref("pan_approvals.type_purchase", raise_if_not_found=False)
    if kind and kind.use_products == "required":
        kind.creates_order = True
