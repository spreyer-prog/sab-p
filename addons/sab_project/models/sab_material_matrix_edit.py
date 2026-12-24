"""Direct matrix navigation to existing audited technical and purchasing edits."""
import math
from decimal import Decimal
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.fields import Command
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_control import _engineer, _purchaser, _window
from .sab_bom_material_technical_audit import _technical_edit
from .sab_material_logic import material_key, totals
from .sab_material_matrix_costs import render_cabinet_costs
from .sab_material_matrix_article_costs import render_article_cabinet_costs
from .sab_sale_order_bom_navigation import _project_matrix_members


def _matrix_selection_cost(rows, operation, price, new_quantity=0.0):
    """Preview only the explicitly selected allocations, never the whole project."""
    result = dict(quantity=0.0, before=0.0, after=0.0, delta=0.0,
                  before_known=False, after_known=False, delta_known=False, optional=False)
    if not rows:
        return result
    result['quantity'] = float(sum((Decimal(str(row['quantity'])) for row in rows), Decimal(0)))
    result['optional'] = all(row.get('optional') for row in rows)
    if all(math.isfinite(row['unit_purchase_price']) and row['unit_purchase_price'] > 0 for row in rows):
        value = totals(rows)
        result['before'] = value['optional' if result['optional'] else 'normal']
        result['before_known'] = True
    if operation == 'remove':
        result['after_known'] = True
    elif operation == 'replace' and math.isfinite(price) and price > 0:
        value = totals([{**row, 'unit_purchase_price': price} for row in rows])
        result['after'] = value['optional' if result['optional'] else 'normal']
        result['after_known'] = True
    elif (operation == 'quantity' and math.isfinite(new_quantity) and new_quantity > 0
          and result['before_known']):
        value = totals([{**row, 'quantity': new_quantity} for row in rows])
        result['after'] = value['optional' if result['optional'] else 'normal']
        result['after_known'] = True
    if result['before_known'] and result['after_known']:
        result['delta'] = float(Decimal(str(result['after'])) - Decimal(str(result['before'])))
        result['delta_known'] = True
    return result


def _matrix_selection_cabinet_preview(rows, operation, price, new_quantity):
    """Keep distinct cabinets distinct, even if their display names coincide."""
    groups = {}
    for row in rows:
        groups.setdefault(row['cabinet_id'], []).append(row)
    result = []
    for cabinet_id, selected in groups.items():
        value = _matrix_selection_cost(selected, operation, price, new_quantity)
        result.append((cabinet_id, selected[0].get('cabinet') or str(cabinet_id), value))
    return result


def _matrix_project_change_rows(rows, snapshot, operation, quantity, price, product_id=False, product_label=None):
    """Project only the saved allocation identities, including repeated articles in one UV."""
    selected = {row['id']: row for row in snapshot}
    if not selected or len(selected) != len(snapshot) or operation not in ('quantity', 'replace', 'remove'):
        raise ValueError('Keine eindeutige Materialauswahl. Bitte Matrix neu laden.')
    if operation == 'quantity' and (not math.isfinite(quantity) or quantity <= 0):
        raise ValueError('Bitte eine positive Menge je Zuordnung eingeben.')
    if operation == 'replace' and (not product_id or not math.isfinite(price) or price <= 0):
        raise ValueError('Bitte einen Ersatzartikel und einen positiven Netto-EK eintragen.')
    projected, seen = [], set()
    for row in rows:
        line_id = row['id']
        if line_id not in selected:
            projected.append(row)
            continue
        if line_id in seen or row != selected[line_id] or row.get('removed'):
            raise ValueError('Die Materialauswahl wurde zwischenzeitlich geändert. Bitte Matrix neu laden.')
        seen.add(line_id)
        if operation == 'quantity':
            projected.append(dict(row, quantity=quantity))
        elif operation == 'replace':
            projected.append(dict(row, odoo_product_id=product_id, product_id=False,
                                  supplier_product_id=False, unit_purchase_price=price,
                                  product=product_label or 'odoo:%s' % product_id))
        # Removal omits this exact row, leaving all frozen references intact.
    if seen != set(selected):
        raise ValueError('Die Materialauswahl ist nicht mehr vollständig. Bitte Matrix neu laden.')
    return projected


def _render_matrix_change_details(columns, projected, selected, refs, currency):
    """Show exact affected allocations and article reference costs before confirmation."""
    affected = {row['cabinet_id'] for row in selected}
    scoped_columns = [(cid, label) for cid, label in columns if cid in affected]
    labels = dict(scoped_columns)
    selected_ids = {row['id'] for row in selected}
    planned = {row['id']: row for row in projected if row['id'] in selected_ids}

    def describe(row):
        if row is None:
            return 'Entfällt'
        price = row['unit_purchase_price']
        return '%s | %g %s | %s' % (row.get('product') or material_key(row),
            row['quantity'], row['unit'],
            ('%.4f %s / Einheit' % (price, currency)) if price > 0 else 'EK nicht erfasst')

    detail = Markup('').join(Markup('<tr><td>%s (#%s)</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>') % (
        labels[row['cabinet_id']], row['cabinet_id'], row.get('lv') or '–', row.get('bmk') or '–',
        describe(row), describe(planned.get(row['id']))) for row in selected)
    scoped_refs = {cid: refs[cid] for cid in affected}

    def combined(index):
        if all(pair[index] is not None for pair in scoped_refs.values()):
            return [row for pair in scoped_refs.values() for row in pair[index]]
        return None

    return (Markup('<h5>Ausgewählte Materialzuordnungen – Alt / Neu</h5><div class="table-responsive">'
                   '<table class="table table-sm"><thead><tr><th>Auftrag / Verteiler</th><th>LV / NTG</th>'
                   '<th>BMK</th><th>Bisher</th><th>Geplant</th></tr></thead><tbody>%s</tbody></table></div>') % detail
            + Markup('<h5>Artikelkosten der betroffenen Verteiler nach Änderung</h5>')
            + render_article_cabinet_costs(scoped_columns,
                [row for row in projected if row['cabinet_id'] in affected],
                combined(0), combined(1), scoped_refs, currency))


