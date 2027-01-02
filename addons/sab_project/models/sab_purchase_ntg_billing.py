"""Guard customer invoice posting while purchasing NTG reviews are unresolved."""
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_compare

from .sab_purchase_ntg_decision_history import (
    effective_no_bill_snapshot, append_no_bill_reassessment, describe_no_bill_reassessments)

from .sab_purchase_ntg_scope import (PHYSICAL_SCOPE_DEPENDS, review_has_active_material,
                                     nonbilling_scope_aligned, invoice_warnings,
                                     invoice_customer_matches)


_NO_BILL_WRITE = ContextVar('sab_purchase_ntg_no_bill_write', default=False)
_FINAL_BOOKING = ContextVar('sab_purchase_ntg_final_booking', default=None)
_CORRECTION_CREATE = ContextVar('sab_purchase_ntg_correction_create', default=None)
_CORRECTION_POST = ContextVar('sab_purchase_ntg_correction_post', default=None)


def _is_sab_ntg_invoice(move):
    return bool(move and (move.sab_purchase_ntg_final_origin_id or move.sab_purchase_ntg_draft_review_id))


def _is_authorized_ntg_correction_copy(move, values):
    scope = _CORRECTION_CREATE.get()
    return bool(scope and len(move) == 1 and scope[0] is move.env.cr
                and scope[1:] == (move.env.uid, move.id)
                and _is_sab_ntg_invoice(move) and move.state == 'posted'
                and move.move_type == 'out_invoice' and values.get('move_type') == 'out_refund'
                and values.get('reversed_entry_id') == move.id
                and values.get('sab_purchase_ntg_correction_of_id') == move.id)


def _is_authorized_separate_ntg_correction(move):
    scope = _CORRECTION_POST.get()
    if not (scope and len(move) == 1 and scope[0] is move.env.cr
            and scope[1:] == (move.env.uid, move.id)):
        return False
    source = move.sab_purchase_ntg_correction_of_id
    return bool(move.move_type == 'out_refund' and source and move.reversed_entry_id == source
                and source.state == 'posted' and source.move_type == 'out_invoice'
                and source.sab_purchase_ntg_draft_review_id and not source.sab_purchase_ntg_final_origin_id
                and source.company_id == move.company_id)


def _is_authorized_final_ntg_correction(move, review):
    scope = _CORRECTION_POST.get()
    if not (scope and len(move) == 1 and scope[0] is move.env.cr
            and scope[1:] == (move.env.uid, move.id)):
        return False
    source = move.sab_purchase_ntg_correction_of_id
    return bool(move.move_type == 'out_refund' and source and move.reversed_entry_id == source
                and source.state == 'posted' and source.move_type == 'out_invoice'
                and source.sab_purchase_ntg_final_origin_id and not source.sab_purchase_ntg_draft_review_id
                and review.sab_purchase_ntg_review
                and review.sab_revision_of_id == source.sab_purchase_ntg_final_origin_id
                and source.company_id == move.company_id == review.company_id
                and review in source.invoice_line_ids.sale_line_ids.order_id)


def _is_authorized_final_booking(move):
    scope = _FINAL_BOOKING.get()
    if not (scope and len(move) == 1 and scope[0] is move.env.cr
            and scope[1:3] == (move.env.uid, move.id)):
        return False
    origin = move.sab_purchase_ntg_final_origin_id
    if not origin:
        origin = move.sab_purchase_ntg_draft_review_id.sab_revision_of_id
    return bool(origin and scope[3] == origin.id)


def _is_authorized_delivery_booking(move):
    """Only during the native posting of this exact revalidated delivery draft."""
    from .sab_delivery_invoice import _POSTING
    return bool(len(move) == 1 and _POSTING.get() == (move.env.cr, move.env.uid, move.id)
                and move.move_type == 'out_invoice' and move.sab_invoice_cabinet_picking_id
                and not _is_sab_ntg_invoice(move) and not move.sab_purchase_ntg_correction_of_id)


_NO_BILL_REASON = 'sab_purchase_ntg_no_bill_reason'
_NO_BILL_FIELDS = {'sab_purchase_ntg_no_bill_snapshot', 'sab_purchase_ntg_no_bill_at',
                   'sab_purchase_ntg_no_bill_proposal',
                   'sab_purchase_ntg_no_bill_by_id', 'sab_purchase_ntg_no_bill_current',
                   'sab_purchase_ntg_no_bill_reassessments', 'sab_purchase_ntg_no_bill_reassessment_proposal',
                   'sab_purchase_ntg_no_bill_reassessment_log'}
_SOURCE_FIELDS = ('bom_id', 'source_cabinet_bom_id', 'source_cabinet_line_id',
                  'odoo_product_id', 'product_id', 'supplier_product_id')
_SOURCE_VALUES = ('quantity', 'unit', 'unit_purchase_price', 'optional', 'note',
                  'sab_extra_material_usage')
