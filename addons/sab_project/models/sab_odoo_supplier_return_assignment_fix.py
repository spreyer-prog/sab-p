from odoo import models
from odoo.exceptions import ValidationError

from .sab_direct_receipt_assignment import check_direct_receipt_assignment
from .sab_stock_booking_boundary import completed_move_ids, newly_completed_moves


_ASSIGNMENT_FIELDS = (
    'sab_purchase_requirement_id', 'sab_project_id',
    'sab_procurement_bom_id', 'sab_source_cabinet_bom_id',
)


def _supplier_return(move):
    return move.location_dest_id.usage == 'supplier' or move._is_purchase_return()


def _project_return_assignment(move, *, check_existing=False):
    """For a new project supplier return, prove the exact booked origin."""
    if not _supplier_return(move):
        return None
    source = move.origin_returned_move_id
    line = move.purchase_line_id
    source_line = source.purchase_line_id if source else False
    # Check persisted evidence before the unassigned/free-stock early return.
    # A missing forward link must not turn a tracked project return into free stock.
    candidates = (source_line,) if source_line == line else (source_line, line)
    for candidate in candidates:
        if candidate and (candidate.order_id.sab_is_suite_order or candidate.sab_material_allocation_tracked):
            candidate._sab_check_persisted_material_allocations()
    actual = tuple(move[name] for name in _ASSIGNMENT_FIELDS)
    original = tuple(source[name] for name in _ASSIGNMENT_FIELDS) if source else ()
    if (source_line and getattr(source_line, 'sab_material_allocation_grouped', False) is True
            and not source.sab_purchase_requirement_id):
        # A mixed PO line carries the primary project on the line. The booked
        # movement, however, may be the explicitly unassigned stock portion.
        if (any(actual) or any(original) or source.state != 'done'
                or source.origin_returned_move_id or source.location_id.usage != 'supplier'
                or source.location_dest_id != move.location_id
                or source.company_id != move.company_id or source.product_id != move.product_id
                or (line and line != source_line)):
            raise ValidationError('Lagerzusatz: widersprüchliche Retourenherkunft der Sammelposition.')
        try:
            check_direct_receipt_assignment(source)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return None
    if not (any(actual) or any(original)
            or (line and line.sab_purchase_requirement_id)
            or (source_line and source_line.sab_purchase_requirement_id)):
        return None  # ordinary purchase or explicitly free stock
    error = 'Retourenzuordnung nicht eindeutig. Bitte ursprünglichen Wareneingang und Materialzuordnung prüfen.'
    if (not source or not source_line or source.state != 'done'
            or source.origin_returned_move_id or source.location_id.usage != 'supplier'
            or source.location_dest_id != move.location_id
            or source.company_id != move.company_id or source.product_id != move.product_id
            or (line and line != source_line) or not source.sab_purchase_requirement_id):
        raise ValidationError(error)
    try:
        check_direct_receipt_assignment(source)
    except ValueError as exc:
        raise ValidationError(error) from exc
    if check_existing and actual != original:
        raise ValidationError(error)
    # Validate the original ledger split before a new tracked return reaches
    # native booking (and again in the ledger bridge). Legacy rows stay legacy.
    if source_line.sab_material_allocation_tracked:
        if not source.picking_id:
            raise ValidationError(error)
        source.picking_id._sab_return_receipt_project_share(
            source, source.sab_purchase_requirement_id)
    return {name: value.id if value else False
            for name, value in zip(_ASSIGNMENT_FIELDS, original)}


def _bind_missing_direct_return_line(picking, move, project_values):
    """Bind only a new direct supplier return to its already verified source."""
    if move.purchase_line_id or not _supplier_return(move):
        return
    source = move.origin_returned_move_id
    line = source.purchase_line_id if source else False
    if not line:
        return
    if project_values is None:
        if not (line.sab_free_stock_article_id or (
                getattr(line, 'sab_material_allocation_grouped', False) is True
                and line._sab_material_stock_article())):
            return  # ordinary Odoo return: preserve its native behavior
        if picking._sab_free_stock_purchase_line(move) != line:
            raise ValidationError('Lagerzusatz: Retouren-Bestellposition nicht eindeutig.')
        picking._sab_validate_free_stock_move(move, line)
    if move.state in ('done', 'cancel'):
        raise ValidationError('Retourenzuordnung darf nur an einem neuen offenen Vorgang gesetzt werden.')
    # Odoo purchase_stock otherwise matches the first PO line for the same
    # product. Use the proven origin before that native booking hook runs.
    move.check_access('write')
    move.write({'purchase_line_id': line.id})


class StockReturnPickingSabSupplierReturnAssignment(models.TransientModel):
    _inherit = "stock.return.picking"

    def action_create_returns(self):
        # Native creation and all source checks form one operation.
        with self.env.cr.savepoint():
            result = super().action_create_returns()
            return_picking_id = result.get("res_id") if isinstance(result, dict) else False
            if not return_picking_id:
                return result

            return_picking = self.env["stock.picking"].browse(return_picking_id).exists()
            for move in return_picking.move_ids:
                if _supplier_return(move):
                    values = _project_return_assignment(move)
                    if values is not None:
                        if move.state in ('done', 'cancel'):
                            raise ValidationError('Retourenzuordnung darf nur an einem neuen offenen Vorgang gesetzt werden.')
                        move.check_access('write')
                        move.sudo().write(values)
                    continue
                # Retain the existing assignment behavior for other native returns.
                source_move = move.origin_returned_move_id
                if (source_move and source_move.purchase_line_id.sab_material_allocation_grouped
                        and not source_move.sab_purchase_requirement_id):
                    # Do not silently attribute a free-stock return to the
                    # primary project of a mixed commercial line.
                    continue
                requirement = (
                    source_move.sab_purchase_requirement_id
                    or move.purchase_line_id.sab_purchase_requirement_id
                )
                if not requirement:
                    continue

                values = {
                    "sab_purchase_requirement_id": requirement.id,
                    "sab_project_id": requirement.project_id.id or False,
                    "sab_procurement_bom_id": requirement.bom_id.id or False,
                    "sab_source_cabinet_bom_id": (
                        requirement.source_cabinet_bom_id.id or False
                    ),
                }
                move.sudo().write(values)

            return result


class StockPickingSabSupplierReturnFinalize(models.Model):
    _inherit = "stock.picking"

    def _action_done(self):
        previously_done = completed_move_ids(self.move_ids)
        # Recheck at the actual native booking entry, not only in the wizard.
        for picking in self:
            for move in picking.move_ids.filtered(lambda row: row.state not in ('done', 'cancel')):
                values = _project_return_assignment(move, check_existing=True)
                _bind_missing_direct_return_line(picking, move, values)
        result = super()._action_done()

        for picking in self:
            supplier_return_moves = newly_completed_moves(picking.move_ids, previously_done).filtered(
                lambda move: move.sab_purchase_requirement_id
                and (
                    move.location_dest_id.usage == "supplier"
                    or move._is_purchase_return()
                )
            )
            for move in supplier_return_moves:
                picking._sab_bridge_done_purchase_move(move)

        return result