def _matrix_project_editable_scope(project, expected_order_ids=None):
    """Resolve complete current project membership before selecting material."""
    _engineer(project.env)
    project.ensure_one()
    orders = project._sab_project_matrix_orders()
    if not orders or (expected_order_ids is not None and sorted(orders.ids) != expected_order_ids):
        raise ValidationError(_("Projektaufträge wurden geändert. Bitte Matrix neu laden."))
    members = _project_matrix_members(orders, project, project.env.company)
    cabinets = project.env['sab.project.bom'].browse([b.id for _, b in members])
    editable = cabinets.browse()
    for order in orders:
        editable |= order._sab_matrix_editable_cabinets()
    return orders, (editable & cabinets).filtered('sab_material_baseline_known')


def _matrix_multi_selection_scope(cabinets, scope=None):
    """Never allow a mixed project/company or a stale project order set."""
    projects = cabinets.project_id
    if len(projects) != 1 or any(b.project_id != projects for b in cabinets):
        raise ValidationError(_("Bitte Verteiler genau eines Projekts auswählen."))
    if scope and scope['project_id'] != projects.id:
        raise ValidationError(_("Das ursprüngliche Projekt wurde geändert."))
    orders, editable = _matrix_project_editable_scope(
        projects, scope['order_ids'] if scope else None)
    if cabinets - editable or cabinets.order_id - orders:
        raise ValidationError(_("Nur aktuelle bearbeitbare Projektverteiler auswählen."))
    return orders, {'project_id': projects.id, 'order_ids': sorted(orders.ids)}