_SOURCE_DEPENDS = ('sab_material_removed', 'sab_ntg_purchase_basis') + _SOURCE_FIELDS + _SOURCE_VALUES + PHYSICAL_SCOPE_DEPENDS
_QUANTITY_DEPENDS = ('sab_calculation_line_ids.sab_increase_material_id',
    'sab_calculation_line_ids.sab_increase_material_qty', 'sab_calculation_line_ids.quantity',
    'sab_calculation_line_ids.unit_recommended_net_price',
    'sab_calculation_line_ids.sab_increase_material_id.source_cabinet_line_id.sab_source_calculation_line_id',
    *('sab_calculation_line_ids.sab_increase_material_id.' + key for key in _SOURCE_DEPENDS))
_DECISION_DEPENDS = (*_QUANTITY_DEPENDS, 'state', 'sab_purchase_ntg_review', 'sab_revision_of_id', _NO_BILL_REASON,
                     'sab_purchase_ntg_no_bill_snapshot', 'sab_purchase_ntg_no_bill_at',
                     'sab_purchase_ntg_no_bill_by_id', 'sab_purchase_ntg_no_bill_reassessments')


def _purchase_ntg_source_snapshot(review):
    """JSON-compatible, exact active material scope; no current catalogue prices."""
    entries = []
    for row in sorted(review.sab_purchase_ntg_source_ids, key=lambda row: row.id):
        if row.sab_material_removed:
            continue
        # Compare contractual buying terms while retaining all live identities,
        # quantities, units, notes and the physical/requirement checks.
        basis = getattr(row, 'sab_ntg_purchase_basis', False) or {}
        relations = {key: getattr(row, key).id or False for key in _SOURCE_FIELDS}
        values = {key: getattr(row, key) for key in _SOURCE_VALUES}
        if basis:
            relations['supplier_product_id'] = basis['supplier_product_id']
            values['unit_purchase_price'] = basis['unit_purchase_price']
        entries.append([row.id, *relations.values(), *values.values()])
    for line in sorted((line for line in getattr(review, 'sab_calculation_line_ids', ())
                        if getattr(line, 'sab_increase_material_id', False)), key=lambda line: line.id):
        material = line.sab_increase_material_id
        entries.append([material.id, 'quantity', line.id, line.sab_increase_material_qty,
                        line.quantity, line.unit_recommended_net_price, material.quantity, material.unit,
                        material.odoo_product_id.id, material.source_cabinet_line_id.id,
                        material.source_cabinet_line_id.quantity, material.sab_material_removed,
                        material.source_cabinet_line_id.sab_material_removed])
    return entries


def _first_no_bill_proposal(review, reason):
    """Bind a saved first decision reason to the exact, aligned material scope."""
    reason = (reason or '').strip()
    if not reason:
        return False
    if not nonbilling_scope_aligned(review):
        raise ValidationError(_('Die Entscheidung benötigt eindeutig zugeordnetes, aktives Zusatzmaterial mit übereinstimmender Einzelstückliste.'))
    return {'reason': reason, 'snapshot': _purchase_ntg_source_snapshot(review)}


def _require_first_no_bill_proposal(review, reason):
    expected = _first_no_bill_proposal(review, reason)
    if not expected or review.sab_purchase_ntg_no_bill_proposal != expected:
        raise ValidationError(_('Der Materialstand oder die Begründung hat sich seit Erfassung geändert oder wurde noch nicht geprüft. Bitte erneut prüfen und die Begründung speichern.'))
    return expected['snapshot']


def _no_bill_current(review):
    if not (review.sab_purchase_ntg_review and review.state == 'cancel'
            and review.sab_purchase_ntg_no_bill_at and review.sab_purchase_ntg_no_bill_by_id
            and (review.sab_purchase_ntg_no_bill_reason or '').strip()):
        return False
    try:
        snapshot = effective_no_bill_snapshot(
            review.sab_purchase_ntg_no_bill_snapshot, review.sab_purchase_ntg_no_bill_reassessments)
    except ValueError:
        return False
    return (snapshot == _purchase_ntg_source_snapshot(review)
            and nonbilling_scope_aligned(review))


def _pending_purchase_ntg(order):
    # Cancelling a technical draft is not a documented commercial disposition
    # of material which is still assigned to the project. A deliberate decision
    # applies only to its exact, recorded source scope.
    return any(review.sab_purchase_ntg_review and (
        review.state != 'cancel' or (review_has_active_material(review)
                                    and not _no_bill_current(review)))
        for review in order.sab_purchase_ntg_review_ids)


def _check_invoice_quantity_units(source, target):
    """Odoo 19 factor conversion alone does not prove a common dimension."""
    if (not source or not target or not isfinite(source.factor) or not isfinite(target.factor)
            or source.factor <= 0 or target.factor <= 0
            or not isfinite(source.rounding) or not isfinite(target.rounding)
            or source.rounding <= 0 or target.rounding <= 0
            or (source != target and not source._has_common_reference(target))):
        raise ValidationError(_(
            'Nachtragsabrechnung gesperrt: Nicht kompatible oder ungültige Mengeneinheit '
            'der Vertrags- oder Rechnungsposition. Bitte kaufmännisch klären.'))


