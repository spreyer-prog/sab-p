from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_round

from .sab_procurement_progress import procurement_progress_percent


def _check_tracked_receipt_move(line, move, sign):
    """Count only movements whose material source belongs to this native line."""
    def mismatch():
        return ValidationError(_("Gebuchte Lagerbewegung hat keine eindeutige persistierte Materialzuordnung."))

    requirement = line.sab_purchase_requirement_id
    if getattr(line, 'sab_material_allocation_grouped', False) is True:
        requirement = move.sab_purchase_requirement_id
        if requirement:
            if requirement not in line._sab_material_requirements():
                raise mismatch()
        elif not line._sab_material_stock_article():
            raise mismatch()

    def check_assignment(record):
        if record.company_id != line.order_id.company_id or record.product_id != line.product_id:
            raise mismatch()
        actual = (record.sab_purchase_requirement_id, record.sab_project_id,
                  record.sab_procurement_bom_id, record.sab_source_cabinet_bom_id)
        if requirement:
            if actual != (requirement, requirement.project_id, requirement.bom_id,
                          requirement.source_cabinet_bom_id):
                raise mismatch()
        elif any(actual):
            raise mismatch()

    check_assignment(move)
    if ((sign >= 0 and move.purchase_line_id != line)
            or (move.purchase_line_id and move.purchase_line_id != line)):
        raise mismatch()
    if sign < 0 and not move.origin_returned_move_id:
        raise mismatch()

    # A counted receipt can itself be the return of a supplier return.
    # Validate its entire provenance, not only the current movement. A
    # return without a direct PO link is allowed only if its chain proves
    # the same originating purchase line. Never repair historical links.
    seen = {move.id}
    root = move
    while root.origin_returned_move_id:
        origin = root.origin_returned_move_id
        if (origin.id in seen or origin.state != "done"
                or (origin.purchase_line_id and origin.purchase_line_id != line)):
            raise mismatch()
        check_assignment(origin)
        seen.add(origin.id)
        root = origin
    if root.purchase_line_id != line or root._is_purchase_return():
        raise mismatch()


def _native_line_quantities_in_uom(line, target, check_unit, *, round_quantity=True, force_moves=False,
                                   allocation=None):
    """Use native receipt semantics, converting completed moves directly."""
    check_unit(line.product_uom_id)
    check_unit(line.product_id.uom_id)
    ordered = line.product_uom_id._compute_quantity(
        (allocation.quantity if allocation else line.product_qty) or 0.0,
        target, rounding_method="HALF-UP", round=round_quantity,
    )
    # The operational entry needs an independent stock history check even
    # when the purchase and stock units are identical.
    tracked = getattr(line, "sab_material_allocation_tracked", False) is True
    if tracked:
        line._sab_check_persisted_material_allocations()
    if allocation and line.qty_received_method != "stock_moves":
        raise ValidationError("Gebündelte Position benötigt eine eindeutige Lagerhistorie.")
    if (line.qty_received_method != "stock_moves"
            or (not tracked and not force_moves and round_quantity and line.product_uom_id == target)):
        received = line.product_uom_id._compute_quantity(
            line.qty_received or 0.0, target, rounding_method="HALF-UP", round=round_quantity,
        )
        return ordered, received

    received = 0.0
    for move in line.with_context(accrual_entry_date=False)._get_po_line_moves():
        if move.state != "done":
            continue
        origin = move.origin_returned_move_id
        if move._is_purchase_return():
            if origin and not move.to_refund:
                continue
            sign = -1
        elif origin and origin._is_dropshipped() and not move._is_dropshipped_returned():
            continue
        elif (origin and origin._is_purchase_return() and not move.to_refund
              or not move._should_count_for_quantity_received()):
            continue
        else:
            sign = 1
        if move.product_id != line.product_id:
            raise ValidationError("Lagerbewegung gehört zu einem anderen Artikel.")
        if tracked:
            _check_tracked_receipt_move(line, move, sign)
        if allocation and move.sab_purchase_requirement_id != allocation.requirement_id:
            continue
        check_unit(move.product_uom)
        if not isfinite(move.quantity) or move.quantity < 0:
            raise ValidationError("Ungültige gebuchte Bewegungsmenge.")
        converted = float(move.product_uom._compute_quantity(
            move.quantity, target, rounding_method="HALF-UP", round=round_quantity,
        ))
        if not isfinite(converted) or converted < 0:
            raise ValidationError("Ungültige umgerechnete Bewegungsmenge.")
        received += sign * converted
        if not isfinite(received):
            raise ValidationError("Ungültige kumulierte Empfangsmenge.")
    return ordered, received