class MatrixTechnicalEdit(models.Model):
    _inherit = "sale.order"

    def _sab_matrix_editable_cabinets(self):
        self.ensure_one()
        _engineer(self.env)
        self.check_access("read")
        if self.state not in ("sale", "done"):
            raise ValidationError(_("Materialbearbeitung benötigt einen bestätigten Auftrag."))
        cabinets = self.sab_matrix_cabinet_ids.filtered(
            lambda b: b.state == "draft" and not b.sab_handover_package_id)
        cabinets.check_access("write")
        return cabinets

    def action_sab_matrix_review(self, cabinet_id):
        if type(cabinet_id) is not int or cabinet_id <= 0:
            raise ValidationError(_("Bitte einen eindeutigen Verteiler auswählen."))
        cabinets = self._sab_matrix_editable_cabinets()
        cabinet = cabinets.filtered(lambda b: b.id == cabinet_id and b.order_id == self)
        if len(cabinet) != 1:
            raise ValidationError(_("Dieser Verteiler steht nicht zur technischen Freigabe zur Verfügung."))
        return cabinet.action_review_material_costs()

    def action_sab_matrix_handover(self, cabinet_id):
        """Open the existing package wizard for one explicitly selected cabinet."""
        self.ensure_one()
        _engineer(self.env)
        self.check_access("read")
        if type(cabinet_id) is not int or cabinet_id <= 0 or self.state not in ("sale", "done"):
            raise ValidationError(_("Bitte einen freigegebenen Verteiler eines bestätigten Auftrags auswählen."))
        cabinet = self.sab_matrix_cabinet_ids.filtered(
            lambda b: b.id == cabinet_id and b.order_id == self
            and b.state == "released" and not b.sab_handover_package_id)
        if len(cabinet) != 1:
            raise ValidationError(_("Dieser Verteiler steht nicht zur Einkaufszusammenfassung zur Verfügung. Bitte Matrix neu laden."))
        # Reuse the native selection/duplicate checks and existing wizard.
        # The wizard checks the selected scope again under transaction locks.
        action = cabinet.action_combine_released_cabinets()
        action["views"] = [(self.env.ref("sab_project.view_sab_procurement_package_wizard_form").id, "form")]
        return action

    def _sab_matrix_technical_action(self, cabinets, lines=None):
        self.ensure_one()
        form = self.env.ref("sab_project.sab_matrix_technical_line_form")
        action = {
            "type": "ir.actions.act_window",
            "name": _("Technische Materialposition"),
            "res_model": "sab.project.bom.line",
            "view_mode": "form",
            "views": [(form.id, "form")],
            "target": "new",
            "context": {"sab_matrix_cabinet_ids": sorted(cabinets.ids), "default_bom_id": False},
        }
        if lines is not None:
            lines.check_access("write")
            if len(lines) == 1:
                action.update(res_id=lines.id)
            else:
                action.update(
                    name=_("Materialzuordnungen dieses Verteilers"),
                    view_mode="list,form",
                    views=[(self.env.ref("sab_project.sab_matrix_technical_line_list").id, "list"),
                           (form.id, "form")],
                    domain=[("id", "in", sorted(lines.ids))],
                    target="current",
                )
            action["context"]["create"] = False
        return action

    def action_sab_matrix_add_material(self):
        cabinets = self._sab_matrix_editable_cabinets()
        if not cabinets:
            raise ValidationError(_("Es gibt keine bearbeitbare technische Einzelstückliste."))
        # No default cabinet: the operator must explicitly select one.
        return self._sab_matrix_technical_action(cabinets)

    def _sab_matrix_purchase_groups(self):
        """Read only the existing released packages of this order, without sudo."""
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("read")
        packages = self.sab_matrix_package_ids.filtered(
            lambda b: b.order_id == self and b.state == "released")
        packages.check_access("read")
        groups = packages.mapped("sab_material_group_ids").filtered("active")
        groups.check_access("read")
        return groups

    def _sab_matrix_purchase_action(self, kind, cabinet_id, key):
        self.ensure_one()
        scoped = kind in ("purchase-cabinet", "supplier-cabinet")
        if (type(cabinet_id) is not int or not isinstance(key, str)
                or (cabinet_id <= 0 if scoped else cabinet_id != 0)):
            raise ValidationError(_("Ungültige Einkaufs-Materialmatrix-Aktion."))
        groups = self._sab_matrix_purchase_groups().filtered(lambda g: g.material_key == key)
        if scoped:
            groups = groups.filtered(lambda g: cabinet_id in g.line_ids.source_cabinet_bom_id.ids)
            if len(groups) != 1:
                raise ValidationError(_("Keine eindeutige aktuelle Einkaufszuordnung für diesen Verteiler. Bitte Matrix neu laden."))
        if not groups:
            raise ValidationError(_("Keine aktuelle Einkaufszuordnung für diesen Artikel. Bitte Matrix neu laden."))
        # Reuse the package's live identity check for EVERY group before
        # opening a dialog; a historical-only or foreign group cannot be used.
        for group in groups:
            if group.bom_id._sab_matrix_group_for_key(key) != group:
                raise ValidationError(_("Artikelzuordnung wurde geändert. Bitte Matrix neu laden."))
        if kind == "supplier-cabinet":
            # The selected cabinet identifies exactly one live package group.
            # Supplier master assignment applies to that group, not just one
            # cabinet allocation; never collect other orders or packages here.
            return groups.action_assign_suppliers()
        if scoped:
            return groups.bom_id._sab_matrix_scoped_purchase_action(groups, cabinet_id)
        if kind == "supplier":
            return groups.action_assign_suppliers()
        if kind == "purchase-details":
            return groups.action_open_requirement_details()
        if len(groups) == 1:
            return groups.action_edit_allocations()
        # Multiple packages must never be silently reduced to the first one.
        return {
            "type": "ir.actions.act_window",
            "name": _("Einkaufspaket für Artikel auswählen"),
            "res_model": "sab.bom.material.group",
            "view_mode": "list",
            "views": [(self.env.ref("sab_project.sab_material_group_list").id, "list")],
            "domain": [("id", "in", sorted(groups.ids))],
            "context": {"create": False},
            "target": "current",
        }

    def _sab_matrix_direct_scope_lines(self, cabinet_id, key):
        """Resolve the complete explicit scope under existing engineering locks."""
        self.ensure_one()
        _engineer(self.env)
        self.check_access("read")
        if (type(cabinet_id) is not int or cabinet_id < 0
                or not isinstance(key, str) or not key.startswith("odoo:")):
            raise ValidationError(_("Ungültige technische Artikelauswahl."))
        self._sab_lock_bom_order()
        self.invalidate_recordset(["state", "sab_matrix_cabinet_ids"])
        cabinets = self._sab_matrix_editable_cabinets()
        if cabinet_id:
            cabinets = cabinets.filtered(lambda b: b.id == cabinet_id)
        if not cabinets:
            raise ValidationError(_("Keine bearbeitbaren Verteiler vorhanden. Bitte Matrix neu laden."))
        cabinets._sab_lock_technical_boms()
        if cabinets - self._sab_matrix_editable_cabinets():
            raise ValidationError(_("Verteiler wurden zwischenzeitlich freigegeben. Bitte Matrix neu laden."))
        cabinets.invalidate_recordset(["line_ids"])
        lines = cabinets.line_ids
        lines.check_access("read")
        lines.invalidate_recordset()
        lines = lines.filtered(lambda row: not row.sab_material_removed and row.quantity > 0
                               and material_key(row._sab_material_row()) == key)
        if not lines or (not cabinet_id and len(lines.bom_id) < 2):
            raise ValidationError(_("Keine passende vollständige Materialauswahl. Bitte Matrix neu laden."))
        return lines

    def _sab_open_direct_matrix_change(self, kind, cabinet_id, key):
        all_cabinets = kind in ("technical-replace-all", "technical-remove-all", "technical-quantity-all")
        if (type(cabinet_id) is not int
                or (cabinet_id != 0 if all_cabinets else cabinet_id <= 0)):
            raise ValidationError(_("Ungültiger Verteilerumfang. Bitte Matrix neu laden."))
        lines = self._sab_matrix_direct_scope_lines(cabinet_id, key)
        if kind in ("technical-replace", "technical-replace-all"):
            action = self._sab_matrix_replace_cabinet(lines, key)
        elif kind in ("technical-remove", "technical-remove-all"):
            action = self._sab_matrix_remove_cabinet(lines, key)
        elif kind in ("technical-quantity", "technical-quantity-all"):
            action = lines.action_sab_matrix_quantity_selected()
        else:
            raise ValidationError(_("Ungültige technische Materialmatrix-Aktion."))
        self.env[action['res_model']].browse(action['res_id'])._sab_bind_matrix_scope(
            self.id, cabinet_id, key)
        return action

    def action_sab_matrix_cell(self, kind, cabinet_id, key):
        if kind in ("purchase", "supplier", "purchase-cabinet", "supplier-cabinet", "purchase-details"):
            return self._sab_matrix_purchase_action(kind, cabinet_id, key)
        if kind in ("technical-replace", "technical-remove", "technical-replace-all", "technical-remove-all",
                    "technical-quantity", "technical-quantity-all"):
            return self._sab_open_direct_matrix_change(kind, cabinet_id, key)
        cabinets = self._sab_matrix_editable_cabinets()
        if kind == "technical-all":
            if type(cabinet_id) is not int or cabinet_id != 0 or not isinstance(key, str):
                raise ValidationError(_("Ungültige technische Sammelaktion."))
            lines = cabinets.line_ids
            lines.check_access("read")
            lines = lines.filtered(lambda row: not row.sab_material_removed and row.quantity > 0
                                   and material_key(row._sab_material_row()) == key)
            if len(lines.bom_id) < 2:
                raise ValidationError(_("Weniger als zwei bearbeitbare Verteiler betroffen. Bitte Matrix neu laden."))
            action = self._sab_matrix_technical_action(lines.bom_id, lines)
            action.update(name=_("Technik: alle bearbeitbaren Zuordnungen dieses Artikels"),
                          views=[(self.env.ref("sab_project.sab_matrix_technical_bulk_list").id, "list"),
                                 (self.env.ref("sab_project.sab_matrix_technical_line_form").id, "form")])
            return action
        if kind not in ("technical", "technical-add") or type(cabinet_id) is not int or not isinstance(key, str):
            raise ValidationError(_("Ungültige Materialmatrix-Aktion."))
        cabinet = cabinets.filtered(lambda b: b.id == cabinet_id)
        if not cabinet:
            raise ValidationError(_("Dieser Verteiler ist nicht mehr technisch bearbeitbar. Bitte Matrix neu laden."))
        lines = cabinet.line_ids
        lines.check_access("read")
        lines = lines.filtered(lambda row: not row.sab_material_removed
                               and material_key(row._sab_material_row()) == key)
        if kind == "technical-add":
            if lines:
                raise ValidationError(_("Der Artikel ist bereits in diesem Verteiler enthalten. Bitte Matrix neu laden."))
            # Resolve the current article identity within this exact order.
            # Do not resurrect historical-only rows or copy prices, suppliers,
            # LV references, quantities or source IDs from another cabinet.
            sources = self.sab_matrix_cabinet_ids.line_ids
            sources.check_access("read")
            sources = sources.filtered(lambda row: not row.sab_material_removed
                                       and material_key(row._sab_material_row()) == key)
            if not sources:
                raise ValidationError(_("Der Artikel ist nicht mehr im Auftrag enthalten. Bitte Matrix neu laden."))
            row = sources[0]._sab_material_row()
            action = self._sab_matrix_technical_action(cabinet)
            action["name"] = _("Artikel zu diesem Verteiler hinzufügen")
            action["context"].update(
                default_bom_id=cabinet.id,
                default_odoo_product_id=row["odoo_product_id"] or False,
                default_product_id=row["product_id"] if not row["odoo_product_id"] else False,
                default_unit=row["unit"],
                default_optional=row["optional"],
                default_quantity=1.0,
            )
            return action
        if not lines:
            raise ValidationError(_("Der Artikel ist nicht mehr in diesem Verteiler enthalten. Bitte Matrix neu laden."))
        return self._sab_matrix_technical_action(cabinet, lines)

    def _sab_matrix_replace_cabinet(self, lines, key):
        if not key.startswith("odoo:"):
            raise ValidationError(_("Bitte einen nativen Materialartikel auswählen."))
        lines = lines.filtered(lambda row: row.quantity > 0)
        if not lines:
            raise ValidationError(_("Keine aktive Materialzuordnung zum Austausch vorhanden. Bitte Matrix neu laden."))
        return lines.action_sab_matrix_replace_selected()

    def _sab_matrix_remove_cabinet(self, lines, key):
        if not key.startswith("odoo:"):
            raise ValidationError(_("Bitte einen nativen Materialartikel auswählen."))
        lines = lines.filtered(lambda row: row.quantity > 0)
        if not lines:
            raise ValidationError(_("Keine aktive Materialzuordnung zum Entfernen vorhanden. Bitte Matrix neu laden."))
        return lines.action_sab_matrix_remove_selected()


