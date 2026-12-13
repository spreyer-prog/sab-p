"""Refresh only derived project totals affected by internal purchasing NTG drafts."""
from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    projects = env['sale.order'].with_context(active_test=False).search([
        ('sab_purchase_ntg_review', '=', True), ('sab_project_id', '!=', False),
    ]).mapped('sab_project_id')
    if projects:
        projects._compute_sab_offer_totals()
        projects.flush_recordset(['sab_offer_amount', 'sab_calculated_hours'])