def _linked_invoice_entry_amounts(line, entry):
    """Validate one exact ordinary contractual invoice or credit line."""
    move = entry.move_id
    if entry.sale_line_ids.ids != [line.id]:
        raise ValidationError(_(
            'Nachtragsabrechnung gesperrt: Eine relevante Rechnungszeile '
            'ist nicht eindeutig einer Vertragsposition zugeordnet. '
            'Bitte die Mengenaufteilung kaufmännisch klären.'))
    if (entry.product_id != line.product_id
            or move.company_id != line.order_id.company_id
            or move.currency_id != line.order_id.currency_id):
        raise ValidationError(_(
            'Nachtragsabrechnung gesperrt: Artikel, Firma oder Währung '
            'der Rechnungszeile weichen von der Vertragsposition ab.'))
    if not invoice_customer_matches(line.order_id, move):
        raise ValidationError(_(
            'Nachtragsabrechnung gesperrt: Der Rechnungsempfänger gehört nicht zum vereinbarten Rechnungskunden.'))
    if not isfinite(entry.quantity) or entry.quantity < 0:
        raise ValidationError(_(
            'Nachtragsabrechnung gesperrt: Negative oder ungültige '
            'Rechnungsmengen bitte über einen eindeutigen Korrekturbeleg klären.'))
    _check_invoice_quantity_units(entry.product_uom_id, line.product_uom_id)
    quantity = entry.product_uom_id._compute_quantity(
        entry.quantity, line.product_uom_id, round=False)
    if not isfinite(quantity) or quantity < 0:
        raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültige umgerechnete Rechnungsmenge.'))
    net = entry.price_subtotal
    if not isfinite(net) or (line.price_subtotal >= 0 and net < 0):
        raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültiger Nettobetrag der Rechnungsposition.'))
    return quantity, net


def _linked_invoice_quantities(line, pending):
    """Use exact native sale-line links for quantities and net subtotals."""
    posted = current = posted_net = current_net = 0.0
    for entry in line.invoice_lines:
        move = entry.move_id
        is_current = move in pending and move.move_type == 'out_invoice'
        is_posted = (move not in pending
                     and (move.state == 'posted' or move.payment_state == 'invoicing_legacy')
                     and move.move_type in ('out_invoice', 'out_refund'))
        if not (is_current or is_posted):
            continue
        # A many-to-many link alone does not allocate the invoice quantity.
        # Never assign the entire quantity (particularly a credit) to every
        # linked contractual line while deciding whether a final bill is safe.
        quantity, net = _linked_invoice_entry_amounts(line, entry)
        if is_current:
            current += quantity
            current_net += net
        else:
            sign = 1 if move.move_type == 'out_invoice' else -1
            posted += sign * quantity
            posted_net += sign * net
        if not all(isfinite(v) for v in (posted, current, posted_net, current_net)):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültige kumulierte Rechnungsmenge oder Nettobetrag.'))
    return posted, current, posted_net, current_net


def _quantity_exceeds(value, limit):
    """Only tolerate binary arithmetic noise, not commercial UoM rounding."""
    return value > limit and value - limit > 1e-12 * max(abs(value), abs(limit))


def _check_original_purchase_ntg_refunds(order, refunds):
    """A new linked credit must not invent an original contractual balance."""
    if not any(review.sab_purchase_ntg_review for review in order.sab_purchase_ntg_review_ids):
        return
    for line in order.order_line:
        if line.display_type or line.is_downpayment:
            continue
        current_entries = [entry for entry in line.invoice_lines if entry.move_id in refunds]
        if not current_entries:
            continue
        if not isfinite(line.price_subtotal):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültiger Vertragsnettobetrag.'))
        # Only already posted history funds a credit. Pending invoices or
        # unrelated draft credits do not increase that balance. All selected
        # refunds are evaluated together under the same billing gate.
        posted, current_invoice_qty, posted_net, current_invoice_net = _linked_invoice_quantities(line, refunds)
        quantity = net = 0.0
        for entry in current_entries:
            amount, subtotal = _linked_invoice_entry_amounts(line, entry)
            quantity += amount
            net += subtotal
        if not isfinite(quantity) or not isfinite(net):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültige kumulierte Gutschrift.'))
        if _quantity_exceeds(quantity, posted):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Die Gutschrift überschreitet die bereits netto fakturierte Menge der Vertragsposition.'))
        # Negative contract lines and native down-payment deductions are not
        # ordinary positive contractual balances. Retain their existing policy.
        if (line.price_subtotal >= 0
                and line.order_id.currency_id.compare_amounts(net, posted_net) > 0):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Die Gutschrift überschreitet den bereits netto fakturierten Betrag der Vertragsposition.'))