class MatrixProjectTechnicalEdit(models.Model):
    _inherit = "project.project"

    def action_sab_matrix_project_bulk_edit(self):
        self.ensure_one()
        _orders, cabinets = _matrix_project_editable_scope(self)
        lines = cabinets.line_ids
        lines.check_access('read')
        lines = lines.filtered(lambda row: not row.sab_material_removed
                               and row.quantity > 0 and row.odoo_product_id)
        if not lines:
            raise ValidationError(_("Keine bearbeitbaren Materialzuordnungen vorhanden."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Technik: Projektmaterial für Sammeländerung auswählen"),
            'res_model': 'sab.project.bom.line', 'view_mode': 'list',
            'views': [(self.env.ref('sab_project.sab_matrix_project_bulk_list').id, 'list')],
            'domain': [('id', 'in', sorted(lines.ids))],
            'context': {'create': False, 'sab_matrix_project_scope_id': self.id},
            'target': 'current',
        }


    def _sab_matrix_project_purchase_groups(self, key=None):
        """Resolve live package groups from the complete visible project scope."""
        self.ensure_one()
        _purchaser(self.env)
        if key is not None and (not isinstance(key, str) or not key):
            raise ValidationError(_('Ungültige Artikelauswahl.'))
        orders = self._sab_project_matrix_orders()
        if not orders:
            raise ValidationError(_('Keine sichtbaren bestätigten Projektaufträge.'))
        _project_matrix_members(orders, self, self.env.company)
        groups = self.env['sab.bom.material.group']
        for order in orders:
            current = order._sab_matrix_purchase_groups()
            if key is not None:
                current = current.filtered(lambda group: group.material_key == key)
            for group in current:
                if (group.bom_id.order_id != order or group.bom_id.project_id != self
                        or group.company_id != self.env.company
                        or group.bom_id._sab_matrix_group_for_key(group.material_key) != group):
                    raise ValidationError(_('Einkaufszuordnung wurde geändert. Bitte Matrix neu laden.'))
            groups |= current
        if not groups:
            raise ValidationError(_('Keine aktuellen Einkaufspakete für diese Auswahl vorhanden.'))
        return groups

    def _sab_matrix_project_purchase_list(self, groups):
        groups.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Einkauf: Projektartikel und Einkaufspakete auswählen'),
            'res_model': 'sab.bom.material.group', 'view_mode': 'list',
            'views': [(self.env.ref('sab_project.sab_project_matrix_purchase_group_list').id, 'list')],
            'domain': [('id', 'in', sorted(groups.ids))],
            'context': {'create': False}, 'target': 'current',
        }

    def action_sab_matrix_project_purchase_groups(self):
        return self._sab_matrix_project_purchase_list(self._sab_matrix_project_purchase_groups())


