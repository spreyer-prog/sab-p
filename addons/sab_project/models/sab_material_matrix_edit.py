"""Direct matrix navigation to existing audited technical and purchasing edits."""
from odoo import models, _
from odoo.exceptions import ValidationError

from .sab_bom_material_control import _engineer, _purchaser
from .sab_material_logic import material_key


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
                    domain=[("id", "in", lines.ids)],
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

    def action_sab_matrix_cell(self, kind, cabinet_id, key):
        cabinets = self._sab_matrix_editable_cabinets()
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


class MatrixTechnicalLine(models.Model):
    _inherit = "sab.project.bom.line"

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


class MatrixPurchasingEdit(models.Model):
    _inherit = "sab.project.bom"

    def action_sab_matrix_cell(self, kind, cabinet_id, key):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("read")
        if (kind not in ("purchase", "supplier") or type(cabinet_id) is not int
                or cabinet_id != 0 or not isinstance(key, str)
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
        # These existing actions validate rights, scope and revision history;
        # supplier assignment is the existing immediate selection dialog.
        if kind == "supplier":
            return group.action_assign_suppliers()
        return group.action_edit_allocations()
