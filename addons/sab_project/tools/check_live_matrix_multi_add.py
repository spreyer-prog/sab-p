import re


def assert_multi_add_state(rows, before, after, new_lines, product_id):
    """Verify persisted scope, immutable references and exact per-cabinet EK."""
    assert len(new_lines) == 2
    for i, row in enumerate(rows):
        bid = row['bom']
        old, new = before[bid], after[bid]
        if i == 2:
            assert new == old
            continue
        for field in ('state', 'sab_material_calculated_ek', 'sab_material_release_ek',
                      'sab_material_baseline'):
            assert new[field] == old[field]
        assert new['sab_material_revision'] == old['sab_material_revision'] + 1
        assert new['sab_material_current_ek'] == old['sab_material_current_ek'] + 26
        added = set(new['line_ids']) - set(old['line_ids'])
        assert len(added) == 1 and set(old['line_ids']) <= set(new['line_ids'])
        line = new_lines[added.pop()]
        assert line['odoo_product_id'][0] == product_id
        assert line['quantity'] == 2 and line['unit_purchase_price'] == 13
        assert not line['supplier_product_id'] and not line['product_id']
    assert sum(after[r['bom']]['sab_material_current_ek'] for r in rows) == 216


def exercise_multi_add(page, context, expect, evidence, fixture, package, read, addition_name):
    """Apply the actual multi-cabinet dialog as the non-admin engineer."""
    rows = fixture['rows']
    bom_ids = [r['bom'] for r in rows]
    cost_fields = ['state', 'line_ids', 'sab_material_calculated_ek', 'sab_material_current_ek',
                   'sab_material_release_ek', 'sab_material_revision', 'sab_material_baseline']
    fields = ['odoo_product_id', 'product_id', 'quantity', 'supplier_product_id', 'unit_purchase_price']
    names = read(context.request, 'sab.project.bom', bom_ids, ['display_name'])
    before = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    unchanged_ids = [mid for b in before.values() for mid in b['line_ids']] + package['line_ids']
    unchanged = read(context.request, 'sab.project.bom.line', unchanged_ids, fields)
    assert [before[r['bom']]['sab_material_current_ek'] for r in rows] == [84, 0, 80]
    button = page.locator('button[name="action_sab_matrix_add_multiple"]:visible')
    expect(button).to_have_count(1)
    button.click()
    dialog = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
        has=page.locator('.o_field_widget[name="confirm_add"] input:visible'))
    expect(dialog).to_have_count(1)
    expect(dialog.locator('button[name="action_apply"]:visible')).to_have_count(0)
    # The initial dialog must not change the durable material state.
    dialog.locator('button[special="cancel"]:visible').click()
    expect(dialog).to_have_count(0)
    assert read(context.request, 'sab.project.bom', bom_ids, cost_fields) == before
    button.click()
    expect(dialog).to_have_count(1)
    cabinet_input = dialog.locator('.o_field_widget[name="cabinet_ids"] input:visible')
    for row in rows[:2]:
        name = names[row['bom']]['display_name']
        cabinet_input.fill(name)
        page.get_by_role('option', name=name, exact=True).click()
    product = dialog.locator('.o_field_widget[name="product_id"] input')
    price = dialog.locator('.o_field_widget[name="unit_purchase_price"] input')
    replacement_name = read(context.request, 'product.product', [fixture['replacement']],
                            ['display_name'])[fixture['replacement']]['display_name']
    product.fill(replacement_name)
    page.get_by_role('option', name=replacement_name, exact=True).click()
    expect(price).to_have_value(re.compile(r'^14(?:[.,]0+)?$'))
    product.fill(addition_name)
    page.get_by_role('option', name=addition_name, exact=True).click()
    expect(price).to_have_value(re.compile(r'^13(?:[.,]0+)?$'))
    expect(dialog.locator('.o_field_widget[name="material_uom_id"]:visible')).not_to_have_text(re.compile(r'^\s*$'))
    quantity = dialog.locator('.o_field_widget[name="quantity"] input')
    quantity.fill('2')
    quantity.press('Tab')
    price.fill('13')
    price.press('Tab')
    dialog.locator('.o_field_widget[name="reason"] input').fill('Synthetic multiple cabinet addition')
    for field, value in (('preview_each', 26), ('preview_total', 52)):
        expect(dialog.locator(f'.o_field_widget[name="{field}"]:visible')).to_contain_text(
            re.compile(rf'(?<![0-9]){value}[.,]00'))
    projection = dialog.locator('.o_field_widget[name="projected_cost_html"]:visible')
    expect(projection).to_have_count(1)
    page.screenshot(path=str(evidence / 'matrix-gui-multi-add-projection-before-confirm.png'), full_page=True)
    expect(projection).not_to_contain_text('Verteilerauswahl nicht mehr aktuell')
    for label, base, current in (('Gesamt', 180, 216), ('UV1', 60, 110), ('UV2', 60, 26), ('UV3', 60, 80)):
        row = projection.locator('tr').filter(has=page.get_by_role('cell', name=label, exact=True)).filter(
            has=page.get_by_role('cell', name='Verbindlich', exact=True))
        expect(row).to_have_count(1)
        for index, value in ((2, base), (3, current)):
            expect(row.locator('td').nth(index)).to_contain_text(re.compile(rf'(?<![0-9]){value}[.,]00'))
    quantity.fill('3')
    quantity.press('Tab')
    total_row = projection.locator('tr').filter(has=page.get_by_role('cell', name='Gesamt', exact=True)).filter(
        has=page.get_by_role('cell', name='Verbindlich', exact=True))
    expect(total_row.locator('td').nth(3)).to_contain_text(re.compile(r'(?<![0-9])242[.,]00'))
    quantity.fill('2')
    quantity.press('Tab')
    expect(total_row.locator('td').nth(3)).to_contain_text(re.compile(r'(?<![0-9])216[.,]00'))
    assert read(context.request, 'sab.project.bom', bom_ids, cost_fields) == before
    confirm = dialog.locator('.o_field_widget[name="confirm_add"] input[type="checkbox"]')
    confirm.check()
    page.screenshot(path=str(evidence / 'matrix-gui-multi-add-preview.png'), full_page=True)
    dialog.locator('button[name="action_apply"]:visible').click()
    expect(dialog).to_have_count(0)
    matrix = page.locator('.sab_material_matrix_table:visible')
    for row in rows[:2]:
        link = matrix.locator(f'a[href="#sab-matrix/technical/{row["bom"]}/{fixture["addition_key"]}"]')
        expect(link).to_have_text(re.compile(r'^\s*2(?:[.,]0+)?\s*$'))
    after = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    new_ids = sorted({mid for b in after.values() for mid in b['line_ids']} - set(unchanged_ids))
    new_lines = read(context.request, 'sab.project.bom.line', new_ids, fields)
    assert_multi_add_state(rows, before, after, new_lines, fixture['addition'])
    assert read(context.request, 'sab.project.bom.line', unchanged_ids, fields) == unchanged
    page.screenshot(path=str(evidence / 'matrix-gui-multi-add-persisted.png'), full_page=True)
    print('LIVE_MATRIX_GUI_MULTI_ADD_PASS: UV1=110 UV2=26 UV3=80, offer=180 current=216, UV3 technical=90')
