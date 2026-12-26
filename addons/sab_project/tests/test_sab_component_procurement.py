"""A cabinet component belongs to the picking list, not a second customer delivery."""

from odoo import Command, fields
from odoo.tests import tagged

from . import test_standard_commissioning_bridge as commissioning


@tagged("sab_component_procurement", "post_install", "-at_install")
class TestSabComponentProcurement(commissioning.TestSabStandardCommissioningBridge):
    # Share the synthetic warehouse, procurement users and material fixture only.
    test_received_material_is_commissioned_through_odoo_stock = None
    test_receipt_creates_project_assignment_list_from_done_quantity = None

    def test_confirmed_schematic_components_remain_available_for_commissioning(self):
        order = self.sale_order
        self.product.write({"price_mode": "fixed", "fixed_purchase_price": 15})
        product = self.product.odoo_product_id
        product.product_tmpl_id.write({
            "uom_id": self.env.ref("uom.product_uom_unit").id, "is_storable": True,
        })
        for sequence, label, quantity in ((10, "SYN-UV1", 2), (40, "SYN-UV2", 3)):
            self.env["sab.offer.calculation.line"].create([
                {"order_id": order.id, "line_type": "cabinet",
                 "description": label, "sequence": sequence},
                {"order_id": order.id, "odoo_product_id": product.id,
                 "quantity": quantity, "sequence": sequence + 10},
                {"order_id": order.id, "line_type": "cabinet_end", "sequence": sequence + 20},
            ])

        # A regular sales line on the same order still needs native procurement.
        accessory = self.env["product.product"].create({
            "name": "SYN separate delivery", "type": "consu", "is_storable": True,
        })
        regular = self.env["sale.order.line"].create({
            "order_id": order.id, "product_id": accessory.id, "product_uom_qty": 1,
        })
        order.action_sab_release_offer()
        components = order.order_line.filtered(
            lambda line: line.sab_generated_from_calculation
            and line.sab_calculation_source_line_id.odoo_product_id == product
        )
        self.assertEqual(sorted(components.mapped("product_uom_qty")), [2, 3])
        order.action_confirm()
        self.assertEqual(order.state, "sale")
        deliveries = order.picking_ids.move_ids.filtered(
            lambda move: move.state != "cancel" and move.location_dest_id.usage == "customer"
        )
        self.assertFalse(deliveries.filtered(lambda move: move.product_id == product),
                         "The components must not be reserved again for customer delivery.")
        self.assertEqual(deliveries.sale_line_id, regular)

        order.action_generate_sab_cabinet_boms()
        cabinets = order.sab_bom_ids.filtered(lambda bom: bom.bom_scope == "cabinet")
        self.assertEqual(len(cabinets), 2)
        cabinets.line_ids.write({"supplier_product_id": self.supplier_product.id})
        for cabinet in cabinets:
            cabinet.action_release()
        wizard = self.env["sab.procurement.package.wizard"].create({
            "order_id": order.id, "sab_cabinet_first": True,
            "cabinet_bom_ids": [Command.set(cabinets.ids)],
        })
        package = self.env["sab.project.bom"].browse(wizard.action_create_procurement_package()["res_id"])
        package.action_release_for_purchase()
        requirements = package.purchase_requirement_ids
        self.assertEqual(sorted(requirements.mapped("quantity")), [2, 3])
        self.assertEqual(requirements.odoo_product_id, product)
        requirements._sab_prepare_order_quantities(force=True)
        action = requirements.action_create_standard_purchase_orders()
        purchase = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(purchase), 1)
        purchase.button_confirm()
        if purchase.state == "to approve":
            purchase.button_approve()
        purchase._sab_dispatch_write({
            "sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now(),
        })
        receipt = purchase.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming" and picking.state != "cancel"
        )
        self.assertEqual(len(receipt), 1)
        receipt.write({"sab_supplier_delivery_note_number": "SYN-COMPONENTS",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        stock = product.with_context(location=purchase.picking_type_id.warehouse_id.lot_stock_id.id)
        self.assertAlmostEqual(stock.qty_available, 5)
        self.assertAlmostEqual(stock.free_qty, 5)
        self.assertEqual(sorted(requirements.mapped("project_reserved_quantity")), [2, 3])

        action = requirements.action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].browse(action["res_id"])
        batch.action_print()
        batch.action_book()
        self.assertEqual(batch.state, "done")
        moves = batch.picking_ids.move_ids
        self.assertEqual(moves.sab_project_id, self.project)
        self.assertEqual(moves.sab_source_cabinet_bom_id, cabinets)
        for req in requirements:
            move = moves.filtered(lambda row: row.sab_purchase_requirement_id == req)
            self.assertEqual(move.sab_source_cabinet_bom_id, req.source_cabinet_bom_id)
            self.assertAlmostEqual(move.quantity, req.quantity)
            self.assertAlmostEqual(req.commissioned_quantity, req.quantity)
        self.assertAlmostEqual(stock.qty_available, 0)