def _entry_stock_quantities(line):
    """Use the product unit and native completed moves, not rounded pack counts."""
    target = line.product_id.uom_id
    purchase_uom = line.product_uom_id
    if not target or not purchase_uom or line.qty_received_method != 'stock_moves':
        raise ValidationError('Bestell- und Empfangsmengen sind nicht eindeutig.')
    ordered, received = _native_line_quantities_in_uom(
        line, target, lambda unit: _check_entry_unit(unit, target), round_quantity=False,
    )
    # Round once after summing, never back-convert rounded package displays.
    ordered = _entry_rounded_quantity(ordered, target)
    received = _entry_rounded_quantity(received, target)
    if not isfinite(line.qty_received):
        raise ValidationError('Ungültige gebuchte Menge.')
    # Native Odoo rounds each individual move in the purchase unit.
    # Rounding the aggregate stock quantity can differ after multiple partial receipts.
    _native_ordered, reported = _native_line_quantities_in_uom(
        line, purchase_uom, lambda unit: _check_entry_unit(unit, target),
        round_quantity=True, force_moves=True,
    )
    if purchase_uom.compare(reported, line.qty_received) != 0:
        raise ValidationError('Bestell- und Lagerhistorie stimmen nicht überein.')
    if received < 0 or ordered < 0:
        raise ValidationError('Bestell- und Empfangsmengen sind nicht eindeutig.')
    return target, ordered, received


def _check_entry_unit(source, target):
    if (not source or not target or not isfinite(source.factor) or not isfinite(target.factor)
            or source.factor <= 0 or target.factor <= 0
            or not isfinite(source.rounding) or source.rounding <= 0
            or not isfinite(target.rounding) or target.rounding <= 0
            or (source != target and not source._has_common_reference(target))):
        raise ValidationError('Nicht kompatible Mengeneinheit: bitte nativen Wareneingang prüfen.')


def _entry_rounded_quantity(quantity, target):
    if not isfinite(quantity):
        raise ValidationError('Ungültige Liefermenge.')
    rounded = float_round(quantity, precision_rounding=target.rounding)
    if abs(quantity - rounded) > max(1e-9, abs(quantity) * 1e-12):
        raise ValidationError('Die Menge ist in der Lagereinheit nicht eindeutig darstellbar.')
    return rounded


def _native_requirement_quantities(requirement, line, *, round_quantity=True):
    """Commercial purchase progress in the requirement unit, not stock balance."""
    if line.product_id != requirement.odoo_product_id:
        raise ValidationError(_("Die Bestellposition gehört nicht zum Artikel des Materialbedarfs."))
    target = requirement._sab_check_stock_uoms(line.product_uom_id, line.product_id.uom_id)
    if getattr(line, 'sab_material_allocation_grouped', False) is True:
        allocation = line._sab_allocation_rows().filtered(lambda row: row.requirement_id == requirement)
        if len(allocation) != 1 or requirement.odoo_purchase_line_id != line:
            raise ValidationError(_("Die Bestellposition hat keine eindeutige Materialzuordnung."))
        return _native_line_quantities_in_uom(
            line, target, requirement._sab_check_stock_uoms,
            round_quantity=round_quantity, allocation=allocation,
        )
    return _native_line_quantities_in_uom(
        line, target, requirement._sab_check_stock_uoms, round_quantity=round_quantity,
    )


def _verified_native_requirement_quantities(requirement, line, *, round_quantity=True):
    """Commercial quantities only for a reciprocal, valid material link."""
    if (line.display_type or not line.product_id
            or (line.sab_purchase_requirement_id != requirement
                and getattr(line, 'sab_material_allocation_grouped', False) is not True)):
        raise ValidationError(_("Die Bestellposition hat keine eindeutige Materialzuordnung."))
    ordered, received = _native_requirement_quantities(requirement, line, round_quantity=round_quantity)
    if not isfinite(ordered) or ordered < 0 or not isfinite(received):
        raise ValidationError(_("Die Bestellposition hat ungültige Bestell- oder Empfangsmengen."))
    return ordered, received