class MatrixTechnicalLine(models.Model):
    _inherit = "sab.project.bom.line"

    sab_matrix_order_id = fields.Many2one('sale.order', related='bom_id.order_id',
        string='Auftrag', readonly=True, compute_sudo=False)

    def action_sab_matrix_remove_technical_line(self):
        self.ensure_one()
        _engineer(self.env)
        self.check_access("unlink")
        cabinet = self.bom_id
        if cabinet not in cabinet.order_id._sab_matrix_editable_cabinets():
            raise ValidationError(_("Nur technische Entwurfspositionen können hier entfernt werden."))
        # Existing CRUD locks, draft protection and audit remain authoritative.
        self.unlink()
        return {"type": "ir.actions.act_window_close"}


    def _sab_matrix_replacement_snapshot(self, project_scope=None):
        """Lock and re-read the exact selected engineering allocations."""
        _engineer(self.env)
        if not self or self.exists() != self:
            raise ValidationError(_("Keine gültige Materialauswahl. Bitte Matrix neu laden."))
        self.check_access("write")
        cabinets = self.bom_id
        if project_scope or len(cabinets.order_id) > 1:
            orders, project_scope = _matrix_multi_selection_scope(cabinets, project_scope)
            orders._sab_lock_bom_order()
            orders.invalidate_recordset(['state', 'company_id', 'sab_project_id',
                                         'sab_revision_of_id', 'sab_purchase_ntg_review',
                                         'sab_calculation_line_ids', 'sab_bom_cabinet_first',
                                         'sab_matrix_cabinet_ids'])
        cabinets._sab_lock_technical_boms()
        cabinets.invalidate_recordset(['order_id', 'project_id', 'state',
                                       'sab_handover_package_id', 'sab_material_baseline_known'])
        self.invalidate_recordset()
        if self.exists() != self or self.bom_id != cabinets:
            raise ValidationError(_("Materialzuordnung wurde geändert. Bitte Matrix neu laden."))
        order = cabinets.order_id
        if project_scope:
            _matrix_multi_selection_scope(cabinets, project_scope)
        elif len(order) != 1 or cabinets - order._sab_matrix_editable_cabinets():
            raise ValidationError(_("Nur bearbeitbare Verteiler desselben Auftrags auswählen."))
        rows = [line._sab_material_row() for line in self.sorted('id')]
        if (any(row['removed'] or row['quantity'] <= 0 or not row['odoo_product_id'] for row in rows)
                or len({material_key(row) for row in rows}) != 1):
            raise ValidationError(_("Bitte aktuelle Zuordnungen desselben Materialartikels auswählen."))
        return rows

    def action_sab_matrix_replace_selected(self):
        return self._sab_open_matrix_change('replace')

    def action_sab_matrix_remove_selected(self):
        return self._sab_open_matrix_change('remove')

    def action_sab_matrix_quantity_selected(self):
        return self._sab_open_matrix_change('quantity')

    def _sab_open_matrix_change(self, operation):
        wizard = self.env['sab.matrix.technical.replace'].create({
            'line_ids': [Command.set(self.ids)], 'operation': operation,
        })
        title = {
            'remove': _("Ausgewählte Zuordnungen entfernen"),
            'replace': _("Ausgewählte Artikel austauschen"),
            'quantity': _("Mengen der ausgewählten Zuordnungen ändern"),
        }[operation]
        return {'type': 'ir.actions.act_window', 'name': title,
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.sab_matrix_technical_replace_form').id, 'form')],
                'target': 'new'}