def _closes_original_quantities(lines, pending):
    """Recognize closure by contractual quantities OR complete net billing.

    Native down payments have separate lines. A draft cannot evade the closing
    gate by reducing quantity while charging the whole contract value. Credits
    offset only after posting. Negative contract lines retain the existing
    quantity guard; they are not silently netted against other contract rows.
    """
    positive = positive_net = False
    all_closed = all_net_closed = all_individually_closed = True
    for line in lines:
        if line.display_type or line.is_downpayment:
            continue
        if not isfinite(line.product_uom_qty):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültige Vertragsmenge.'))
        if line.product_uom_qty < 0:
            continue
        if line.product_uom_qty == 0:
            # A zero-quantity contractual row is not a native down payment.
            # Check only the invoices being posted, not historical documents.
            for entry in line.invoice_lines:
                if entry.move_id not in pending or entry.move_id.move_type != 'out_invoice':
                    continue
                quantity, net = _linked_invoice_entry_amounts(line, entry)
                if quantity != 0 or net != 0:
                    raise ValidationError(_(
                        'Nachtragsabrechnung gesperrt: Eine Vertragsposition mit beauftragter Nullmenge '
                        'darf nicht mit einer Menge oder einem Nettobetrag abgerechnet werden. '
                        'Bitte die verbindliche Vertragsgrundlage klären.'))
            continue
        _check_invoice_quantity_units(line.product_uom_id, line.product_uom_id)
        rounding = line.product_uom_id.rounding
        sub_rounding_contract = float_compare(line.product_uom_qty, 0, precision_rounding=rounding) <= 0
        contract_net = line.price_subtotal
        if not isfinite(contract_net):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültiger Vertragsnettobetrag.'))
        posted, current, posted_net, current_net = _linked_invoice_quantities(line, pending)
        if not isfinite(posted + current) or not isfinite(posted_net + current_net):
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Ungültige kumulierte Rechnungsmenge oder Nettobetrag.'))
        has_current = current > 0
        if has_current and _quantity_exceeds(posted + current, line.product_uom_qty):
            raise ValidationError(_(
                'Nachtragsabrechnung gesperrt: Eine Vertragsposition würde '
                'über die beauftragte Menge hinaus abgerechnet. Bitte die '
                'Rechnungsmenge oder die verbindliche Vertragsgrundlage klären.'))
        positive = positive or has_current
        quantity_closed = (not _quantity_exceeds(line.product_uom_qty, posted + current)
                           if sub_rounding_contract else
                           float_compare(posted + current, line.product_uom_qty,
                                         precision_rounding=rounding) >= 0)
        all_closed = all_closed and quantity_closed
        currency = line.order_id.currency_id
        if contract_net < 0:
            all_net_closed = False
            all_individually_closed = all_individually_closed and quantity_closed
            continue
        if current_net > 0 and currency.compare_amounts(posted_net + current_net, contract_net) > 0:
            raise ValidationError(_(
                'Nachtragsabrechnung gesperrt: Eine Vertragsposition würde über den beauftragten Nettobetrag '
                'hinaus abgerechnet. Bitte die verbindliche Vertragsgrundlage klären.'))
        positive_net = positive_net or current_net > 0
        net_closed = currency.compare_amounts(posted_net + current_net, contract_net) >= 0
        all_net_closed = all_net_closed and net_closed
        all_individually_closed = all_individually_closed and (quantity_closed or (contract_net > 0 and net_closed))
    # Also close a mixed contract when each position is exhausted by either
    # its own quantity or its own positive net value. Preserve both existing
    # aggregate gates (including their handling of zero-value positions).
    return ((positive and all_closed) or (positive_net and all_net_closed)
            or ((positive or positive_net) and all_individually_closed))


def _check_purchase_ntg_document_identity(order, move):
    """Check every linked customer document, including native down payments."""
    if not any(review.sab_purchase_ntg_review for review in order.sab_purchase_ntg_review_ids):
        return
    if move.company_id != order.company_id or move.currency_id != order.currency_id:
        raise ValidationError(_('Nachtragsabrechnung gesperrt: Firma oder Währung des Belegs weichen von der Vertragsgrundlage ab.'))
    if not invoice_customer_matches(order, move):
        if move.move_type == 'out_refund':
            raise ValidationError(_('Nachtragsabrechnung gesperrt: Der Gutschriftempfänger gehört nicht zum vereinbarten Rechnungskunden.'))
        raise ValidationError(_('Nachtragsabrechnung gesperrt: Der Rechnungsempfänger gehört nicht zum vereinbarten Rechnungskunden.'))


def _check_original_purchase_ntg_billing(order, pending):
    """Keep the contractual quantity/net ceiling after a review is resolved."""
    direct = order.env['stock.picking'].sudo().search_count([
        ('sab_dispatch_order_id', '=', order.id), ('sab_direct_dispatch', '=', True),
        ('state', '!=', 'cancel'), ('return_id', '=', False)], limit=1)
    if direct:
        # Keep genuine advances separate. A regular sale invoice must not sidestep
        # the delivery / proposal checks by omitting the protected picking link.
        for move in pending:
            lines = move.invoice_line_ids.sale_line_ids.filtered(
                lambda line: line.order_id == order and not line.is_downpayment and not line.display_type)
            if lines and move.sab_invoice_cabinet_picking_id.sab_dispatch_order_id != order:
                raise ValidationError(_('Bei Direktlieferungen bitte am bestätigten Lieferschein den Rechnungsvorschlag öffnen.'))
    elif not any(review.sab_purchase_ntg_review for review in order.sab_purchase_ntg_review_ids):
        return
    # Closing permission is not permission to charge the original twice.
    # The existing validator also checks exact invoice-line links and units.
    closes = _closes_original_quantities(order.order_line, pending)
    if closes and _pending_purchase_ntg(order):
        # A checked delivery may exhaust the base order. Never let a manual
        # invoice use this route or let it bypass an open or stale decision.
        from .sab_purchase_ntg_overview import _review_overview_status
        if (_is_authorized_delivery_booking(pending)
                and pending.sab_invoice_cabinet_picking_id.sab_dispatch_order_id == order
                and all(_review_overview_status(review, order) in ('documented', 'no_bill', 'cancelled')
                        for review in order.sab_purchase_ntg_review_ids)):
            return
        raise ValidationError(_(
            'Schlussrechnung gesperrt: Technische Nachträge sind noch nicht kaufmännisch '
            'geklärt. Bitte zuerst die Nachtragsabrechnung prüfen. Echte Teil- und '
            'Abschlagsrechnungen auf der bisherigen Vertragsgrundlage bleiben möglich.'))