def _reconciled_native_requirement_quantities(requirement, line, *, round_quantity=True):
    """Use the same reconciled stock history as the operational receipt entry."""
    if (line.display_type or not line.product_id
            or (line.sab_purchase_requirement_id != requirement
                and getattr(line, 'sab_material_allocation_grouped', False) is not True)):
        raise ValidationError(_("Die Bestellposition hat keine eindeutige Materialzuordnung."))
    if not all(isfinite(qty) and qty >= 0 for qty in (line.product_qty, line.qty_received)):
        raise ValidationError(_("Die Bestellposition hat ungültige Bestell- oder Empfangsmengen."))
    if line.qty_received_method == 'stock_moves':
        if line.product_id != requirement.odoo_product_id:
            raise ValidationError(_("Die Bestellposition gehört nicht zum Artikel des Materialbedarfs."))
        target = requirement._sab_check_stock_uoms(line.product_uom_id, line.product_id.uom_id)
        try:
            stock_unit, ordered_stock, received_stock = _entry_stock_quantities(line)
        except AccessError as error:
            raise ValidationError(_("Die Lagerhistorie ist für diese Anzeige nicht vollständig einsehbar.")) from error
        _check_entry_unit(stock_unit, target)
        if getattr(line, 'sab_material_allocation_grouped', False) is True:
            ordered_stock, received_stock = _native_requirement_quantities(
                requirement, line, round_quantity=False)
            stock_unit = target
        ordered, received = (stock_unit._compute_quantity(
            amount, target, rounding_method="HALF-UP", round=False,
        ) for amount in (ordered_stock, received_stock))
        if round_quantity:
            ordered = _entry_rounded_quantity(ordered, target)
            received = _entry_rounded_quantity(received, target)
    else:
        ordered, received = _native_requirement_quantities(requirement, line, round_quantity=round_quantity)
    if not isfinite(ordered) or ordered < 0 or not isfinite(received) or received < 0:
        raise ValidationError(_("Die Bestellposition hat ungültige Bestell- oder Empfangsmengen."))
    return ordered, received


def _native_requirement_receipt_status(requirement, line, *, reconcile_history=False):
    """Determine receipt status from unrounded quantities in the requirement unit."""
    quantities = _reconciled_native_requirement_quantities if reconcile_history else _verified_native_requirement_quantities
    ordered, received = quantities(requirement, line, round_quantity=False)
    if ordered > 1e-9 and received >= ordered - 1e-9:
        return 'received'
    if received > 1e-9:
        return 'partial_received'
    return 'ordered'


def _native_requirement_display_receipt_status(requirement, line):
    """Do not claim delivery on an invalid link; preserve the separate issue indicator."""
    try:
        requirement._sab_check_bom_source()
        line._sab_check_current_material_identity()
        return _native_requirement_receipt_status(requirement, line, reconcile_history=True)
    except ValidationError:
        return 'ordered'


def _readable_native_purchase_order(line):
    """Return the native order only when both records are readable; never sudo."""
    if not line:
        return False
    try:
        line.check_access('read')
        order = line.order_id
        order.check_access('read')
    except AccessError:
        return False
    return order


def _project_native_purchase_progress(requirement, line, required):
    """Invalid or unreadable links contribute no commercial progress."""
    order = _readable_native_purchase_order(line)
    if not order:
        return 0.0, 0.0, _("Die Bestellposition ist für diese Anzeige nicht vollständig einsehbar.")
    try:
        requirement._sab_check_bom_source()
        line._sab_check_current_material_identity()
        ordered, received = _reconciled_native_requirement_quantities(requirement, line)
        state = order.state
        if (state == 'purchase' and order.sab_is_suite_order
                and (order.sab_order_dispatch_state != 'sent' or not order.sab_order_sent_at)):
            state = 'preparing'
    except AccessError:
        return 0.0, 0.0, _("Die Bestellposition ist für diese Anzeige nicht vollständig einsehbar.")
    except ValidationError as error:
        return 0.0, 0.0, str(error)
    received = max(received, 0.0)
    return (max(ordered - received, 0.0) if state == 'purchase' else 0.0,
            min(received, required), False)