class MatrixTechnicalReplace(models.TransientModel):
    _name = 'sab.matrix.technical.replace'
    _description = 'Technische Sammeländerung ausgewählter Materialzuordnungen'

    operation = fields.Selection([('replace', 'Artikelaustausch'), ('remove', 'Positionen entfernen'),
                                  ('quantity', 'Mengenänderung')],
                                 default='replace', required=True, readonly=True)
    confirm_removal = fields.Boolean(string='Ausgewählte Zuordnungen aus den Entwürfen entfernen')
    new_quantity = fields.Float(string='Neue Menge je ausgewählter Zuordnung', digits=(16, 3))
    confirm_quantity = fields.Boolean(string='Diese Menge ausdrücklich für jede ausgewählte Zuordnung setzen')
    line_ids = fields.Many2many('sab.project.bom.line', string='Ausgewählte Zuordnungen', readonly=True)
    source_fingerprint = fields.Json(readonly=True)
    matrix_scope = fields.Json(readonly=True, copy=False)
    product_id = fields.Many2one('product.product', string='Neuer Artikel', required=False)
    unit_purchase_price = fields.Float(string='Neuer Netto-EK je Einheit', digits=(16, 4))
    reason = fields.Char(string='Änderungsgrund')
    selected_quantity = fields.Float(string='Gesamtmenge der Auswahl', digits=(16, 3), compute='_compute_selected_costs')
    selected_optional = fields.Boolean(string='Nur optionale Zuordnungen', compute='_compute_selected_costs')
    selected_cost_before = fields.Float(string='Netto-EK bisher (Auswahl)', digits=(16, 4), compute='_compute_selected_costs')
    selected_cost_after = fields.Float(string='Netto-EK neu (Auswahl)', digits=(16, 4), compute='_compute_selected_costs')
    selected_cost_delta = fields.Float(string='EK-Abweichung (Auswahl)', digits=(16, 4), compute='_compute_selected_costs')
    selected_cost_before_known = fields.Boolean(compute='_compute_selected_costs')
    selected_cost_after_known = fields.Boolean(compute='_compute_selected_costs')
    selected_cost_delta_known = fields.Boolean(compute='_compute_selected_costs')
    selected_cabinet_cost_preview = fields.Text(
        string='Netto-EK je Verteiler (nur Auswahl; Auftragswährung)',
        compute='_compute_selected_costs')
    projected_cost_html = fields.Html(string='Projektkosten nach der Änderung',
        compute='_compute_projected_costs', compute_sudo=False, sanitize=True)

    @api.depends('operation', 'source_fingerprint', 'matrix_scope', 'line_ids',
                 'line_ids.bom_id.sab_material_revision', 'line_ids.bom_id.state',
                 'line_ids.bom_id.project_id.sab_project_material_matrix_html',
                 'new_quantity', 'unit_purchase_price', 'product_id', 'product_id.active',
                 'product_id.uom_id', 'product_id.type', 'product_id.company_id',
                 'product_id.sab_is_montage_time')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_projected_costs(self):
        for wizard in self:
            wizard.projected_cost_html = False
            source = wizard._origin
            if not source:
                continue
            try:
                wizard.projected_cost_html = wizard._sab_project_change_preview(source)
            except AccessError:
                wizard.projected_cost_html = Markup('<p class="text-warning">%s</p>') % _(
                    'Die Projektkosten sind mit diesen Rechten nicht vollständig lesbar.')
            except (ValueError, ValidationError) as error:
                wizard.projected_cost_html = Markup('<p class="text-warning">%s</p>') % str(error)

    def _sab_project_change_preview(self, source):
        """Read the real project scope without taking the locks used at confirmation."""
        self.ensure_one()
        _engineer(self.env)
        source.check_access('read')
        lines = source.line_ids
        lines.check_access('read')
        order = lines.bom_id.order_id
        snapshot = source.source_fingerprint or []
        project_scope = source.matrix_scope if source.matrix_scope and 'project_id' in source.matrix_scope else None
        if project_scope:
            _matrix_multi_selection_scope(lines.bom_id, project_scope)
        elif len(order) != 1 or lines.bom_id - order._sab_matrix_editable_cabinets():
            raise ValidationError(_('Die Materialauswahl ist nicht mehr aktuell. Bitte Matrix neu laden.'))
        if not snapshot or set(lines.ids) != {row['id'] for row in snapshot}:
            raise ValidationError(_('Die Materialauswahl ist nicht mehr aktuell. Bitte Matrix neu laden.'))
        product = self.product_id._origin
        if source.operation == 'replace':
            if not product:
                return False
            product.check_access('read')
            old = self.env['product.product'].browse(snapshot[0]['odoo_product_id']).exists()
            old.check_access('read')
            if (not old or product == old or not product.active or product.type == 'service'
                    or product.sab_is_montage_time or product.company_id and product.company_id != order.company_id
                    or product.uom_id != old.uom_id):
                raise ValidationError(_('Bitte einen anderen zulässigen Materialartikel mit gleicher Einheit wählen.'))
        project = order.sab_project_id
        orders = project._sab_project_matrix_orders()
        if order - orders:
            raise ValidationError(_('Der Auftrag gehört nicht zum sichtbaren Projektumfang der aktiven Firma.'))
        members = _project_matrix_members(orders, project, self.env.company)
        orders.mapped('sab_matrix_cabinet_ids').line_ids.check_access('read')
        rows = [r for _, cabinet in members for r in cabinet._sab_material_rows()]
        if source.matrix_scope and not project_scope:
            scope = source.matrix_scope
            editable = set(order._sab_matrix_editable_cabinets().ids)
            if scope['cabinet_id']:
                editable.intersection_update([scope['cabinet_id']])
            matching = {r['id'] for r in rows if r['cabinet_id'] in editable and not r['removed']
                        and r['quantity'] > 0 and material_key(r) == scope['key']}
            if scope['order_id'] != order.id or matching != set(lines.ids):
                raise ValidationError(_('Der Verteilerumfang wurde geändert. Bitte Matrix neu laden.'))
        projected = _matrix_project_change_rows(rows, snapshot, source.operation,
                                                self.new_quantity, self.unit_purchase_price, product.id,
                                                product.display_name if product else None)
        columns, references = [], {}
        for member, cabinet in members:
            label = cabinet.cabinet_line_id.description or cabinet.name
            if len(orders) > 1:
                label = '%s / %s' % (member.sab_offer_reference or member.name, label)
            columns.append((cabinet.id, label))
            references[cabinet.id] = (cabinet._sab_material_baseline_rows(),
                                       cabinet._sab_material_technical_rows())
        refs = {cid: tuple(rows if known else None for known, rows in pair)
                for cid, pair in references.items()}
        def combined(index):
            if all(pair[index] is not None for pair in refs.values()):
                return [r for pair in refs.values() for r in pair[index]]
            return None
        currency = order.company_id.currency_id.name
        return (render_cabinet_costs(columns, projected, combined(0), combined(1), refs, currency)
                + _render_matrix_change_details(columns, projected, snapshot, refs, currency))

    @api.depends('source_fingerprint', 'operation', 'unit_purchase_price', 'new_quantity')
    def _compute_selected_costs(self):
        for wizard in self:
            rows = wizard.source_fingerprint or []
            value = _matrix_selection_cost(rows, wizard.operation,
                                           wizard.unit_purchase_price, wizard.new_quantity)
            wizard.selected_quantity = value['quantity']
            wizard.selected_optional = value['optional']
            wizard.selected_cost_before = value['before']
            wizard.selected_cost_after = value['after']
            wizard.selected_cost_delta = value['delta']
            wizard.selected_cost_before_known = value['before_known']
            wizard.selected_cost_after_known = value['after_known']
            wizard.selected_cost_delta_known = value['delta_known']
            def display(amount, known, signed=False):
                return (format(amount, '+.4f' if signed else '.4f').replace('.', ',')
                        if known else _("Nicht erfasst"))
            preview = []
            for cabinet_id, label, cost in _matrix_selection_cabinet_preview(
                    rows, wizard.operation, wizard.unit_purchase_price, wizard.new_quantity):
                preview.append('%s [%s]: %s → %s (Δ %s)' % (
                    label, cabinet_id, display(cost['before'], cost['before_known']),
                    display(cost['after'], cost['after_known']),
                    display(cost['delta'], cost['delta_known'], signed=True)))
            wizard.selected_cabinet_cost_preview = '\n'.join(preview)

    @api.model_create_multi
    def create(self, vals_list):
        _engineer(self.env)
        if (any({'source_fingerprint', 'matrix_scope'}.intersection(vals) for vals in vals_list)
                or 'default_matrix_scope' in self.env.context):
            raise ValidationError(_("Die Ausgangsauswahl wird serverseitig festgeschrieben."))
        records = super().create(vals_list)
        for wizard in records:
            cabinets = wizard.line_ids.bom_id
            project_id = self.env.context.get('sab_matrix_project_scope_id')
            if project_id is not None and (type(project_id) is not int or project_id <= 0
                                           or cabinets.project_id.ids != [project_id]):
                raise ValidationError(_("Die Auswahl gehört nicht zum ursprünglichen Projekt."))
            scope = (_matrix_multi_selection_scope(cabinets)[1]
                     if project_id or len(cabinets.order_id) > 1 else None)
            snapshot = wizard.line_ids._sab_matrix_replacement_snapshot(scope)
            values = {'source_fingerprint': snapshot}
            if scope:
                values['matrix_scope'] = scope
            super(MatrixTechnicalReplace, wizard).write(values)
        return records

    def write(self, vals):
        if {'line_ids', 'source_fingerprint', 'matrix_scope', 'operation'}.intersection(vals):
            raise ValidationError(_("Die Ausgangsauswahl und Aktion dürfen nicht geändert werden."))
        return super().write(vals)

    def _sab_bind_matrix_scope(self, order_id, cabinet_id, key):
        self.ensure_one()
        if self.matrix_scope:
            raise ValidationError(_("Der ursprüngliche Verteilerumfang darf nicht geändert werden."))
        return super(MatrixTechnicalReplace, self).write({
            'matrix_scope': {'order_id': order_id, 'cabinet_id': cabinet_id, 'key': key},
        })

    def _sab_check_matrix_scope(self):
        """Never silently add or omit allocations after opening a direct dialog."""
        if not self.matrix_scope:
            return
        scope = self.matrix_scope
        if 'project_id' in scope:
            _matrix_multi_selection_scope(self.line_ids.bom_id, scope)
            return
        order = self.env['sale.order'].browse(scope['order_id']).exists()
        if not order:
            raise ValidationError(_("Der ursprüngliche Auftrag ist nicht mehr verfügbar."))
        lines = order._sab_matrix_direct_scope_lines(scope['cabinet_id'], scope['key'])
        if set(lines.ids) != set(self.line_ids.ids):
            raise ValidationError(_("Der Verteilerumfang wurde zwischenzeitlich geändert. Bitte Matrix neu laden."))

    @api.onchange('product_id')
    def _onchange_replacement_product(self):
        for wizard in self:
            company = wizard.line_ids.bom_id.order_id.company_id
            wizard.unit_purchase_price = (
                wizard.product_id.with_company(company).standard_price
                if wizard.product_id and len(company) == 1 else 0.0)

    def _sab_apply_selected_removal(self, lines):
        if self.operation != 'remove' or not self.confirm_removal:
            raise ValidationError(_("Bitte das Entfernen der ausgewählten Zuordnungen ausdrücklich bestätigen."))
        reason = (self.reason or '').strip()
        if not reason:
            raise ValidationError(_("Bitte einen Änderungsgrund angeben."))
        lines.check_access('unlink')
        # The caller already locked and checked the exact source snapshot.
        # Use ordinary CRUD; preserve the immutable offer snapshot and audit per cabinet.
        with _technical_edit(self.env, lines.bom_id, _("Technik: Sammelentfernung") + ': ' + reason):
            lines.unlink()
        return {'type': 'ir.actions.act_window_close'}

    def _sab_apply_selected_quantity(self, lines, snapshot):
        quantity = self.new_quantity
        reason = (self.reason or '').strip()
        if (self.operation != 'quantity' or not self.confirm_quantity
                or not math.isfinite(quantity) or quantity <= 0 or not reason):
            raise ValidationError(_("Bitte eine positive Menge je Zuordnung, einen Änderungsgrund und die Bestätigung eingeben."))
        if all(row['quantity'] == quantity for row in snapshot):
            raise ValidationError(_("Die ausgewählten Mengen sind bereits unverändert."))
        with _technical_edit(self.env, lines.bom_id, _("Technik: Mengenänderung") + ': ' + reason):
            lines.write({'quantity': quantity})
        return {'type': 'ir.actions.act_window_close'}

    def action_apply(self):
        self.ensure_one()
        _engineer(self.env)
        self.check_access('write')
        if self.matrix_scope:
            self._sab_check_matrix_scope()
        lines = self.line_ids
        if self.matrix_scope and 'project_id' in self.matrix_scope:
            snapshot = lines._sab_matrix_replacement_snapshot(self.matrix_scope)
        else:
            snapshot = lines._sab_matrix_replacement_snapshot()
        if snapshot != self.source_fingerprint:
            raise ValidationError(_("Die Materialauswahl wurde zwischenzeitlich geändert. Bitte Matrix neu laden."))
        if self.operation == 'remove':
            return self._sab_apply_selected_removal(lines)
        if self.operation == 'quantity':
            return self._sab_apply_selected_quantity(lines, snapshot)
        if self.operation != 'replace':
            raise ValidationError(_("Ungültige technische Sammelaktion."))
        product = self.product_id.exists()
        if not product:
            raise ValidationError(_("Bitte einen neuen Materialartikel auswählen."))
        product.check_access('read')
        source = self.env['product.product'].browse(snapshot[0]['odoo_product_id']).exists()
        source.check_access('read')
        company = lines.bom_id.order_id.company_id
        if (not source or product == source or not product.active or product.type == 'service'
                or product.sab_is_montage_time or product.company_id and product.company_id != company):
            raise ValidationError(_("Bitte einen anderen aktiven Materialartikel dieses Unternehmens auswählen."))
        if product.uom_id != source.uom_id:
            raise ValidationError(_("Bei anderer Mengeneinheit bitte den Einzelpositionseditor verwenden."))
        price = self.unit_purchase_price
        reason = (self.reason or '').strip()
        if not math.isfinite(price) or price <= 0 or not reason:
            raise ValidationError(_("Bitte einen positiven geprüften Netto-EK und einen Änderungsgrund angeben."))
        # Ordinary guarded CRUD and the existing per-cabinet audit are authoritative.
        # The old supplier and legacy article must not survive the substitution.
        with _technical_edit(self.env, lines.bom_id, _("Technik: Sammelaustausch") + ': ' + reason):
            lines.write({'odoo_product_id': product.id, 'product_id': False,
                         'supplier_product_id': False, 'unit_purchase_price': price})
        return {'type': 'ir.actions.act_window_close'}


