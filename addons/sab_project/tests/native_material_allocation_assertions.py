"""Direct persistence assertions for synthetic native purchase aggregation probes.

These fixtures use the same commercial and requirement UoM. Check private
allocation rows independently of the computed requirement progress; neither
commercial line count nor reverse links alone prove the material quantities.
"""


def assert_project_allocation_snapshot(case, lines, requirements, expected, *, snapshot=None):
    lines.invalidate_recordset()
    requirements.invalidate_recordset()
    line_by_id = {line.id: line for line in lines}
    requirement_by_id = {requirement.id: requirement for requirement in requirements}
    case.assertEqual(set(requirement_by_id), set(expected))
    rows = lines._sab_allocation_rows()
    rows.invalidate_recordset()
    case.assertEqual(len(rows), len(requirement_by_id))
    actual = []
    seen = set()
    quantities = dict.fromkeys(line_by_id, 0.0)
    for row in rows:
        requirement_id = row.requirement_id.id
        line_id = row.purchase_line_id.id
        case.assertIn(requirement_id, requirement_by_id)
        case.assertNotIn(requirement_id, seen)
        case.assertIn(line_id, line_by_id)
        seen.add(requirement_id)
        requirement = requirement_by_id[requirement_id]
        line = line_by_id[line_id]
        case.assertEqual(requirement.odoo_purchase_line_id.id, line_id)
        case.assertTrue(line.sab_material_allocation_tracked)
        case.assertFalse(row.stock_article_id)
        case.assertEqual(row.allocation_key, 'requirement:%s' % requirement_id)
        case.assertEqual(row.product_id.id, line.product_id.id)
        case.assertEqual(row.product_id.id, requirement.odoo_product_id.id)
        case.assertEqual(row.uom_id.id, line.product_uom_id.id)
        case.assertEqual(row.initial_uom_id.id, line.product_uom_id.id)
        case.assertAlmostEqual(row.quantity, expected[requirement_id], places=9)
        case.assertAlmostEqual(row.initial_quantity, expected[requirement_id], places=9)
        quantities[line_id] += row.quantity
        actual.append((row.id, line_id, requirement_id, row.allocation_key,
                       row.product_id.id, row.uom_id.id, row.quantity,
                       row.initial_uom_id.id, row.initial_quantity))
    case.assertEqual(seen, set(expected))
    for line in lines:
        case.assertAlmostEqual(quantities[line.id], line.product_qty, places=9)
    actual = tuple(sorted(actual))
    if snapshot is not None:
        case.assertEqual(actual, snapshot, 'Persisted commercial allocations changed during receipt/return/billing')
    return actual
