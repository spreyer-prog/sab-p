"""Keep native purchase material identity and requirement-unit display coherent."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_odoo_purchase_project_status import (
    _readable_native_purchase_order, _reconciled_native_requirement_quantities,
)
from .sab_receipt_cost import project_purchase_net_cost


def _assert_bound_material_line(line, requirement=None):
    if requirement is None:
        requirement = line.sab_purchase_requirement_id
    if not requirement:
        return
    requirement._sab_check_bom_source()
    if line.display_type or not line.product_id or line.product_id != requirement.odoo_product_id:
        raise ValidationError(_(
            "Die Bestellposition gehört nicht zum Artikel des Materialbedarfs. "
            "Bitte den Artikel in der Materialbearbeitung ändern, nicht die "
            "bestehende Bestellzuordnung überschreiben."
        ))
    requirement._sab_check_stock_uoms(line.product_uom_id, line.product_id.uom_id)


def _assert_bound_supplier_line(line, requirement=None):
    """Recheck live sourcing before approval/dispatch, never on historical reads."""
    if requirement is None:
        requirement = line.sab_purchase_requirement_id
        if not requirement:
            return
        _assert_bound_material_line(line)
    else:
        _assert_bound_material_line(line, requirement)
    order = line.order_id
    if order.currency_id != order.company_id.currency_id:
        raise ValidationError(_(
            "SAB-P-Materialbestellungen verwenden Firmenwährung. "
            "Die Bestellwährung weicht ab; bitte die Einkaufskonditionen "
            "vor Freigabe oder Versand klären: %s"
        ) % requirement.name)
    project_purchase_net_cost(line, requirement)
    requirement._sab_check_native_supplier_articles(company=order.company_id)
    article = requirement.supplier_product_id
    if article._sab_odoo_uom() != requirement._sab_expected_odoo_uom():
        raise ValidationError(_(
            "Die Mengeneinheit des Lieferantenartikels stimmt nicht mehr mit "
            "dem Materialbedarf überein: %s"
        ) % requirement.name)
    supplier = article.supplier_id
    if (not supplier or not supplier.partner_id or order.partner_id != supplier.partner_id
            or (order.sab_supplier_id and order.sab_supplier_id != supplier)):
        raise ValidationError(_(
            "Der Lieferant der Bestellposition stimmt nicht mit dem gewählten "
            "Lieferantenartikel überein. Bitte die Materialzuordnung prüfen: %s"
        ) % requirement.name)
    # The supplier code in the actual native document must not drift from
    # the selected article. Do not silently rewrite an already sent RFQ.
    prefix = "Lieferanten-Art.-Nr.:"
    codes = [part.strip()[len(prefix):].strip() for part in (line.name or "").splitlines()
             if part.strip().startswith(prefix)]
    if codes != [(article.supplier_article_number or "").strip()]:
        raise ValidationError(_(
            "Die Lieferantenartikelnummer im Bestelltext stimmt nicht mit "
            "dem gewählten Lieferantenartikel überein. Bitte Bestelltext "
            "prüfen: %s"
        ) % requirement.name)


def _assert_reciprocal_purchase_links(lines, reverse_requirements, active_bound_lines):
    """Reject missing, extra or duplicated identities before approval/dispatch."""
    reverse = {}
    for requirement in reverse_requirements:
        reverse.setdefault(requirement.odoo_purchase_line_id.id, set()).add(requirement.id)
    forward = {}
    for line in active_bound_lines:
        if getattr(line, 'sab_material_allocation_grouped', False) is True:
            for identity in line._sab_material_requirements().ids:
                forward.setdefault(identity, set()).add(line.id)
        else:
            forward.setdefault(line.sab_purchase_requirement_id.id, set()).add(line.id)
    for line in lines:
        requirement = line.sab_purchase_requirement_id
        expected = {requirement.id} if requirement else set()
        if getattr(line, 'sab_material_allocation_grouped', False) is True:
            expected = set(line._sab_material_requirements().ids)
        if (reverse.get(line.id, set()) != expected
                or any(forward.get(identity, set()) != {line.id} for identity in expected)):
            raise ValidationError(_(
                "Die Bestellposition hat keine eindeutige Materialzuordnung. "
                "Bitte die Bestellzuordnung prüfen; keine automatische Korrektur."
            ))


def _check_current_purchase_links(lines):
    """Check both directions at approval, dispatch and direct receipt entry."""
    if not lines:
        return True
    lines.check_access('read')
    # Sudo is used only for the identity comparison, not for returning data
    # or changing links. Include archived demands and other active orders.
    reverse_requirements = lines.env['sab.purchase.requirement'].sudo().with_context(active_test=False).search([
        ('odoo_purchase_line_id', 'in', lines.ids),
    ])
    requirement_ids = lines._sab_material_requirements().ids
    active_bound_lines = lines.env['purchase.order.line'].sudo().with_context(active_test=False).search([
        ('sab_purchase_requirement_id', 'in', requirement_ids),
        ('order_id.state', '!=', 'cancel'),
    ]) if requirement_ids else lines.env['purchase.order.line']
    if requirement_ids:
        allocations = lines.env['sab.purchase.material.allocation'].sudo().search([
            ('requirement_id', 'in', requirement_ids),
            ('purchase_line_id.order_id.state', '!=', 'cancel'),
        ])
        active_bound_lines |= allocations.purchase_line_id.with_env(active_bound_lines.env)
        active_bound_lines._sab_check_persisted_material_allocations()
    _assert_reciprocal_purchase_links(lines, reverse_requirements, active_bound_lines)
    lines._sab_check_persisted_material_allocations()
    return True


def _requirement_display_quantities(requirement):
    line = requirement.odoo_purchase_line_id
    if not line:
        return 0.0, 0.0, False
    order = _readable_native_purchase_order(line)
    if not order:
        if requirement.odoo_purchase_state == 'cancel':
            return 0.0, 0.0, False
        return 0.0, 0.0, _("Die Bestellposition ist für diese Anzeige nicht vollständig einsehbar.")
    if order.state == 'cancel':
        return 0.0, 0.0, False
    try:
        if (line.sab_purchase_requirement_id != requirement
                and not (getattr(line, 'sab_material_allocation_grouped', False) is True
                         and requirement in line._sab_material_requirements())):
            raise ValidationError(_("Die Bestellposition hat keine eindeutige Materialzuordnung."))
        _assert_bound_material_line(line)
        line._sab_check_current_material_identity()
        ordered, received = _reconciled_native_requirement_quantities(requirement, line)
    except AccessError:
        return 0.0, 0.0, _("Die Bestellposition ist für diese Anzeige nicht vollständig einsehbar.")
    except ValidationError as error:
        # A historical inconsistent link must remain inspectable. Do not
        # repair it, count it as valid zero, or prevent opening the record.
        return 0.0, 0.0, str(error)
    return ordered, received, False


class PurchaseOrderLineSabMaterialValidation(models.Model):
    _inherit = 'purchase.order.line'

    def _sab_check_current_material_identity(self):
        """Read-only identity check shared by operational and display paths."""
        return _check_current_purchase_links(self)

    @api.constrains('sab_purchase_requirement_id', 'product_id', 'product_uom_id', 'display_type')
    def _sab_check_bound_material_line(self):
        for line in self:
            _assert_bound_material_line(line)
            if line.sab_material_allocation_grouped:
                for requirement in line._sab_material_requirements() - line.sab_purchase_requirement_id:
                    _assert_bound_material_line(line, requirement)


class PurchaseOrderSabMaterialValidation(models.Model):
    _inherit = 'purchase.order'

    def _sab_check_bound_purchase_sources(self):
        """Check only pending SAB-P orders, not already posted history."""
        pending = self.filtered(
            lambda order: order.sab_is_suite_order
            and order.state in ('draft', 'sent', 'to approve'))
        lines = pending.mapped('order_line')
        if not lines:
            return True
        _check_current_purchase_links(lines)
        for line in lines:
            _assert_bound_supplier_line(line)
            if line.sab_material_allocation_grouped:
                from .sab_native_stock_extra import _check_stock_source, _free_stock_net_cost
                article = line.sab_purchase_requirement_id.supplier_product_id
                requirements = line._sab_material_requirements()
                for requirement in requirements - line.sab_purchase_requirement_id:
                    if requirement.supplier_product_id != article:
                        raise ValidationError(_('Abweichender Lieferantenartikel in der gebündelten Bestellposition.'))
                    _assert_bound_supplier_line(line, requirement)
                stock = line._sab_material_stock_article()
                if stock:
                    if stock != article or line.product_uom_id != line.product_id.uom_id:
                        raise ValidationError(_('Abweichender Lagerartikel in der gebündelten Bestellposition.'))
                    _check_stock_source(line.order_id, stock, line.product_id)
                    _free_stock_net_cost(line)
        return True

    def _sab_check_nonempty_purchase(self):
        result = super()._sab_check_nonempty_purchase()
        for order in self:
            order.order_line._sab_check_bound_material_line()
        self._sab_check_bound_purchase_sources()
        return result


class SabPurchaseRequirementNativeDisplay(models.Model):
    _inherit = 'sab.purchase.requirement'

    sab_native_ordered_requirement_qty = fields.Float(
        string='Bestellt (Bedarfseinheit)', digits='Product Unit',
        compute='_compute_sab_native_display_quantities')
    sab_native_received_requirement_qty = fields.Float(
        string='Geliefert (Bedarfseinheit)', digits='Product Unit',
        compute='_compute_sab_native_display_quantities')
    sab_native_quantity_issue = fields.Char(
        string='Artikel-/Einheitenprüfung', compute='_compute_sab_native_display_quantities')
    sab_native_purchase_uom_id = fields.Many2one(
        related='odoo_purchase_line_id.product_uom_id', string='Bestelleinheit', readonly=True)

    @api.depends(
        'bom_id', 'bom_line_id.bom_id',
        'unit', 'odoo_product_id', 'odoo_purchase_line_id',
        'odoo_purchase_line_id.order_id.state', 'odoo_purchase_line_id.product_id',
        'odoo_purchase_line_id.sab_purchase_requirement_id', 'odoo_purchase_line_id.display_type',
        'odoo_purchase_line_id.product_id.uom_id', 'odoo_purchase_line_id.product_uom_id',
        'odoo_purchase_line_id.product_uom_id.factor', 'odoo_purchase_line_id.product_qty',
        'odoo_purchase_line_id.qty_received', 'odoo_purchase_line_id.qty_received_method',
        'odoo_purchase_line_id.move_ids.state', 'odoo_purchase_line_id.move_ids.quantity',
        'odoo_purchase_line_id.move_ids.product_uom', 'odoo_purchase_line_id.move_ids.product_uom.factor',
        'odoo_purchase_line_id.move_ids.to_refund', 'odoo_purchase_line_id.move_ids.origin_returned_move_id',
        'odoo_purchase_line_id.move_ids.location_id.usage', 'odoo_purchase_line_id.move_ids.location_dest_id.usage',
    )
    @api.depends_context('uid', 'company')
    def _compute_sab_native_display_quantities(self):
        for requirement in self:
            ordered, received, issue = _requirement_display_quantities(requirement)
            requirement.sab_native_ordered_requirement_qty = ordered
            requirement.sab_native_received_requirement_qty = received
            requirement.sab_native_quantity_issue = issue
