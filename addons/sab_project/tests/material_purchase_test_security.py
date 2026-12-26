"""Test-only record restrictions; never installed as SAB-P security data."""
from odoo.exceptions import AccessError


def restrict_sales_access(case, user, order):
    """Deny this test purchaser access to sales records, even with stock ACLs."""
    for model_xmlid in ('sale.model_sale_order', 'sale.model_sale_order_line'):
        case.env['ir.rule'].create({
            'name': 'SAB-P test: restricted purchaser sales access',
            'model_id': case.env.ref(model_xmlid).id,
            'domain_force': f"[('id', '=', 0)] if user.id == {user.id} else []",
            'perm_read': True,
            'perm_write': True,
            'perm_create': True,
            'perm_unlink': True,
        })
    for record in (order, order.order_line[:1]):
        case.assertTrue(record)
        for operation in ('read', 'write'):
            with case.assertRaises(AccessError):
                record.with_user(user).check_access(operation)