def _acquire_billing_gates(cr, order_ids):
    # Versioned private fence: a bare row lock does not refresh a repeatable-
    # read snapshot. Never write invoice history or contractual order values.
    for order_id in sorted(set(order_ids)):
        cr.execute('''INSERT INTO sab_purchase_ntg_billing_gate
                      (order_snapshot_id, flip) VALUES (%s, TRUE)
                      ON CONFLICT (order_snapshot_id)
                      DO UPDATE SET flip = NOT sab_purchase_ntg_billing_gate.flip''', [order_id])


def _lock_ntg_source_rows(rows):
    if rows:
        rows.env.cr.execute('SELECT id FROM sab_project_bom_line WHERE id IN %s ORDER BY id FOR UPDATE',
                            [tuple(sorted(rows.ids))])
        rows.invalidate_recordset()


class PurchaseNtgBillingGate(models.Model):
    _name = 'sab.purchase.ntg.billing.gate'
    _description = 'SAB-P Nachtragsabrechnung – interne Transaktionssperre'
    _log_access = False

    order_snapshot_id = fields.Integer(required=True, readonly=True)
    flip = fields.Boolean(required=True, readonly=True, default=False)
    _unique_order = models.Constraint('UNIQUE(order_snapshot_id)', 'Abrechnungssperre bereits vorhanden.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Interne Abrechnungssperren sind nicht direkt bearbeitbar.'))

    def write(self, vals):
        raise AccessError(_('Interne Abrechnungssperren sind nicht direkt bearbeitbar.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_billing_gate(self):
        raise AccessError(_('Interne Abrechnungssperren dürfen nicht gelöscht werden.'))


class SaleOrderPurchaseNtgBilling(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_pending_billing = fields.Boolean(
        string='Nachtragsabrechnung offen', compute='_compute_purchase_ntg_pending_billing', compute_sudo=True)
    sab_purchase_ntg_no_bill_reason = fields.Text(string='Begründung Nichtabrechnung', copy=False)
    sab_purchase_ntg_no_bill_at = fields.Datetime(string='Nichtabrechnung entschieden am', readonly=True, copy=False)
    sab_purchase_ntg_no_bill_by_id = fields.Many2one('res.users', string='Entschieden durch', readonly=True, copy=False, ondelete='restrict')
    sab_purchase_ntg_no_bill_snapshot = fields.Json(string='Entschiedener Materialstand', readonly=True, copy=False)
    sab_purchase_ntg_no_bill_proposal = fields.Json(
        string='Geprüfter Materialstand für erste Nichtabrechnung', readonly=True, copy=False)
    sab_purchase_ntg_no_bill_current = fields.Boolean(string='Nichtabrechnung entschieden',
        compute='_compute_purchase_ntg_no_bill_current', compute_sudo=True)
    sab_purchase_ntg_no_bill_reassessment_reason = fields.Text(
        string='Begründung der erneuten Nichtabrechnung', copy=False)
    sab_purchase_ntg_no_bill_reassessment_proposal = fields.Json(
        string='Geprüfter Materialstand für erneute Entscheidung', readonly=True, copy=False)
    sab_purchase_ntg_no_bill_reassessments = fields.Json(
        string='Erneute Nichtabrechnungsentscheidungen', readonly=True, copy=False)
    sab_purchase_ntg_no_bill_reassessment_log = fields.Text(
        string='Verlauf erneuter Entscheidungen', compute='_compute_purchase_ntg_no_bill_reassessment_log')

    @api.depends('sab_purchase_ntg_no_bill_reassessments')
    def _compute_purchase_ntg_no_bill_reassessment_log(self):
        for review in self:
            try:
                review.sab_purchase_ntg_no_bill_reassessment_log = describe_no_bill_reassessments(
                    review.sab_purchase_ntg_no_bill_reassessments)
            except ValueError:
                review.sab_purchase_ntg_no_bill_reassessment_log = _('Entscheidungsverlauf prüfen.')

    @api.depends(*_DECISION_DEPENDS, 'sab_purchase_ntg_source_ids',
                 *('sab_purchase_ntg_source_ids.' + key for key in _SOURCE_DEPENDS))
    def _compute_purchase_ntg_no_bill_current(self):
        for review in self:
            review.sab_purchase_ntg_no_bill_current = _no_bill_current(review)

    @api.depends('sab_purchase_ntg_review_ids',
                 *('sab_purchase_ntg_review_ids.' + key for key in _DECISION_DEPENDS),
                 'sab_purchase_ntg_review_ids.sab_purchase_ntg_source_ids',
                 *('sab_purchase_ntg_review_ids.sab_purchase_ntg_source_ids.' + key for key in _SOURCE_DEPENDS))
    def _compute_purchase_ntg_pending_billing(self):
        for order in self:
            order.sab_purchase_ntg_pending_billing = _pending_purchase_ntg(order)

    def _sab_check_no_bill_user(self):
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sales_team.group_sale_manager')):
            raise AccessError(_('Die kaufmännische Entscheidung benötigt Vertriebsleitungsrechte.'))

    @api.model_create_multi
    def create(self, vals_list):
        protected = _NO_BILL_FIELDS | {_NO_BILL_REASON, 'sab_purchase_ntg_no_bill_reassessment_reason'}
        if (any(any(vals.get(key) for key in protected) for vals in vals_list)
                or any(self.env.context.get('default_' + key) for key in protected)):
            raise AccessError(_('Nachtragsentscheidungen können nur an einem vorhandenen technischen Entwurf erfasst werden.'))
        return super().create(vals_list)

    def write(self, vals):
        if not _NO_BILL_WRITE.get():
            if _NO_BILL_FIELDS.intersection(vals):
                raise AccessError(_('Die dokumentierte Nachtragsentscheidung ist festgeschrieben.'))
            if _NO_BILL_REASON in vals:
                self.ensure_one()
                self._sab_check_no_bill_user()
                self.check_access('write')
                if (not self.sab_purchase_ntg_review or self.sab_purchase_ntg_no_bill_at
                        or self.sab_purchase_ntg_approved_at or self.state not in ('draft', 'cancel')):
                    raise ValidationError(_('Die Begründung darf nur vor der Entscheidung am technischen Nachtragsentwurf erfasst werden.'))
                reason = (vals[_NO_BILL_REASON] or '').strip()
                vals = dict(vals, **{_NO_BILL_REASON: reason or False,
                            'sab_purchase_ntg_no_bill_proposal': _first_no_bill_proposal(self.sudo(), reason)})
            if 'sab_purchase_ntg_no_bill_reassessment_reason' in vals:
                self.ensure_one()
                self._sab_check_no_bill_user()
                self.check_access('write')
                if (not self.sab_purchase_ntg_review or self.state != 'cancel'
                        or not self.sab_purchase_ntg_no_bill_at or self.sab_purchase_ntg_approved_at
                        or _no_bill_current(self.sudo())):
                    raise ValidationError(_('Eine erneute Entscheidung ist nur für einen abweichenden, bereits entschiedenen Nachtragsstand möglich.'))
                reason = (vals['sab_purchase_ntg_no_bill_reassessment_reason'] or '').strip()
                if reason and not nonbilling_scope_aligned(self.sudo()):
                    raise ValidationError(_('Die erneute Entscheidung benötigt eindeutig zugeordnetes, aktives Zusatzmaterial mit übereinstimmender Einzelstückliste.'))
                vals = dict(vals, sab_purchase_ntg_no_bill_reassessment_reason=reason or False,
                            sab_purchase_ntg_no_bill_reassessment_proposal=(
                                _purchase_ntg_source_snapshot(self.sudo()) if reason else False))
        return super().write(vals)

    def action_sab_purchase_ntg_no_bill(self):
        """Explicit first non-billing decision, not a customer order/release."""
        return self._sab_decide_purchase_ntg_no_bill(reassess=False)

    def action_sab_purchase_ntg_reassess_no_bill(self):
        """Append a distinct decision for a changed, explicitly reviewed scope."""
        return self._sab_decide_purchase_ntg_no_bill(reassess=True)

    def _sab_decide_purchase_ntg_no_bill(self, *, reassess):
        self.ensure_one()
        self._sab_check_no_bill_user()
        self.check_access('write')
        origin = self.sab_revision_of_id
        origin.check_access('read')
        with self.env.cr.savepoint():
            self.env.flush_all()
            (origin | self)._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, origin.ids)
            self.env.invalidate_all(flush=False)
            if (not self.sab_purchase_ntg_review or self.sab_revision_of_id != origin
                    or not origin or origin.state not in ('sale', 'done')
                    or origin.sab_offer_release_state != 'released' or not origin.sab_project_id
                    or self.state not in ('draft', 'cancel') or self.sab_offer_release_state != 'draft'
                    or self.sab_purchase_ntg_approved_at
                    or self.company_id != origin.company_id or self.company_id != self.env.company
                    or self.sab_project_id != origin.sab_project_id or self.partner_id != origin.partner_id
                    or self.currency_id != origin.currency_id or self.sab_bom_ids or self.invoice_ids):
                raise ValidationError(_('Nur ein eindeutig zugeordneter technischer Nachtragsentwurf kann kaufmännisch entschieden werden.'))
            rows = self.sudo().sab_purchase_ntg_source_ids | self.sudo().sab_calculation_line_ids.sab_increase_material_id
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            if not nonbilling_scope_aligned(self.sudo()):
                raise ValidationError(_('Die Entscheidung benötigt eindeutig zugeordnetes, aktives Zusatzmaterial mit übereinstimmender Einzelstückliste.'))
            if self.sab_purchase_ntg_no_bill_at:
                if _no_bill_current(self.sudo()):
                    return True
                if not reassess:
                    raise ValidationError(_('Der entschiedene Materialstand wurde verändert. Eine neue dokumentierte Klärung ist erforderlich.'))
                if (self.state != 'cancel' or not self.sab_purchase_ntg_no_bill_by_id
                        or not (self.sab_purchase_ntg_no_bill_reason or '').strip()):
                    raise ValidationError(_('Der ursprüngliche Nachtragsentscheidungsstand ist unvollständig.'))
                reason = (self.sab_purchase_ntg_no_bill_reassessment_reason or '').strip()
                snapshot = _purchase_ntg_source_snapshot(self.sudo())
                if not reason:
                    raise ValidationError(_('Bitte die erneute Nichtabrechnung begründen.'))
                if self.sab_purchase_ntg_no_bill_reassessment_proposal != snapshot:
                    raise ValidationError(_('Der Materialstand hat sich seit Erfassung der Begründung geändert. Bitte erneut prüfen und die Begründung speichern.'))
                try:
                    history = append_no_bill_reassessment(
                        self.sab_purchase_ntg_no_bill_snapshot, self.sab_purchase_ntg_no_bill_reassessments,
                        snapshot, reason, self.env.user.id, self.env.user.display_name,
                        fields.Datetime.to_string(fields.Datetime.now()))
                except ValueError as error:
                    raise ValidationError(str(error)) from error
                token = _NO_BILL_WRITE.set(True)
                try:
                    self.write({'sab_purchase_ntg_no_bill_reassessments': history,
                                'sab_purchase_ntg_no_bill_reassessment_reason': False,
                                'sab_purchase_ntg_no_bill_reassessment_proposal': False})
                finally:
                    _NO_BILL_WRITE.reset(token)
                return True
            if reassess:
                raise ValidationError(_('Eine erneute Entscheidung benötigt eine bereits dokumentierte Nichtabrechnung.'))
            reason = (self.sab_purchase_ntg_no_bill_reason or '').strip()
            if not reason:
                raise ValidationError(_('Bitte die Entscheidung, den Nachtrag nicht abzurechnen, begründen.'))
            snapshot = _require_first_no_bill_proposal(self.sudo(), reason)
            token = _NO_BILL_WRITE.set(True)
            try:
                self.write({'state': 'cancel', _NO_BILL_REASON: reason,
                            'sab_purchase_ntg_no_bill_snapshot': snapshot,
                            'sab_purchase_ntg_no_bill_proposal': False,
                            'sab_purchase_ntg_no_bill_at': fields.Datetime.now(),
                            'sab_purchase_ntg_no_bill_by_id': self.env.user.id})
            finally:
                _NO_BILL_WRITE.reset(token)
        return True


class SaleAdvancePaymentPurchaseNtg(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    sab_purchase_ntg_review_blocked = fields.Boolean(compute='_compute_purchase_ntg_warnings')
    sab_purchase_ntg_pending_warning = fields.Boolean(compute='_compute_purchase_ntg_warnings')

    @api.depends('sale_order_ids', 'sale_order_ids.sab_purchase_ntg_review',
                 'sale_order_ids.sab_purchase_ntg_pending_billing')
    def _compute_purchase_ntg_warnings(self):
        for wizard in self:
            blocked, pending = invoice_warnings(wizard.sale_order_ids)
            wizard.sab_purchase_ntg_review_blocked = blocked
            wizard.sab_purchase_ntg_pending_warning = pending

    def action_sab_check_purchase_ntg(self):
        """Open the relevant sales records without creating invoice lines."""
        self.ensure_one()
        self.check_access('read')
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sales_team.group_sale_salesman')):
            raise AccessError(_('Die Nachtragsprüfung benötigt Vertriebsrechte.'))
        orders = self.sale_order_ids
        orders.check_access('read')
        # A copied review can only lead back to its own contractual origin.
        # For a normal order, show the full set of unresolved reviews, never
        # silently choose only the latest revision of a multi-order selection.
        blocked = orders.filtered('sab_purchase_ntg_review')
        origins = blocked.sab_revision_of_id
        origins.check_access('read')
        pending = (orders - blocked).filtered('sab_purchase_ntg_pending_billing')
        targets = origins
        if pending:
            reviews = self.env['sale.order'].search([
                ('sab_revision_of_id', 'in', pending.ids), ('sab_purchase_ntg_review', '=', True),
                ('company_id', 'in', self.env.companies.ids),
            ]).filtered(lambda review: review.sab_purchase_ntg_overview_status
                        in ('open', 'documented', 'stale'))
            targets |= reviews
        if not targets:
            raise ValidationError(_('Keine zugänglichen Nachträge zur Prüfung. Bitte die Auftragsauswahl aktualisieren.'))
        targets.check_access('read')
        action = {'type': 'ir.actions.act_window', 'name': _('Nachtragsprüfung'),
                  'res_model': 'sale.order', 'view_mode': 'list,form', 'target': 'current',
                  'domain': [('id', 'in', targets.ids)], 'context': {'create': False}}
        if len(targets) == 1:
            action.update(view_mode='form', res_id=targets.id)
        return action

    def _create_invoices(self, sale_orders):
        # The native percentage/fixed advance branch bypasses sale.order's
        # _create_invoices. Guard before it can create down-payment lines.
        sale_orders._sab_require_purchase_ntg_review_complete()
        sale_orders._sab_check_offer_header_billing_total()
        if self.advance_payment_method in ('fixed', 'percentage') and any(
                order.sab_project_id and order.sab_offer_release_state == 'released' for order in sale_orders):
            self._check_amount_is_positive()
            # Creation of the technical section, derived rows and invoice is
            # atomic even when a server-side caller catches an exception.
            with self.env.cr.savepoint():
                return super()._create_invoices(sale_orders)
        return super()._create_invoices(sale_orders)


class AccountMovePurchaseNtgBilling(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        today = fields.Date.context_today(self)
        due = self.filtered(lambda move: move.state == 'draft'
                            and move.move_type in ('out_invoice', 'out_refund')
                            and (not soft or move.date <= today))
        if due:
            due.check_access('write')
            self.env.flush_all()
            pending = due.filtered(lambda move: move.move_type == 'out_invoice').sudo()
            refunds = due.filtered(lambda move: move.move_type == 'out_refund').sudo()
            # Accountants need not have sales ACLs. Read only the order links
            # of the moves they can post; no new sales access is granted.
            invoice_orders = pending.invoice_line_ids.sale_line_ids.order_id.filtered('sab_project_id')
            # A review may be created concurrently. Do not decide whether
            # a linked credit needs the billing fence before acquiring it.
            refund_orders = refunds.invoice_line_ids.sale_line_ids.order_id.filtered('sab_project_id')
            authorized = pending.filtered(_is_authorized_final_booking)
            final_origin = self.env['sale.order'].sudo().browse()
            final_reviews = final_origin
            if authorized:
                if len(pending) != 1 or refunds or len(due) != 1:
                    raise ValidationError(_('Schlussrechnung: Nur den einzeln geprüften Beleg buchen.'))
                separate = authorized.sab_purchase_ntg_draft_review_id
                final_origin = authorized.sab_purchase_ntg_final_origin_id or separate.sab_revision_of_id
                final_reviews = invoice_orders.filtered(lambda order:
                    order.sab_purchase_ntg_review and order.sab_revision_of_id == final_origin)
                if (not final_origin or not invoice_orders
                        or invoice_orders - (final_origin | final_reviews)
                        or (separate and invoice_orders != separate)):
                    raise ValidationError(_('Nachtragsabrechnung: Unzulässiger Vertragsumfang bei der Buchung.'))
            elif _is_authorized_delivery_booking(pending):
                # The delivery action checked every NTG row against the current
                # approved delta and its open balance. The base order still
                # passes through all quantity, value and closure guards below.
                from .sab_purchase_ntg_overview import _review_overview_status
                source = pending.sab_invoice_cabinet_picking_id.sab_dispatch_order_id
                final_reviews = invoice_orders.filtered(lambda order:
                    order.sab_purchase_ntg_review and order.sab_revision_of_id == source)
                if (len(due) != 1 or not source or source not in invoice_orders
                        or invoice_orders - (source | final_reviews)
                        or any(_review_overview_status(review, source) != 'documented' for review in final_reviews)):
                    raise ValidationError(_('Lieferscheinrechnung: Nachtragsfreigabe oder Auftragszuordnung prüfen.'))
            orders = invoice_orders | refund_orders | final_origin
            if orders:
                # Keep the fence, all checks and native posting atomic even
                # if a server-side caller catches a posting exception.
                with self.env.cr.savepoint():
                    orders._sab_lock_bom_order()
                    _acquire_billing_gates(self.env.cr, orders.ids)
                    self.env.invalidate_all(flush=False)
                    invoice_orders._sab_check_offer_header_billing_total()
                    rows = orders.sab_purchase_ntg_review_ids.sab_purchase_ntg_source_ids | orders.sab_purchase_ntg_review_ids.sab_calculation_line_ids.sab_increase_material_id
                    _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
                    # Check the whole document, including advances which have no
                    # positive contractual sale-line quantity. Valid corrections
                    # remain corrections, not final invoices.
                    for move in pending | refunds:
                        for order in move.invoice_line_ids.sale_line_ids.order_id & orders:
                            _check_purchase_ntg_document_identity(order, move)
                    for order in refund_orders:
                        if order.sab_purchase_ntg_review and order.invoice_ids.filtered(lambda move:
                                move.state == 'posted' and move.sab_purchase_ntg_draft_review_id == order):
                            if (len(due) != 1 or not (
                                    (_is_authorized_separate_ntg_correction(refunds)
                                     and refunds.sab_purchase_ntg_correction_of_id.sab_purchase_ntg_draft_review_id == order)
                                    or _is_authorized_final_ntg_correction(refunds, order))):
                                raise ValidationError(_('Separate Nachtragsrechnung: Nur die geprüfte vollständige Berichtigung ist zulässig.'))
                        _check_original_purchase_ntg_refunds(order, refunds)
                    # The normal review and closure guards remain active for
                    # every other invoice, including unmarked technical drafts.
                    (invoice_orders - final_reviews)._sab_require_purchase_ntg_review_complete()
                    for order in invoice_orders - final_reviews:
                        if order == final_origin:
                            # Full contractual quantity/net ceilings still apply;
                            # the exact final draft has already been revalidated
                            # under the same billing gates by its private action.
                            _closes_original_quantities(order.order_line, pending)
                        else:
                            _check_original_purchase_ntg_billing(order, pending)
                    return super()._post(soft=soft)
        return super()._post(soft=soft)