class MatrixPurchasingEdit(models.Model):
    _inherit = "sab.project.bom"

    def _sab_matrix_group_for_key(self, key):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("read")
        if (not isinstance(key, str)
                or self.bom_scope != "procurement" or not self.sab_cabinet_first
                or self.state != "released"):
            raise ValidationError(_("Ungültige Einkaufs-Materialmatrix-Aktion."))
        self.line_ids.check_access("read")
        lines = self.line_ids.filtered(lambda row: not row.sab_material_removed
                                       and material_key(row._sab_material_row()) == key)
        group = self.sab_material_group_ids.filtered(lambda g: g.active and g.material_key == key)
        group.check_access("read")
        if not lines or len(group) != 1 or group.line_ids != lines:
            raise ValidationError(_("Artikelzuordnung wurde geändert. Bitte Matrix neu laden."))
        return group

    def _sab_matrix_scoped_purchase_action(self, group, cabinet_id):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("write")
        group.ensure_one()
        if group.bom_id != self or type(cabinet_id) is not int or cabinet_id <= 0:
            raise ValidationError(_("Ungültige Einkaufszuordnung."))
        if self._sab_matrix_group_for_key(group.material_key) != group:
            raise ValidationError(_("Artikelzuordnung wurde geändert. Bitte Matrix neu laden."))
        wizard = self.env["sab.bom.material.edit"].create({
            "group_id": group.id, "scope_cabinet_id": cabinet_id,
        })
        return _window(wizard._name, wizard, _("Einkauf: Material dieses Verteilers bearbeiten"),
                       "sab_project.sab_material_edit_form")

    def action_sab_matrix_cell(self, kind, cabinet_id, key):
        scoped = kind == "purchase-cabinet"
        if (kind not in ("purchase", "supplier", "purchase-cabinet", "purchase-details")
                or type(cabinet_id) is not int
                or (cabinet_id <= 0 if scoped else cabinet_id != 0)):
            raise ValidationError(_("Ungültige Einkaufs-Materialmatrix-Aktion."))
        group = self._sab_matrix_group_for_key(key)
        if scoped:
            return self._sab_matrix_scoped_purchase_action(group, cabinet_id)
        # These existing actions validate rights, scope and revision history;
        # supplier assignment is the existing immediate selection dialog.
        if kind == "supplier":
            return group.action_assign_suppliers()
        if kind == "purchase-details":
            return group.action_open_requirement_details()
        return group.action_edit_allocations()
