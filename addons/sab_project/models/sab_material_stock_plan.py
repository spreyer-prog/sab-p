"""Read-only, variant-specific SAB-P stock planning on the BOM form."""
from collections import defaultdict

from markupsafe import Markup
from odoo import api, fields, models, _

from .sab_bom_material_comparison import _table


class MaterialStockPlan(models.Model):
    _inherit = 'sab.project.bom'

    sab_material_stock_plan_html = fields.Html(
        string='Lagerdeckung', compute='_compute_sab_material_stock_plan', compute_sudo=False, sanitize=True)

    def _sab_material_stock_plan(self):
        """One free-stock budget per product and unit, never per allocation."""
        self.ensure_one()
        self.check_access('read')
        package = self.sab_handover_package_id if self.bom_scope == 'cabinet' else self
        released = package.purchase_release_state == 'released'
        requirements = package.purchase_requirement_ids if released else self.env['sab.purchase.requirement']
        by_line = {(r.bom_line_id.source_cabinet_line_id if package != self else r.bom_line_id).id: r
                   for r in requirements if r.state != 'cancel'}
        buckets = {}
        for line in self.line_ids:
            if line.optional or line.sab_material_removed or line.quantity <= 0:
                continue
            product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
            if not product:
                continue
            item = buckets.setdefault((product, line.unit), {
                'product': product, 'unit': line.unit, 'demand': 0.0, 'reserved': 0.0,
                'issued': 0.0, 'to_order': 0.0, 'released': released})
            item['demand'] += line.quantity
            requirement = by_line.get(line._origin.id)
            if requirement:
                for move in requirement.stock_movement_ids:
                    if move.movement_type in ('reserve', 'release'):
                        item['reserved'] += move.quantity if move.movement_type == 'reserve' else -move.quantity
                    elif move.movement_type == 'issue' and move.odoo_bridge_event != 'return_issue':
                        item['issued'] += move.quantity
                if (requirement.state == 'open'
                        and (not requirement.odoo_purchase_line_id or requirement.odoo_purchase_state == 'cancel')
                        and (not requirement.purchase_order_line_id or requirement.purchase_order_state == 'cancel')):
                    item['to_order'] += requirement.quantity_to_order

        balances = defaultdict(float)
        for model, relation in [('product.product', 'odoo_product_id'), ('sab.product', 'product_id')]:
            ids = {product.id for product, unit in buckets if product._name == model}
            if not ids:
                continue
            for product, unit, kind, qty in self.env['sab.stock.movement']._read_group(
                    [(relation, 'in', sorted(ids))], [relation, 'unit', 'movement_type'], ['quantity:sum']):
                balances[product, unit] += qty if kind in ('receipt', 'release') else -qty
        for key, item in buckets.items():
            free = max(0.0, balances[key])
            missing = max(0.0, item['demand'] - item['reserved'] - item['issued'])
            planned = 0.0 if released else min(free, missing)
            if not released:
                item['to_order'] = missing - planned
            item.update(free=free, planned=planned, free_after=free - planned, shortage=missing - planned)
        return list(buckets.values())

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('line_ids.quantity', 'line_ids.unit', 'line_ids.optional', 'line_ids.sab_material_removed',
                 'line_ids.odoo_product_id', 'line_ids.product_id', 'purchase_release_state',
                 'sab_handover_package_id.purchase_release_state', 'purchase_requirement_ids.stock_movement_ids',
                 'purchase_requirement_ids.quantity_to_order', 'purchase_requirement_ids.state',
                 'purchase_requirement_ids.odoo_purchase_state', 'purchase_requirement_ids.purchase_order_state')
    def _compute_sab_material_stock_plan(self):
        units = dict(self.env['sab.project.bom.line']._fields['unit']._description_selection(self.env))
        for bom in self:
            items = bom._sab_material_stock_plan()
            if not items:
                bom.sab_material_stock_plan_html = False
                continue
            released = items[0]['released']
            columns = [('demand', _('Bedarf')), ('free', _('Jetzt frei'))]
            if released:
                columns.extend([('reserved', _('Hier reserviert')), ('issued', _('Kommissioniert')),
                                ('shortage', _('Fehlmenge')), ('to_order', _('Zu bestellen'))])
                note = _('Reservierungen sind bereits vom freien Bestand abgezogen. Die Bestellmenge schließt aktive Bestellungen und Entwürfe aus.')
            else:
                columns.extend([('planned', _('Aus Lager')), ('free_after', _('Danach frei')),
                                ('to_order', _('Zu bestellen'))])
                note = _('Vorschau für diese Stückliste ohne optionale Positionen. Erst die Einkaufsfreigabe reserviert den dann verfügbaren Bestand.')
            rows = []
            for item in items:
                cells = [item['product'].display_name, units.get(item['unit'], item['unit'])]
                for name, label in columns:
                    value = item[name]
                    text = f'{value:.3f}'.rstrip('0').rstrip('.').replace('.', ',')
                    cells.append(Markup('<strong class="text-danger">%s</strong>') % text
                                 if name == 'to_order' and value > 0 else text)
                rows.append(cells)
            table = _table([_('Artikel'), _('Einheit'), *(label for name, label in columns)], rows)
            bom.sab_material_stock_plan_html = table + Markup('<small class="text-muted">%s</small>') % note
