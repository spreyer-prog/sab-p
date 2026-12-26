
def assert_mixed_allocation_snapshot(case, lines, requirement, stock_article, *, snapshot=None):
    """Check both persistent sources, even when they share one commercial row."""
    lines.invalidate_recordset()
    requirement.invalidate_recordset()
    by_id = {line.id: line for line in lines}
    rows = lines._sab_allocation_rows()
    rows.invalidate_recordset()
    expected = {'requirement:%s' % requirement.id: 2.0,
                'stock:%s' % stock_article.id: 5.0}
    case.assertEqual(len(rows), len(expected))
    actual = []
    seen = set()
    quantities = dict.fromkeys(by_id, 0.0)
    for row in rows:
        key = row.allocation_key
        case.assertIn(key, expected)
        case.assertNotIn(key, seen)
        seen.add(key)
        line_id = row.purchase_line_id.id
        case.assertIn(line_id, by_id)
        line = by_id[line_id]
        case.assertTrue(line.sab_material_allocation_tracked)
        case.assertEqual(row.product_id.id, line.product_id.id)
        case.assertEqual(row.product_id.id, requirement.odoo_product_id.id)
        case.assertEqual(row.product_id.id, stock_article.odoo_product_id.id)
        case.assertEqual(row.uom_id.id, line.product_uom_id.id)
        case.assertEqual(row.initial_uom_id.id, line.product_uom_id.id)
        if key.startswith('requirement:'):
            case.assertEqual(row.requirement_id.id, requirement.id)
            case.assertFalse(row.stock_article_id)
            case.assertEqual(requirement.odoo_purchase_line_id.id, line_id)
        else:
            case.assertFalse(row.requirement_id)
            case.assertEqual(row.stock_article_id.id, stock_article.id)
        case.assertAlmostEqual(row.quantity, expected[key], places=9)
        case.assertAlmostEqual(row.initial_quantity, expected[key], places=9)
        quantities[line_id] += row.quantity
        actual.append((row.id, line_id, key, row.product_id.id, row.uom_id.id,
                       row.quantity, row.initial_uom_id.id, row.initial_quantity))
    case.assertEqual(seen, set(expected))
    for line in lines:
        case.assertAlmostEqual(quantities[line.id], line.product_qty, places=9)
    actual = tuple(sorted(actual))
    if snapshot is not None:
        case.assertEqual(actual, snapshot, 'Mixed commercial allocations changed during stock booking')
    return actual