class ProjectProjectSabOdooProcurementStatus(models.Model):
    _inherit = "project.project"

    sab_native_purchase_issue_count = fields.Integer(
        string="Bestellprüfung / Sicht eingeschränkt",
        help="Anzahl der Materialpositionen mit unklarem oder für die aktuelle Rolle "
             "nicht vollständig einsehbarem aktivem Bestellbezug. "
             "Nicht als gesicherte Beschaffung gezählt; Lagerbestand bleibt unverändert.",
        compute="_compute_procurement_overview",
    )

    @api.depends(
        "sab_bom_ids.bom_scope",
        "sab_bom_ids.state",
        "sab_bom_ids.purchase_release_state",
        "sab_purchase_requirement_ids.bom_id",
        "sab_purchase_requirement_ids.bom_line_id.bom_id",
        "sab_purchase_requirement_ids.bom_id.bom_scope",
        "sab_purchase_requirement_ids.bom_id.state",
        "sab_purchase_requirement_ids.order_id",
        "sab_purchase_requirement_ids.quantity",
        "sab_purchase_requirement_ids.unit_purchase_price",
        "sab_purchase_requirement_ids.project_reserved_quantity",
        "sab_purchase_requirement_ids.commissioned_quantity",
        "sab_purchase_requirement_ids.state",
        "sab_purchase_requirement_ids.unit",
        "sab_purchase_requirement_ids.optional",
        "sab_purchase_requirement_ids.odoo_product_id",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.product_id",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.sab_purchase_requirement_id",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.display_type",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.product_uom_id",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.product_uom_id.factor",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.qty_received_method",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.state",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.quantity",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.product_uom",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.product_uom.factor",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.to_refund",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.origin_returned_move_id",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.location_id.usage",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.move_ids.location_dest_id.usage",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.product_qty",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.qty_received",
        "sab_purchase_requirement_ids.odoo_purchase_line_id.qty_invoiced",
        "sab_purchase_requirement_ids.odoo_purchase_order_id.state",
        "sab_purchase_requirement_ids.odoo_purchase_order_id.sab_order_dispatch_state",
        "sab_purchase_requirement_ids.odoo_purchase_order_id.sab_order_sent_at",
        "sab_purchase_requirement_ids.purchase_order_line_id.quantity_ordered",
        "sab_purchase_requirement_ids.purchase_order_line_id.quantity_received",
        "sab_purchase_requirement_ids.purchase_order_id.state",
    )
    @api.depends_context('uid', 'company')
    def _compute_procurement_overview(self):
        super()._compute_procurement_overview()
        for project in self:
            requirements = project._sab_current_procurement_requirements()

            required_quantity = 0.0
            available_quantity = 0.0
            ordered_quantity = 0.0
            received_quantity = 0.0
            required_value = 0.0
            available_value = 0.0
            procured_value = 0.0
            received_value = 0.0
            available_ratios = []
            procured_ratios = []
            all_priced = True
            native_issue_count = 0

            standard_orders = self.env["purchase.order"]
            legacy_orders = self.env["sab.purchase.order"]

            for requirement in requirements:
                required = max(requirement.quantity or 0.0, 0.0)
                if required <= 0:
                    continue
                price = max(requirement.unit_purchase_price or 0.0, 0.0)
                commissioned = max(
                    getattr(requirement, "commissioned_quantity", 0.0) or 0.0,
                    0.0,
                )
                physically_available = min(
                    max(requirement.project_reserved_quantity or 0.0, 0.0)
                    + commissioned,
                    required,
                )

                standard_line = requirement.odoo_purchase_line_id
                standard_ordered_open = 0.0
                standard_received = 0.0
                # The stored requirement state is already visible to project roles.
                # Never traverse an unreadable purchase line just to decide whether
                # the project overview should report a restricted quantity.
                standard_order = _readable_native_purchase_order(standard_line)
                active_standard = standard_line and (
                    standard_order.state if standard_order else requirement.odoo_purchase_state
                ) != "cancel"
                if active_standard:
                    standard_ordered_open, standard_received, issue = (
                        _project_native_purchase_progress(requirement, standard_line, required)
                    )
                    if issue:
                        native_issue_count += 1
                    else:
                        standard_orders |= standard_order

                legacy_line = requirement.purchase_order_line_id
                legacy_ordered_open = 0.0
                legacy_received = 0.0
                if legacy_line and legacy_line.order_id.state != "cancel":
                    legacy_orders |= legacy_line.order_id
                    legacy_received = min(
                        max(legacy_line.quantity_received or 0.0, 0.0),
                        required,
                    )
                    if legacy_line.order_id.state in (
                        "approved",
                        "sent",
                        "partial",
                        "done",
                    ):
                        legacy_ordered_open = max(
                            legacy_line.quantity_remaining or 0.0,
                            0.0,
                        )

                ordered_open = (
                    standard_ordered_open
                    if active_standard
                    else legacy_ordered_open
                )
                received = standard_received if active_standard else legacy_received
                procured = min(physically_available + ordered_open, required)

                required_quantity += required
                available_quantity += physically_available
                ordered_quantity += min(ordered_open, required)
                received_quantity += received

                line_value = required * price
                available_ratio = physically_available / required
                procured_ratio = procured / required
                all_priced = all_priced and line_value > 0.0
                required_value += line_value
                available_value += line_value * available_ratio
                procured_value += line_value * procured_ratio
                received_value += received * price
                available_ratios.append(available_ratio)
                procured_ratios.append(procured_ratio)

            available_percent = procurement_progress_percent(
                required_value, available_value, available_ratios, all_priced,
            )
            procured_percent = procurement_progress_percent(
                required_value, procured_value, procured_ratios, all_priced,
            )

            project.sab_native_purchase_issue_count = native_issue_count
            project.sab_material_requirement_count = len(requirements)
            project.sab_material_required_quantity = required_quantity
            project.sab_material_reserved_quantity = available_quantity
            project.sab_material_ordered_quantity = ordered_quantity
            project.sab_material_received_quantity = received_quantity
            project.sab_material_required_value = required_value
            project.sab_material_available_value = available_value
            project.sab_material_procured_value = procured_value
            project.sab_material_received_value = received_value
            project.sab_material_available_percent = min(
                max(available_percent, 0.0),
                100.0,
            )
            project.sab_material_missing_percent = max(
                100.0 - project.sab_material_available_percent,
                0.0,
            ) if available_ratios else 0.0
            project.sab_material_procured_percent = min(
                max(procured_percent, 0.0),
                100.0,
            )
            project.sab_purchase_order_count = (
                project.sab_standard_purchase_order_count or len(legacy_orders)
            )

            released_boms = project.sab_bom_ids.filtered(
                lambda bom: bom.bom_scope in ("procurement", "total")
                and bom.purchase_release_state == "released"
            )
            if requirements and available_percent == 100.0:
                state = "complete"
            elif received_quantity > 1e-9:
                state = "partial"
            elif any(order.state == "purchase" and (not order.sab_is_suite_order or
                     (order.sab_order_dispatch_state == "sent" and order.sab_order_sent_at))
                     for order in standard_orders) or any(
                order.state in ("sent", "partial", "done")
                for order in legacy_orders
            ):
                state = "ordered"
            elif any(
                order.state in ("draft", "sent", "to approve", "purchase")
                for order in standard_orders
            ) or any(
                order.state in ("draft", "to_approve", "approved")
                for order in legacy_orders
            ):
                state = "preparing"
            elif released_boms:
                state = "released"
            else:
                state = "not_started"
            project.sab_procurement_state = state

    def action_view_sab_material_requirements(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sab_project.action_sab_purchase_requirement"
        )
        action.update({
            "name": _("Materialbedarf – %s") % self.display_name,
            "views": [
                (self.env.ref("sab_project.view_sab_purchase_requirement_list").id, "list"),
                (self.env.ref("sab_project.view_sab_purchase_requirement_form").id, "form"),
            ],
            "domain": [
                ("project_id", "=", self.id),
                ("id", "in", self._sab_current_procurement_requirements().ids),
            ],
            "context": {
                "search_default_open": 0,
                "search_default_group_project": 0,
            },
            "target": "current",
        })
        return action

    def action_view_sab_purchase_issues(self):
        """Open precisely the current material rows counted by the warning."""
        self.ensure_one()
        self.check_access("read")
        requirements = self._sab_current_procurement_requirements()
        requirements.check_access("read")
        issue_ids = []
        for requirement in requirements:
            required = max(requirement.quantity or 0.0, 0.0)
            line = requirement.odoo_purchase_line_id
            if required <= 0 or not line:
                continue
            order = _readable_native_purchase_order(line)
            if (order.state if order else requirement.odoo_purchase_state) == "cancel":
                continue
            _ordered, _received, issue = _project_native_purchase_progress(
                requirement, line, required,
            )
            if issue:
                issue_ids.append(requirement.id)
        action = self.action_view_sab_material_requirements()
        action.update({
            "name": _("Bestellzuordnungen prüfen – %s") % self.display_name,
            "domain": [("project_id", "=", self.id), ("id", "in", issue_ids)],
            "context": dict(action.get("context", {}), create=False),
        })
        return action

    def action_view_sab_purchase_orders(self):
        self.ensure_one()
        self.check_access("read")
        if self.sab_standard_purchase_order_ids:
            return self.action_view_sab_standard_purchase_orders()
        return super().action_view_sab_purchase_orders()
