"""Cabinet-first engineering workflow. Requires the complete Odoo registry."""
from ast import literal_eval
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from odoo.fields import Command
from lxml import etree
from io import BytesIO
from zipfile import ZipFile


def _internal_choices(review, cabinet):
    return [dict(bom_id=cabinet.id, key=change['decision_key'], usage='project_internal')
            for entry in review['cabinets'] if entry['id'] == cabinet.id
            for change in entry['changes'] if change.get('decision_key')]


def _assert_project_matrix(self, markup, content, currency, labels):
    root = etree.HTML(str(markup))
    tables = root.xpath('//table[not(ancestor::table)]')
    self.assertEqual(len(tables), 3)
    self.assertEqual(len(set(labels)), 2)
    article_headers = tables[0].xpath('./thead/tr/th/text()')
    self.assertEqual(article_headers[-2:], labels)
    article_rows = tables[0].xpath('./tbody/tr')
    self.assertEqual(len(article_rows), 1)
    article = article_rows[0].xpath('./td')
    self.assertEqual(article[5].xpath('string(.)'), '14')
    self.assertEqual([cell.xpath('string(.)') for cell in article[-2:]], ['8', '6'])
    cost_rows = tables[1].xpath('./tbody/tr[td[2]="Verbindlich"]')
    self.assertEqual(len(cost_rows), 3)
    self.assertEqual([row.xpath('string(td[1])') for row in cost_rows], ['Gesamt'] + labels)
    expected = [(120, 140, 20), (60, 80, 20), (60, 60, 0)]
    for row, (base, now, delta) in zip(cost_rows, expected):
        self.assertEqual(row.xpath('string(td[3])'), '%.2f %s' % (base, currency))
        self.assertEqual(row.xpath('string(td[4])'), '%.2f %s' % (now, currency))
        self.assertEqual(row.xpath('string(td[5])'), '%+.2f %s' % (delta, currency))
    self.assertFalse(root.xpath('//a[starts-with(@href, "#sab-matrix/")]'))
    ns = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(BytesIO(content)) as book:
        workbook = etree.fromstring(book.read('xl/workbook.xml'))
        self.assertEqual(workbook.xpath('//x:sheet/@name', namespaces=ns),
                         ['Material', 'Verteiler-EK', 'Artikel-Verteiler-EK'])
        for sheet_no, values in ((1, {'F2': 14, 'AA2': 8, 'AB2': 6}),
                                 (2, {'C2': 120, 'D2': 140, 'E2': 20,
                                      'C3': 60, 'D3': 80, 'E3': 20,
                                      'C4': 60, 'D4': 60, 'E4': 0}),
                                 (3, {'F2': 8, 'F3': 6, 'H2': 60, 'I2': 80,
                                      'J2': 20, 'H3': 60, 'I3': 60, 'J3': 0})):
            sheet = etree.fromstring(book.read('xl/worksheets/sheet%d.xml' % sheet_no))
            for address, value in values.items():
                cell = sheet.xpath('//x:c[@r=$address]', namespaces=ns, address=address)
                self.assertEqual(len(cell), 1, address)
                self.assertIn(cell[0].get('t', 'n'), ('n',), address)
                self.assertEqual(float(cell[0].xpath('string(x:v)', namespaces=ns)), value, address)


class TestCabinetFirstBom(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Cabinet first customer'})
        cls.project = cls.env['project.project'].create({'name': 'Cabinet first project', 'partner_id': cls.partner.id})
        cls.product = cls.env['sab.product'].create({
            'name': 'Original material', 'price_mode': 'fixed', 'fixed_purchase_price': 10})
        cls.replacement = cls.env['sab.product'].create({
            'name': 'Technical replacement', 'price_mode': 'fixed', 'fixed_purchase_price': 17})
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Initial cabinet calculation', 'quotation_text': 'Initial calculation',
            'product_line_ids': [Command.create({'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs'})],
        })

    def order(self, names=('UV1', 'UV2'), quantities=None):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic',
        })
        Line = self.env['sab.offer.calculation.line']
        for i, name in enumerate(names):
            offset = i * 100
            Line.create({'order_id': order.id, 'line_type': 'cabinet', 'description': name, 'sequence': offset + 10, 'quantity': quantities[i] if quantities else 1})
            Line.create({'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': offset + 20})
            Line.create({'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': offset + 30})
        order.action_sab_release_offer()
        order.write({'state': 'sale'})
        return order

    def cabinets(self, order):
        order.action_generate_sab_cabinet_boms()
        return order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet').sorted('id')

    def wizard(self, order, cabinets):
        return self.env['sab.procurement.package.wizard'].create({
            'order_id': order.id, 'sab_cabinet_first': True,
            'cabinet_bom_ids': [Command.set(cabinets.ids)],
        })

    def package(self, order, cabinets):
        action = self.wizard(order, cabinets).action_create_procurement_package()
        return self.env['sab.project.bom'].browse(action['res_id'])

    def test_project_matrix_combines_independent_confirmed_orders(self):
        first = self.order(names=('UV1',))
        second = self.order(names=('UV1',))
        a = self.cabinets(first)
        b = self.cabinets(second)
        a.line_ids.write({'quantity': 8})
        orders = self.project._sab_project_matrix_orders()
        self.assertEqual(set(orders.ids), {first.id, second.id})
        action = self.project.action_open_sab_material_matrix()
        self.assertEqual(action['res_model'], 'project.project')
        self.assertEqual(action['res_id'], self.project.id)
        markup = self.project._sab_render_project_material_matrix(orders)
        currency = self.env.company.currency_id.name
        labels = ['%s / UV1' % (order.sab_offer_reference or order.name)
                  for order in (first, second)]
        _assert_project_matrix(self, markup, self.project._sab_matrix_export_content(),
                               currency, labels)
        self.assertEqual(a.line_ids.quantity, 8)
        self.assertEqual(b.line_ids.quantity, 6)
        self.assertEqual(first.action_open_sab_material_matrix()['res_model'], 'sale.order')

        # Interactive project matrix delegates exact cabinet identities to
        # their own order, even when both cabinets have identical names.
        from ..models.sab_material_logic import material_key
        interactive = etree.HTML(str(self.project._sab_render_project_material_matrix(orders, interactive=True)))
        hrefs = interactive.xpath('//a[starts-with(@href, "#sab-matrix/")]/@href')
        key = material_key(a.line_ids._sab_material_row())
        for cabinet in (a, b):
            self.assertIn('#sab-matrix/technical/%s/%s' % (cabinet.id, key), hrefs)
            self.assertIn('#sab-matrix/review/%s' % cabinet.id, hrefs)
            editor = self.project.action_sab_matrix_cell('technical', cabinet.id, key)
            self.assertEqual(editor['res_model'], 'sab.project.bom.line')
            self.assertEqual(editor['res_id'], cabinet.line_ids.id)
        self.assertFalse(any('/0/' in href for href in hrefs))
        for kind, cid in [('technical-all', 0), ('technical-add', a.id),
                          ('technical', -1), ('technical', max(a.id, b.id) + 1000000)]:
            with self.assertRaises(ValidationError):
                self.project.action_sab_matrix_cell(kind, cid, key)
        self.assertEqual(a.line_ids.quantity, 8)
        self.assertEqual(b.line_ids.quantity, 6)

    def test_project_matrix_add_and_supplier_select_exact_order_and_package(self):
        first = self.order(names=('UV1',))
        second = self.order(names=('UV1',))
        a = self.cabinets(first)
        b = self.cabinets(second)
        baseline = (a.sab_material_baseline, b.sab_material_baseline)
        a.action_release()
        package = self.package(first, a)
        group = package.sab_material_group_ids.filtered('active')
        self.assertEqual(len(group), 1)
        key = group.material_key
        orders = self.project._sab_project_matrix_orders()
        html = str(self.project._sab_render_project_material_matrix(orders, interactive=True))
        self.assertIn('#sab-matrix/add/%s' % b.id, html)
        self.assertNotIn('#sab-matrix/add/%s' % a.id, html)
        self.assertIn('#sab-matrix/supplier-cabinet/%s/%s' % (a.id, key), html)
        self.assertNotIn('#sab-matrix/supplier-cabinet/%s/%s' % (b.id, key), html)
        add = self.project.action_sab_matrix_add_for_cabinet(b.id)
        self.assertEqual(add['res_model'], 'sab.project.bom.line')
        self.assertEqual(add['context']['default_bom_id'], b.id)
        self.assertEqual(add['context']['sab_matrix_cabinet_ids'], b.ids)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_add_for_cabinet(a.id)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_add_for_cabinet(max(a.id, b.id) + 1000000)
        assignment = self.project.action_sab_matrix_cell('supplier-cabinet', a.id, key)
        self.assertEqual(assignment['res_model'], 'sab.supplier.assignment.wizard')
        wizard = self.env[assignment['res_model']].browse(assignment['res_id'])
        self.assertEqual(wizard.state, 'assign')
        self.assertEqual(wizard.group_ids, group)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_cell('supplier-cabinet', b.id, key)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_cell('supplier-cabinet', a.id, 'odoo:999999999:pcs:0')
        exported = str(self.project._sab_render_project_material_matrix(orders))
        self.assertNotIn('#sab-matrix/add/', exported)
        self.assertNotIn('#sab-matrix/supplier-cabinet/', exported)
        self.assertEqual((a.sab_material_baseline, b.sab_material_baseline), baseline)
        self.assertEqual(a.line_ids.quantity, 6)
        self.assertEqual(b.line_ids.quantity, 6)

    def test_project_matrix_refuses_incomplete_order_scope(self):
        first = self.order(names=('UV1',))
        self.cabinets(first)
        self.order(names=('UV2',))
        self.assertEqual(self.project.action_open_sab_material_matrix()['res_model'], 'project.project')
        with self.assertRaises(ValidationError):
            self.project._sab_matrix_export_content()

    def test_single_project_matrix_never_displays_partial_confirmed_order(self):
        order = self.order(names=('UV1', 'UV2'))
        self.assertEqual(self.project.action_open_sab_material_matrix()['res_model'], 'project.project')
        with self.assertRaises(ValidationError):
            self.project._sab_matrix_export_content()
        boms = self.cabinets(order)
        self.assertEqual(self.project.action_open_sab_material_matrix()['res_model'], 'sale.order')
        self.assertIn('UV2', order.sab_material_matrix_html)
        # Synthetic fault fixture: simulate an incomplete active cabinet set,
        # without calling any repair or changing any real/posted document.
        self.env.flush_all()
        self.env.cr.execute("UPDATE sab_project_bom SET state = 'cancel' WHERE id = %s",
                            [boms[1].id])
        boms[1].invalidate_recordset(['state'])
        boms[1].modified(['state'])
        order.invalidate_recordset(['sab_matrix_cabinet_ids', 'sab_material_matrix_html'])
        self.project.invalidate_recordset(['sab_project_matrix_order_ids',
                                           'sab_project_material_matrix_html',
                                           'sab_project_matrix_problem'])
        self.assertEqual(order.sab_matrix_cabinet_ids, boms[0])
        self.assertEqual(self.project.action_open_sab_material_matrix()['res_model'], 'project.project')
        self.assertTrue(self.project.sab_project_matrix_problem)
        self.assertFalse(self.project.sab_project_material_matrix_html)
        self.assertIn('Einzelstücklisten', order.sab_material_matrix_html)
        self.assertFalse(etree.HTML(str(order.sab_material_matrix_html)).xpath('//table'))
        for action in (order.action_open_sab_material_matrix,
                       order.action_sab_export_material_matrix,
                       order._sab_matrix_export_content,
                       self.project._sab_matrix_export_content):
            with self.assertRaises(ValidationError):
                action()
        self.assertEqual(boms[0].line_ids.quantity, 6)

    def test_initial_generation_creates_only_one_list_per_cabinet(self):
        order = self.order(); boms = self.cabinets(order)
        self.assertTrue(order.sab_bom_cabinet_first)
        self.assertEqual(len(boms), 2)
        self.assertEqual(len(order.sab_bom_ids), 2)
        self.assertEqual(set(boms.mapped('state')), {'draft'})
        self.assertEqual(set(boms.mapped('sab_engineering_status')), {'editing'})
        self.assertFalse(order.sab_bom_ids.filtered(lambda b: b.bom_scope != 'cabinet'))
        self.assertEqual(boms[0].line_ids.quantity, 6)

    def test_technical_grid_saves_drafts_then_releases_only_reviewed_selection(self):
        order = self.order()
        action = order.action_generate_sab_cabinet_boms()
        self.assertEqual((action['type'], action['tag']), ('ir.actions.client', 'sab_project.technical_matrix'))
        boms = order.sab_bom_ids.sorted('id')
        self.assertEqual(set(action['params']['bom_ids']), set(boms.ids))
        first, second = boms
        baseline = boms.mapped('sab_material_baseline')
        grid = boms.action_sab_technical_grid()
        row, = grid['rows']
        self.assertEqual(row['cells'][str(first.id)][0]['qty'], 6)
        product = self.replacement.odoo_product_id
        add_key = 'odoo:%s:pcs:0' % product.id
        results = boms.action_sab_technical_search(product.name)
        self.assertIn(add_key, [entry['key'] for entry in results])
        changes = [
            {'bom_id': first.id, 'key': row['key'], 'line_id': first.line_ids.id, 'qty': 8},
            {'bom_id': second.id, 'key': add_key, 'line_id': 0, 'qty': 2},
        ]
        saved = boms.action_sab_technical_save(grid['version'], changes)
        self.assertNotEqual(saved['version'], grid['version'])
        self.assertEqual(saved['cost_notice'], dict(previous=120, current=174, delta=54,
                                                    currency=order.company_id.currency_id.name))
        self.assertEqual(first.line_ids.quantity, 8)
        self.assertEqual(second.line_ids.filtered(lambda l: l.odoo_product_id == product).quantity, 2)
        cells = {entry['key']: entry['cells'] for entry in saved['rows']}
        self.assertEqual(cells[row['key']][str(second.id)][0]['qty'], 6)
        self.assertEqual(cells[add_key][str(second.id)][0]['qty'], 2)
        self.assertEqual(boms.mapped('sab_material_baseline'), baseline)
        review = boms.action_sab_technical_review(saved['version'])
        by_id = {entry['id']: entry for entry in review['cabinets']}
        self.assertEqual(by_id[first.id]['offer'], 60)
        self.assertEqual(by_id[first.id]['current'], 80)
        self.assertEqual(by_id[first.id]['delta'], 20)
        change, = by_id[first.id]['changes']
        self.assertEqual((change['before'], change['after'], change['delta']), (6, 8, 20))
        self.assertEqual((change['decision_kind'], change['extra_qty']), ('quantity', 2))
        self.assertEqual(by_id[second.id]['delta'], 34)
        self.assertEqual(by_id[second.id]['changes'][0]['decision_kind'], 'new')
        self.assertEqual(set(boms.mapped('state')), {'draft'})
        internal = _internal_choices(review, first)
        for invalid in ([], _internal_choices(review, second), [dict(internal[0], usage='project_ntg')],
                        [dict(internal[0], extra_qty=100)]):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                boms.action_sab_technical_release(saved['version'], first.ids, False, review['review_ids'], invalid)
        self.assertFalse(boms.production_order_ids)
        released = boms.action_sab_technical_release(saved['version'], first.ids, False, review['review_ids'], internal)
        self.assertEqual((first.state, second.state), ('released', 'draft'))
        planned, = first.production_order_ids
        self.assertTrue(planned.sab_planned_from_release)
        self.assertEqual(planned.state, 'planned')
        self.assertFalse(planned.started_at)
        self.assertEqual(set(planned.step_ids.mapped('state')), {'pending'})
        self.assertFalse(second.production_order_ids)
        self.assertEqual({col['id']: col['editable'] for col in released['columns']},
                         {first.id: False, second.id: True})
        self.assertEqual(first.sab_material_release_ek, 80)
        self.assertFalse(boms.mapped('purchase_requirement_ids'))
        package = first.sab_handover_package_id
        self.assertTrue(package)
        self.assertEqual(package.source_cabinet_bom_ids, first)
        self.assertEqual(package.state, 'released')
        self.assertEqual(package.purchase_release_state, 'not_released')
        self.assertFalse(package.purchase_requirement_ids)
        self.assertFalse(second.sab_handover_package_id)
        self.assertEqual(package.line_ids.source_cabinet_line_id, first.line_ids)
        self.assertEqual(package.line_ids.quantity, 8)
        self.assertEqual(boms.mapped('sab_material_baseline'), baseline)
        self.assertEqual(released['columns'][0]['packageReference'], package.procurement_reference)
        self.assertEqual(released['columns'][0]['state'], 'released')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_release(saved['version'], first.ids, False, review['review_ids'])
        next_review = boms.action_sab_technical_review(released['version'])
        boms.action_sab_technical_release(released['version'], second.ids, False,
                                         next_review['review_ids'], _internal_choices(next_review, second))
        self.assertFalse(order.sab_purchase_ntg_open_review_id)
        internal_line = second.sab_handover_package_id.line_ids.filtered('sab_extra_material_usage')
        self.assertEqual(internal_line.sab_extra_material_usage, 'internal')
        self.assertEqual(internal_line.source_cabinet_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual(first.sab_handover_package_id, package)
        self.assertNotEqual(second.sab_handover_package_id, package)
        self.assertEqual(second.sab_handover_package_id.source_cabinet_bom_ids, second)
        self.assertEqual(len(order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'procurement')), 2)
        self.assertFalse((package | second.sab_handover_package_id).purchase_requirement_ids)
        self.assertFalse(boms.sab_handover_package_id.production_order_ids)
        self.assertEqual(first.production_order_ids, planned)
        other, = second.production_order_ids
        self.assertTrue(other.sab_planned_from_release)
        self.assertTrue(all(c['correctable'] for c in boms.action_sab_technical_grid()['columns']))
        planned.action_start()
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        other.step_ids[:1].action_skip()
        self.assertEqual(other.state, 'planned')
        locked = boms.action_sab_technical_grid()
        self.assertFalse(any(c['correctable'] for c in locked['columns']))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_correct(locked['version'], first.id, [dict(changes[0], qty=9)], True)

    def test_technical_usage_per_cabinet_survives_reload(self):
        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        grid = cabinets.action_sab_technical_grid()
        key = 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id
        changes = [dict(bom_id=c.id, key=key, line_id=0, qty=2, usage='project_internal') for c in cabinets]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            cabinets.action_sab_technical_save(grid['version'], [dict(changes[0], usage='project_quantity')])
        cabinets.action_sab_technical_save(grid['version'], changes)
        grid = cabinets.action_sab_technical_grid()
        row, = [r for r in grid['rows'] if r['key'] == key]
        self.assertTrue(all(row['cells'][str(c.id)][0]['needs_usage'] for c in cabinets))
        update = dict(changes[1], line_id=row['cells'][str(second.id)][0]['id'], usage='project_ntg')
        saved = cabinets.action_sab_technical_save(grid['version'], [update])
        self.assertNotEqual(saved['version'], grid['version'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            cabinets.action_sab_technical_review(grid['version'])
        review = cabinets.action_sab_technical_review(saved['version'])
        choices = [dict(bom_id=c['id'], key=item['decision_key'], usage=item['usage'])
                   for c in review['cabinets'] for item in c['changes']]
        self.assertEqual({d['bom_id']: d['usage'] for d in choices},
                         {first.id: 'project_internal', second.id: 'project_ntg'})
        self.assertFalse(order.sab_purchase_ntg_open_review_id)
        cabinets.action_sab_technical_release(saved['version'], cabinets.ids, False, review['review_ids'], choices)
        self.assertFalse(any(cabinets.mapped('sab_technical_draft_usage')))
        self.assertEqual(first.line_ids.filtered('sab_extra_material_usage').sab_extra_material_usage, 'internal')
        extra, = order.sab_purchase_ntg_open_review_id.sab_purchase_ntg_source_ids
        self.assertEqual((extra.source_cabinet_bom_id, extra.quantity), (second, 2))

    def test_technical_grid_quantity_and_new_article_share_one_offer_draft(self):
        order = self.order(names=('UV1',))
        cabinet = self.cabinets(order)
        source = cabinet.line_ids
        quoted = source.sab_source_calculation_line_id
        unit_price = quoted.unit_recommended_net_price
        grid = cabinet.action_sab_technical_grid()
        saved = cabinet.action_sab_technical_save(grid['version'], [
            dict(bom_id=cabinet.id, key=grid['rows'][0]['key'], line_id=source.id, qty=8),
            dict(bom_id=cabinet.id, key='odoo:%s:pcs:0' % self.replacement.odoo_product_id.id,
                 line_id=0, qty=3),
        ])
        review = cabinet.action_sab_technical_review(saved['version'])
        self.assertFalse(order.sab_purchase_ntg_open_review_id)
        choices = [dict(bom_id=cabinet.id, key=change['decision_key'],
                        usage={'quantity': 'project_quantity', 'new': 'project_ntg'}[change['decision_kind']])
                   for change in review['cabinets'][0]['changes']]
        cabinet.action_sab_technical_release(saved['version'], cabinet.ids, False, review['review_ids'], choices)
        package = cabinet.sab_handover_package_id
        revision = order.sab_purchase_ntg_open_review_id
        self.assertEqual(order.sab_purchase_ntg_review_ids, revision)
        self.assertEqual(revision.state, 'draft')
        self.assertFalse(revision.invoice_ids or revision.sab_bom_ids)
        self.assertFalse(package.purchase_requirement_ids)
        self.assertEqual(sorted(package.line_ids.mapped('quantity')), [3, 8])
        increased, = revision.sab_calculation_line_ids.filtered('sab_increase_material_id')
        self.assertEqual(increased.sab_purchase_ntg_origin_line_id, quoted)
        self.assertEqual((quoted.quantity, increased.quantity), (3, 4))
        self.assertEqual(increased.unit_recommended_net_price, unit_price)
        self.assertFalse(increased.is_ntg)
        self.assertEqual(increased.sab_increase_material_id.source_cabinet_line_id, source)
        extra, = revision.sab_purchase_ntg_source_ids
        self.assertEqual(extra.bom_id, package)
        self.assertEqual(extra.source_cabinet_bom_id, cabinet)
        self.assertEqual(extra.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual((extra.quantity, extra.sab_extra_material_usage), (3, 'ntg'))
        self.assertEqual(extra.source_cabinet_line_id.sab_extra_material_usage, 'ntg')
        self.assertFalse(extra.source_cabinet_line_id.sab_purchase_ntg_revision_id)

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            revision._sab_ntg_offer_data()
        self.assertIn('Kein Gesamtbetrag', revision.sab_purchase_ntg_commercial_html)
        manual = self.env['sab.purchase.ntg.manual'].browse(extra.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN zusätzliches Material', 'work_minutes': 10})
        manual.action_apply()
        data = revision._sab_ntg_offer_data()
        self.assertEqual(len(data['line_ids']), 1)
        self.assertIn(increased.id, data['increases'])
        self.assertEqual(data['net'], revision.currency_id.round(unit_price + extra.sab_purchase_ntg_selected_line_id.recommended_net_price))

        from ..models.sab_bom_material_comparison import _money
        preview = revision.sab_purchase_ntg_commercial_html
        for expected in ('UV1', 'Mehrmenge 1', 'SYN zusätzliches Material', 'Zusätzlich netto',
                         _money(data['net'], revision.currency_id), _money(unit_price, revision.currency_id)):
            self.assertIn(expected, preview)
        self.assertNotIn('doppelt übernommen', preview)
        from ..models.sab_purchase_ntg_approval import _commercial_rows, _customer_approval_snapshot
        entries = _customer_approval_snapshot(revision, order)['lines']
        repeated = next(entry['description'] for entry in entries if entry.get('kind') == 'quantity')
        repeated_entries = [dict(entry, description=repeated) for entry in entries]
        self.assertIn('Gleicher Angebotstext', _commercial_rows(repeated_entries, order, revision.currency_id))
        self.assertNotIn('Gleicher Angebotstext', preview)
        self.assertAlmostEqual(revision.amount_untaxed, order.amount_untaxed + data['net'], places=2)
        package.action_release_for_purchase()
        revision.sab_purchase_ntg_approval_reference = 'SYN zusätzliche Position und Mehrmenge'
        revision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_approved_net, data['net'])
        self.assertEqual(revision.sab_purchase_ntg_commercial_html, preview)

    def test_technical_ntg_commercial_review_without_sending(self):
        from odoo.exceptions import AccessError
        from odoo.tools.safe_eval import safe_eval

        def user(login, *groups):
            return self.env['res.users'].with_context(no_reset_password=True).create({
                'name': 'SYN ' + login, 'login': login + '@example.invalid',
                'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
                'group_ids': [Command.set([self.env.ref(group).id for group in
                                           ('base.group_user', 'sales_team.group_sale_salesman_all_leads', *groups)])],
            })

        def form(record, view_id):
            return etree.fromstring(record.get_view(view_id=view_id, view_type='form')['arch'].encode())

        # A quantity-only revision has no new-material rows. The direct button
        # must still target the revision, never its parent or an individual row.
        order = self.order(names=('SYN UV',))
        cabinet = self.cabinets(order)
        source = cabinet.line_ids
        quoted = source.sab_source_calculation_line_id
        grid = cabinet.action_sab_technical_grid()
        saved = cabinet.action_sab_technical_save(grid['version'], [
            dict(bom_id=cabinet.id, key=grid['rows'][0]['key'], line_id=source.id, qty=8)])
        check = cabinet.action_sab_technical_review(saved['version'])
        choice = dict(bom_id=cabinet.id, key=str(source.id), usage='project_quantity')
        cabinet.action_sab_technical_release(saved['version'], cabinet.ids, False, check['review_ids'], [choice])
        revision = order.sab_purchase_ntg_open_review_id.ensure_one()
        self.assertFalse(revision.sab_purchase_ntg_source_ids)
        before = order.order_line.read(['product_uom_qty', 'price_unit', 'price_subtotal'])
        manager = user('syn-ntg-lead', 'sales_team.group_sale_manager')
        accounts = user('syn-ntg-accounts', 'account.group_account_invoice')
        sales = user('syn-ntg-sales')
        commercial_id = self.env.ref('sab_project.view_sab_ntg_commercial_form').id
        offer_id = self.env.ref('sale.view_order_form').id
        button = "button[@name='action_sab_ntg_commercial'][@type='object']"
        for actor in (manager, accounts, sales):
            with self.subTest(role=actor.login):
                record = revision.with_user(actor)
                record.check_access('read')
                arch = form(record, offer_id)
                technical, = arch.xpath("//page[@name='sab_purchase_ntg_reviews']")
                self.assertTrue(arch.xpath("//header/button[@name='action_sab_send_ntg_offer']"))
                if actor == sales:
                    self.assertFalse(technical.xpath('.//' + button))
                    with self.assertRaises(AccessError):
                        record.action_sab_ntg_commercial()
                    continue
                direct, = technical.xpath('.//' + button + '[not(ancestor::list)]')
                # The dispatch view adds a terminal-state guard to the existing
                # commercial button. Check effective visibility, not formatting
                # of the composed modifier; the parent also hides empty drafts.
                header, = arch.xpath('//header/' + button)
                base_scope = dict(sab_purchase_ntg_review=True, state='draft',
                                  sab_purchase_ntg_approved_at=False,
                                  sab_purchase_ntg_no_bill_at=False, sab_ntg_empty_draft=False)
                for overrides, hidden in (
                    ({}, False),
                    ({'sab_purchase_ntg_review': False}, True),
                    ({'state': 'sale'}, True),
                    ({'state': 'cancel'}, True),
                    ({'sab_purchase_ntg_approved_at': '2026-12-31 10:00:00'}, True),
                    ({'sab_purchase_ntg_no_bill_at': '2026-12-31 10:00:00'}, True),
                    ({'sab_ntg_empty_draft': True}, True),
                ):
                    scope = dict(base_scope, **overrides)
                    page_hidden = any(bool(safe_eval(node.get('invisible', 'False'), dict(scope)))
                                      for node in (direct, direct.getparent()))
                    header_hidden = bool(safe_eval(header.get('invisible', 'False'), dict(scope)))
                    self.assertEqual(page_hidden, hidden, overrides)
                    self.assertEqual(header_hidden, hidden, overrides)
                self.assertEqual(len(technical.xpath(
                    ".//field[@name='sab_purchase_ntg_review_ids']/list/" + button)), 1)
                action = record.action_sab_ntg_commercial()
                self.assertEqual((action['res_model'], action['res_id'], action['target']),
                                 ('sale.order', revision.id, 'new'))
                self.assertEqual(action['views'], [(commercial_id, 'form')])
                modal = form(record, commercial_id)
                self.assertTrue(modal.xpath("//field[@name='sab_purchase_ntg_commercial_html']"))
                self.assertIn('SYN UV', record.sab_purchase_ntg_commercial_html)
                for name in ('action_sab_purchase_ntg_approve_customer', 'action_sab_purchase_ntg_no_bill'):
                    self.assertEqual(bool(modal.xpath("//button[@name=$name][@confirm]", name=name)),
                                     actor == manager)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(accounts).action_sab_purchase_ntg_approve_customer()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.with_user(manager).action_sab_ntg_commercial()
        self.assertFalse(revision.sab_purchase_ntg_approved_at or revision.sab_purchase_ntg_no_bill_at)
        decision = revision.with_user(manager)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            decision.action_sab_purchase_ntg_approve_customer()
        from odoo import fields as odoo_fields
        from datetime import timedelta
        self.assertEqual(decision.sab_ntg_offer_mail_status, 'draft')
        def external():
            action = decision.action_sab_ntg_external()
            self.assertEqual(action['res_model'], 'sab.ntg.offer.external')
            return decision.env[action['res_model']].browse(action['res_id'])
        external_form = external()
        self.assertFalse(decision.sudo().sab_ntg_external_log)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            external_form.action_record()
        today = odoo_fields.Date.context_today(external_form)
        external_form.write({'reference': 'SYN Brief 001', 'sent_date': today + timedelta(days=1)})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            external_form.action_record()
        external_form.sent_date = today
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            external_form.write({'scope': 'manual'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            decision.write({'sab_ntg_external_log': [{'scope': 'manual'}]})
        external_form.action_record()
        self.assertEqual(decision.sab_ntg_offer_mail_status, 'external')
        self.assertIn('SYN Brief 001', decision.sab_ntg_external_summary)
        self.assertEqual(decision.sudo().sab_ntg_external_log[0]['uid'], manager.id)
        self.assertFalse(decision.sab_purchase_ntg_approved_at)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            external_form.action_record()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            decision.action_sab_send_ntg_offer()
        decision.sab_purchase_ntg_approval_reference = 'SYN dokumentierte Mehrmenge'
        decision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_approved_by_id, manager)
        self.assertEqual(revision.sab_purchase_ntg_approved_net, quoted.unit_recommended_net_price)
        self.assertEqual(decision.action_sab_ntg_commercial()['res_id'], revision.id)
        self.assertEqual(order.order_line.read(['product_uom_qty', 'price_unit', 'price_subtotal']), before)
        self.assertEqual((order.state, revision.state), ('sale', 'draft'))
        self.assertFalse(self.env['mail.mail'].sudo().search_count([('sab_ntg_offer_id', '=', revision.id)]))
        self.assertFalse(order.invoice_ids or revision.invoice_ids)

    def test_quantity_revision_offers_contract_price_and_checks_only_excess(self):
        from ..models.sab_purchase_ntg_invoice_draft import _approved_sale_rows
        order = self.order(names=('SYN UV',))
        cabinet = self.cabinets(order)
        source = cabinet.line_ids
        quoted = source.sab_source_calculation_line_id
        grid = cabinet.action_sab_technical_grid()
        saved = cabinet.action_sab_technical_save(grid['version'], [
            dict(bom_id=cabinet.id, key=grid['rows'][0]['key'], line_id=source.id, qty=8)])
        review = cabinet.action_sab_technical_review(saved['version'])
        choice = dict(bom_id=cabinet.id, key=str(source.id), usage='project_quantity')
        cabinet.action_sab_technical_release(saved['version'], cabinet.ids, False, review['review_ids'], [choice])
        revision = order.sab_purchase_ntg_open_review_id
        updated, = revision.sab_calculation_line_ids.filtered('sab_increase_material_id')
        self.assertEqual(revision._sab_ntg_offer_data()['net'], quoted.unit_recommended_net_price)
        self.assertFalse(revision.sab_ntg_empty_draft)
        template = self.env['sab.offer.print.template'].effective_template(revision.company_id)
        report = template._ensure_runtime_report_action()
        reports = self.env['ir.actions.report'].with_context(sab_offer_print_template_id=template.id)
        html, _kind = reports._render_qweb_html(report.id, revision.ids)
        self.assertIn(b'Mehrmenge +', html)
        self.assertNotIn(b'NTG neu', html)
        self.assertEqual((updated.quantity, quoted.quantity), (4, 3))
        self.assertFalse(revision.sab_bom_ids or revision.invoice_ids)
        revision.sab_purchase_ntg_approval_reference = 'SYN Mengennachweis'
        revision.action_sab_purchase_ntg_approve_customer()
        revision.action_sab_purchase_ntg_approve_customer()
        (native, entry), = _approved_sale_rows(revision)
        self.assertEqual((native.product_uom_qty, entry['quantity'], entry['material_quantity']), (4, 1, 2))
        self.assertEqual(revision.sab_purchase_ntg_approved_net, quoted.unit_recommended_net_price)
        self.assertFalse(revision.invoice_ids or order.invoice_ids)

    def test_technical_release_recovers_only_missing_planned_orders(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        first, second, draft = self.cabinets(order)
        foreign = self.cabinets(self.order(names=('UV1',)))
        # Simulate previously released cabinets in the same project.
        (first | second).action_release()
        foreign.action_release()
        package = self.package(order, first | second)
        first.action_create_production_order()
        existing, = first.production_order_ids
        self.assertFalse(existing.sab_planned_from_release)
        self.assertFalse(second.production_order_ids)
        self.assertTrue(order.sab_missing_production)
        action = order.action_sab_plan_missing_production()
        self.assertFalse(order.sab_missing_production)
        self.assertEqual((action['type'], action['res_model']), ('ir.actions.act_window', 'sab.production.order'))
        recovered, = second.production_order_ids
        self.assertTrue(recovered.sab_planned_from_release)
        self.assertEqual(recovered.state, 'planned')
        self.assertEqual(self.env[action['res_model']].search(action['domain']), existing | recovered)
        order.action_sab_plan_missing_production()
        self.assertEqual(first.production_order_ids, existing)
        self.assertFalse(existing.sab_planned_from_release)
        self.assertEqual(second.production_order_ids, recovered)
        self.assertFalse((draft | package | foreign).production_order_ids)
        self.assertFalse(package.purchase_requirement_ids)

    def test_technical_grid_handover_requires_complete_selection_and_confirmation(self):
        boms = self.cabinets(self.order())
        before = self.env['purchase.order'].search_count([])
        draft = boms.action_sab_technical_grid()
        review = boms.action_sab_technical_review(draft['version'])
        grid = boms.action_sab_technical_release(draft['version'], boms.ids, False, review['review_ids'])
        package = boms.sab_handover_package_id
        self.assertEqual(package.source_cabinet_bom_ids, boms)
        self.assertEqual(grid['released_package_id'], package.id)
        self.assertEqual([(p['id'], p['reference']) for p in grid['pending_packages']],
                         [(package.id, package.procurement_reference)])

        partial = boms[:1]
        one = partial.action_sab_technical_grid()
        self.assertFalse(one['pending_packages'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            partial.action_sab_technical_handover(one['version'], package.id)

        def open_review():
            action = boms.action_sab_technical_handover(grid['version'], package.id)
            self.assertEqual((action['res_model'], action['target']), ('sab.bom.material.review', 'new'))
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.bom_id, package)
            self.assertEqual(wizard.release_kind, 'purchase')
            self.assertEqual(package.purchase_release_state, 'not_released')
            self.assertFalse(package.purchase_requirement_ids)
            return wizard

        skipped = open_review()
        current = open_review()
        self.assertNotEqual(skipped, current)
        current.action_confirm()
        self.assertEqual(package.purchase_release_state, 'released')
        requirements = package.purchase_requirement_ids
        self.assertEqual(len(requirements), 2)
        self.assertEqual(requirements.source_cabinet_bom_id, boms)
        refreshed = boms.action_sab_technical_grid()
        self.assertFalse(refreshed['pending_packages'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_handover(refreshed['version'], package.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            skipped.action_confirm()
        self.assertEqual(package.purchase_requirement_ids, requirements)
        self.assertFalse(requirements.odoo_purchase_order_id)
        # Cabinet-first opens a grouped workspace by default. The dashboard
        # drilldown must instead open the exact native requirement list.
        self.assertTrue(package.sab_cabinet_first)
        before_ack = package.procurement_acknowledged
        uncovered = package.action_sab_open_uncovered_worklist()
        self.assertEqual(uncovered['res_model'], 'sab.purchase.requirement')
        self.assertEqual(uncovered['views'][0],
                         (self.env.ref('sab_project.view_sab_purchase_requirement_list').id, 'list'))
        expected = requirements.filtered(lambda req: not package._sab_demand_covered(req))
        self.assertEqual(self.env['sab.purchase.requirement'].search(uncovered['domain']), expected)
        self.assertEqual(package.procurement_acknowledged, before_ack)
        self.assertEqual(package.purchase_requirement_ids, requirements)
        self.assertEqual(self.env['purchase.order'].search_count([]), before)

    def test_technical_correction_before_handover_is_scoped(self):
        boms = self.cabinets(self.order())
        first, second = boms
        before = self.env['purchase.order'].search_count([])
        draft = boms.action_sab_technical_grid()
        review = boms.action_sab_technical_review(draft['version'])
        released = boms.action_sab_technical_release(draft['version'], boms.ids, False, review['review_ids'])
        package = boms.sab_handover_package_id
        old = boms.action_sab_technical_handover(released['version'], package.id)
        other_rows = second._sab_material_rows()
        grid = first.action_sab_technical_grid()
        changes = [{'bom_id': first.id, 'key': grid['rows'][0]['key'], 'line_id': first.line_ids.id, 'qty': 8}]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_technical_correct(grid['version'], first.id, changes, False)
        preview = first.action_sab_technical_correct(grid['version'], first.id, changes, True)
        self.assertTrue(preview['token'])
        self.assertEqual(first.line_ids.quantity, 6)
        self.assertEqual(package.line_ids.mapped('quantity'), [6, 6])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_technical_correct(grid['version'], first.id, changes, True, preview['token'])
        updated = first.action_sab_technical_correct(grid['version'], first.id, changes, True, preview['token'],
                                                   False, _internal_choices(preview, first))
        self.assertNotEqual(updated['version'], grid['version'])
        self.assertEqual(first.line_ids.quantity, 8)
        self.assertEqual(second._sab_material_rows(), other_rows)
        self.assertEqual(boms.sab_handover_package_id, package)
        self.assertEqual(package.source_cabinet_bom_ids, boms)
        self.assertEqual({line.source_cabinet_line_id.id: line.quantity for line in package.line_ids},
                         {first.line_ids.id: 8, second.line_ids.id: 6})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env[old['res_model']].browse(old['res_id']).action_confirm()
        self.assertFalse(package.purchase_requirement_ids)
        self.assertEqual(self.env['purchase.order'].search_count([]), before)

        current = boms.action_sab_technical_handover(boms.action_sab_technical_grid()['version'], package.id)
        self.env[current['res_model']].browse(current['res_id']).action_confirm()
        self.assertEqual(package.purchase_release_state, 'released')
        grid = first.action_sab_technical_grid()
        self.assertTrue(grid['columns'][0]['correctable'])
        changes = [dict(changes[0], qty=0),
                   {'bom_id': first.id, 'key': 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id,
                    'line_id': 0, 'qty': 2}]
        preview = first.action_sab_technical_correct(grid['version'], first.id, changes, True)
        updated = first.action_sab_technical_correct(grid['version'], first.id, changes, True, preview['token'],
                                                   True, _internal_choices(preview, first))
        self.assertTrue(updated['updated_handover'])
        self.assertTrue(updated['columns'][0]['correctable'])
        self.assertFalse(updated['pending_packages'])
        self.assertEqual(second._sab_material_rows(), other_rows)
        current = package.purchase_requirement_ids.filtered(lambda r: r.state != 'cancel')
        self.assertEqual(sorted(current.mapped('quantity')), [2, 6])
        self.assertEqual(current.filtered(lambda r: r.quantity == 2).odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(self.env['purchase.order'].search_count([]), before)

        current.filtered(lambda r: r.quantity == 6).quantity_to_order = 3
        locked = first.action_sab_technical_grid()
        self.assertFalse(locked['columns'][0]['correctable'])
        change = dict(changes[1], line_id=first.line_ids.filtered(lambda l: not l.sab_material_removed).id, qty=4)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_technical_correct(locked['version'], first.id, [change], True)

    def test_technical_correction_replaces_only_its_own_part(self):
        boms = self.cabinets(self.order())
        first, second = boms
        grid = boms.action_sab_technical_grid()
        review = boms.action_sab_technical_review(grid['version'])
        released = boms.action_sab_technical_release(grid['version'], boms.ids, False, review['review_ids'])
        package = boms.sab_handover_package_id
        baseline = package.sab_material_calculated_ek
        old_id = first.line_ids.id
        changes = [
            {'bom_id': first.id, 'key': released['rows'][0]['key'], 'line_id': old_id, 'qty': 0},
            {'bom_id': first.id, 'key': 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id,
             'line_id': 0, 'qty': 2},
        ]
        preview = boms.action_sab_technical_correct(released['version'], first.id, changes, True)
        choice, = _internal_choices(preview, first)
        updated = boms.action_sab_technical_correct(released['version'], first.id, changes, True,
                                                    preview['token'], True, [dict(choice, usage='project_ntg')])
        self.assertEqual(package.sab_material_calculated_ek, baseline)
        self.assertEqual(len(updated['rows']), 2)
        self.assertTrue(first.line_ids.filtered(lambda l: l.id == old_id).sab_material_removed)
        self.assertEqual(second.line_ids.quantity, 6)
        replacement = first.line_ids.filtered(lambda l: not l.sab_material_removed)
        self.assertEqual(replacement.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(package.line_ids.filtered(lambda l: l.source_cabinet_line_id == replacement).quantity, 2)
        self.assertEqual(first.order_id.sab_purchase_ntg_open_review_id.sab_purchase_ntg_source_ids.source_cabinet_line_id,
                         replacement)
        current = boms.action_sab_technical_handover(updated['version'], package.id)
        self.env[current['res_model']].browse(current['res_id']).action_confirm()
        self.assertEqual(sorted(package.purchase_requirement_ids.mapped('quantity')), [2, 6])

    def test_technical_grid_removes_last_article_from_two_drafts_only(self):
        boms = self.cabinets(self.order())
        baseline = boms.mapped('sab_material_baseline')
        product = self.product.odoo_product_id
        grid = boms.action_sab_technical_grid()
        row, = grid['rows']
        self.assertEqual(len(row['cells']), 2)
        saved = boms.action_sab_technical_save(grid['version'], [
            {'bom_id': int(cid), 'key': row['key'], 'line_id': cell['id'], 'qty': 0}
            for cid, cells in row['cells'].items() for cell in cells
        ])
        self.assertFalse(saved['rows'])
        self.assertFalse(boms.line_ids)
        self.assertEqual([col['state'] for col in saved['columns']], ['draft', 'draft'])
        self.assertEqual(boms.mapped('sab_material_baseline'), baseline)
        self.assertEqual(self.product.exists().odoo_product_id, product)
        self.assertTrue(product.exists().active)

    def test_compact_technical_queue_groups_only_selected_cabinets(self):
        order = self.order(names=('UV1', 'UV2', 'UV3', 'UV4'))
        cabinets = self.cabinets(order)
        cabinets[:3].action_release()
        first = self.package(order, cabinets[:2])
        second = self.package(order, cabinets[2:3])
        queue = self.env.ref('sab_project.action_sab_technical_queue')
        self.assertTrue(literal_eval(queue.context)['search_default_overview'])
        self.assertTrue(order.action_view_sab_boms()['context']['search_default_overview'])
        self.assertFalse(cabinets.action_sab_technical_lists()['context'].get('search_default_overview'))
        arch = etree.fromstring(queue.search_view_id.arch.encode())
        domain = literal_eval(arch.xpath("//filter[@name='overview']/@domain")[0])
        visible = self.env['sab.project.bom'].search([('order_id', '=', order.id), *domain])
        self.assertEqual(set(visible.ids), {first.id, second.id, cabinets[3].id})
        self.assertEqual([c['id'] for c in first.sab_overview_children], cabinets[:2].ids)
        self.assertEqual([c['id'] for c in second.sab_overview_children], cabinets[2:3].ids)
        self.assertFalse(cabinets[3].sab_overview_children)
        approver = self.env['res.users'].create({
            'name': 'SYN Übergabe', 'login': 'syn_technical_bom_queue',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sab_project.group_sab_purchase_approver').id])]})
        queue_boms = self.env['sab.project.bom'].with_user(approver)
        rows = queue_boms.search_read([('order_id', '=', order.id), *domain],
                                      ['procurement_reference', 'sab_overview_children'])
        self.assertIn(first.id, {r['id'] for r in rows})

    def test_technical_views_show_only_live_quantities_and_keep_purchase_costs(self):
        order = self.order()
        boms = self.cabinets(order)
        views = boms._sab_technical_views()
        self.assertEqual(self.env.ref('sab_project.action_sab_technical_queue').views, views)
        self.assertEqual(order.action_view_sab_boms()['views'], views)
        self.assertEqual(boms.action_sab_technical_lists()['views'], views)
        single = etree.HTML(str(boms[0].sab_technical_summary))
        self.assertEqual(single.xpath('//tbody/tr/td[5]/text()'), ['6'])
        boms[1].line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        boms[0].line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        boms.action_release()
        action = self.wizard(order, boms).action_create_procurement_package()
        self.assertEqual(action['views'], views[1:])
        package = boms.browse(action['res_id'])
        summary = etree.HTML(str(package.sab_technical_summary))
        self.assertEqual(summary.xpath('//thead/tr/th/text()')[-2:], ['UV1', 'UV2'])
        self.assertEqual(summary.xpath('//tbody/tr/td[position() >= 5]/text()'), ['12', '6', '6'])
        self.assertNotIn('Original material', package.sab_technical_summary)
        self.assertNotIn('EK', package.sab_technical_summary)
        self.assertIn('Angebots-EK', package.sab_material_summary)
        self.assertIn('Aktueller EK', package.sab_material_summary)

    def test_technical_grid_rejects_misdirected_lines_and_stale_changes(self):
        boms = self.cabinets(self.order())
        first, second = boms
        grid = boms.action_sab_technical_grid()
        change = {'bom_id': first.id, 'key': grid['rows'][0]['key'],
                  'line_id': first.line_ids.id, 'qty': 9}
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_save(grid['version'], [dict(change, bom_id=second.id)])
        review = boms.action_sab_technical_review(grid['version'])
        first.line_ids.write({'quantity': 7})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_save(grid['version'], [change])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms.action_sab_technical_release(grid['version'], first.ids, False, review['review_ids'])
        self.assertEqual((first.line_ids.quantity, second.line_ids.quantity), (7, 6))
        self.assertEqual(set(boms.mapped('state')), {'draft'})

    def test_regeneration_preserves_all_technical_edits_and_record_ids(self):
        order = self.order(); boms = self.cabinets(order)
        row = boms[0].line_ids
        row.write({'quantity': 9, 'note': 'Technically checked'})
        original_id = row.id
        self.cabinets(order)
        self.assertEqual(boms[0].line_ids.id, original_id)
        self.assertEqual(row.quantity, 9)
        self.assertEqual(row.note, 'Technically checked')
        self.assertEqual(len(order.sab_bom_ids), 2)
        row.unlink()
        self.cabinets(order)
        self.assertFalse(boms[0].line_ids)  # Do not refill a work-in-progress list.

    def test_legacy_button_routes_to_single_lists_after_activation(self):
        order = self.order(); boms = self.cabinets(order)
        order.action_generate_sab_bom()
        self.assertEqual(set(order.sab_bom_ids.ids), set(boms.ids))
        self.assertFalse(order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'total'))

    def test_material_substitution_and_quantity_do_not_write_quote_or_catalogue(self):
        order = self.order(); boms = self.cabinets(order)
        quote_lines = order.sab_calculation_line_ids
        before = [(r.id, r.quantity, r.recommended_net_price, r.component_snapshot_ids.ids) for r in quote_lines]
        row = boms[0].line_ids
        row.write({'odoo_product_id': self.replacement.odoo_product_id.id, 'quantity': 11})
        self.assertFalse(row.product_id)
        self.assertEqual(row.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(row.unit_purchase_price, 17)
        self.assertFalse(row.supplier_product_id)
        self.assertEqual(boms[1].line_ids.odoo_product_id, self.product.odoo_product_id)
        self.assertEqual([(r.id, r.quantity, r.recommended_net_price, r.component_snapshot_ids.ids) for r in quote_lines], before)
        self.assertEqual(self.item.product_line_ids.product_id, self.product)
        self.assertEqual(self.item.product_line_ids.quantity, 2)

    def test_legacy_product_selection_keeps_both_identities_consistent(self):
        row = self.cabinets(self.order())[0].line_ids
        row.write({'product_id': self.replacement.id, 'odoo_product_id': self.replacement.odoo_product_id.id})
        self.assertEqual(row.product_id, self.replacement)
        self.assertEqual(row.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(row.unit_purchase_price, 17)

    def test_worklist_nonprocurement_opens_exact_reasoned_revision(self):
        from odoo.exceptions import AccessError
        order = self.order()
        boms = self.cabinets(order)
        original = boms[0].line_ids
        other = boms[1].line_ids
        keep = self.env['sab.project.bom.line'].create({
            'bom_id': boms[0].id, 'odoo_product_id': self.replacement.odoo_product_id.id,
            'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
        })
        boms.action_release()
        package = self.package(order, boms)
        package.action_release_for_purchase()
        req = package.purchase_requirement_ids.filtered(
            lambda row: row.bom_line_id.source_cabinet_line_id == original)
        self.assertEqual(len(req), 1)
        self.assertTrue(req.sab_worklist_can_review_nonprocurement)
        baseline = (package.sab_material_baseline, package.sab_material_release_rows)
        before = (original.quantity, other.quantity, keep.quantity, package.sab_material_revision)
        action = req.action_sab_review_nonprocurement()
        editor = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(action['views'], [(self.env.ref('sab_project.sab_material_edit_form').id, 'form')])
        self.assertEqual(editor.scope_cabinet_id, boms[0])
        self.assertEqual(editor.line_ids.filtered('remove').package_line_id, req.bom_line_id)
        self.assertFalse(editor.confirm_allocation)
        self.assertFalse(editor.reason)
        self.assertEqual((original.quantity, other.quantity, keep.quantity, package.sab_material_revision), before)
        self.assertEqual(req.state, 'open')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            editor.action_apply()
        viewer = self.env['res.users'].create({
            'name': 'Synthetic nonprocurement warehouse',
            'login': 'nonprocurement-warehouse@example.invalid',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('sab_project.group_sab_warehouse').id])],
        })
        with self.assertRaises(AccessError):
            req.with_user(viewer).action_sab_review_nonprocurement()
        reason = 'Synthetische Prüfung: Material entfällt technisch'
        editor.write({'reason': reason, 'confirm_allocation': True})
        editor.action_apply()
        self.assertTrue(original.sab_material_removed)
        self.assertTrue(req.bom_line_id.sab_material_removed)
        self.assertEqual(req.state, 'cancel')
        self.assertFalse(other.sab_material_removed)
        self.assertEqual(other.quantity, before[1])
        self.assertEqual(keep.quantity, before[2])
        self.assertEqual((package.sab_material_baseline, package.sab_material_release_rows), baseline)
        self.assertFalse(package._sab_worklist_scope_issue_ids())
        self.assertTrue(self.env['sab.bom.material.change'].search([
            ('bom_id', '=', package.id), ('reason', '=', reason)], limit=1))
        self.assertNotIn(req, package._sab_worklist_uncovered()[1])
        self.assertFalse(req.sab_worklist_can_review_nonprocurement)
        with self.assertRaises(ValidationError):
            req.action_sab_review_nonprocurement()

    def test_individual_release_marks_ready_but_does_not_release_other_cabinets(self):
        order = self.order(); boms = self.cabinets(order)
        boms[0].action_release()
        self.assertEqual(boms[0].sab_engineering_status, 'ready')
        self.assertTrue(boms[0].sab_technical_released_at)
        self.assertEqual(boms[0].sab_technical_released_by_id, self.env.user)
        self.assertEqual(boms[1].state, 'draft')
        self.assertFalse(order.sab_bom_ids.mapped('purchase_requirement_ids'))

    def test_released_material_is_immutable(self):
        bom = self.cabinets(self.order())[0]; bom.action_release()
        for operation in (
            lambda: bom.line_ids.write({'quantity': 99}),
            lambda: bom.line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id}),
            lambda: bom.line_ids.unlink(),
            lambda: self.env['sab.project.bom.line'].create({'bom_id': bom.id, 'product_id': self.product.id}),
        ):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                operation()

    def test_empty_and_zero_quantity_are_rejected_at_technical_release(self):
        boms = self.cabinets(self.order())
        boms[0].line_ids.unlink()
        boms[1].line_ids.quantity = 0
        for bom in boms:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                bom.action_release()
        self.assertEqual(set(boms.mapped('state')), {'draft'})

    def test_only_selected_green_lists_form_the_package(self):
        order = self.order(); boms = self.cabinets(order)
        boms.action_release()
        boms[0].line_ids.invalidate_recordset()
        package = self.package(order, boms[0])
        self.assertEqual(package.source_cabinet_bom_ids, boms[0])
        self.assertEqual(package.line_ids.quantity, 6)
        self.assertEqual(package.line_ids.source_cabinet_line_id, boms[0].line_ids)
        self.assertEqual(boms[0].sab_handover_package_id, package)
        self.assertFalse(boms[1].sab_handover_package_id)
        self.assertEqual(boms[1].sab_engineering_status, 'ready')
        self.assertFalse(package.purchase_requirement_ids)
        self.assertEqual(package.purchase_release_state, 'not_released')

    def test_summary_uses_engineered_values_not_offer_snapshot(self):
        order = self.order(); boms = self.cabinets(order)
        boms[0].line_ids.quantity = 9
        boms[1].line_ids.quantity = 4
        boms.action_release()
        package = self.package(order, boms)
        self.assertEqual(sum(package.line_ids.mapped('quantity')), 13)
        self.assertEqual(set(package.line_ids.mapped('source_cabinet_bom_id').ids), set(boms.ids))
        self.assertIn('13', package.sab_material_summary)
        self.assertEqual(len(package.line_ids), 2)  # Exact provenance is retained.

    def test_unreleased_list_is_rejected_even_when_optional_legacy_flag_is_false(self):
        order = self.order(); boms = self.cabinets(order)
        boms[0].action_release()
        wizard = self.wizard(order, boms)
        wizard.require_individual_cabinet_release = False
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_create_procurement_package()
        self.assertEqual(boms[1].state, 'draft')

    def test_duplicate_package_is_rejected(self):
        order = self.order(); boms = self.cabinets(order); boms.action_release()
        first = self.package(order, boms[0])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.package(order, boms)
        self.assertEqual(boms[0].sab_handover_package_id, first)
        self.assertFalse(boms[1].sab_handover_package_id)
        self.assertTrue(self.package(order, boms[1]))

    def test_order_and_project_mixing_are_rejected(self):
        first = self.order(); a = self.cabinets(first); a.action_release()
        second = self.order(); b = self.cabinets(second); b.action_release()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.package(first, a | b)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            (a | b).action_combine_released_cabinets()

    def test_explicit_selection_is_not_expanded_by_wizard_defaults(self):
        order = self.order(); boms = self.cabinets(order); boms.action_release()
        action = boms[0].action_combine_released_cabinets()
        wizard = self.env['sab.procurement.package.wizard'].with_context(**action['context']).create({})
        self.assertEqual(wizard.cabinet_bom_ids, boms[0])
        self.assertTrue(wizard.sab_cabinet_first)
        action = order.action_open_procurement_package_wizard()
        blank = self.env['sab.procurement.package.wizard'].with_context(**action['context']).default_get(['order_id', 'cabinet_bom_ids', 'sab_cabinet_first'])
        self.assertEqual(blank['cabinet_bom_ids'], [Command.set([])])

    def test_selection_without_boms_explains_first_step_without_writes(self):
        order = self.order(names=('UV12',))
        tracked = ('sab.project.bom', 'sab.project.bom.line',
                   'sab.procurement.package.wizard', 'sab.purchase.requirement',
                   'purchase.order', 'stock.move')
        before = {name: self.env[name].search_count([]) for name in tracked}
        order_before = order.read(['state', 'sab_offer_release_state', 'write_date'])[0]
        # No savepoint rollback here: accidental writes before the message
        # would remain visible to the assertions below.
        with self.assertRaisesRegex(ValidationError, 'Einzelstücklisten erzeugen / öffnen'):
            order.action_open_procurement_package_wizard()
        self.assertEqual({name: self.env[name].search_count([]) for name in tracked}, before)
        self.assertFalse(order.sab_bom_cabinet_first)
        self.assertFalse(order.sab_bom_ids)
        self.assertEqual(order.read(['state', 'sab_offer_release_state', 'write_date'])[0], order_before)

    def test_selection_with_draft_uv12_explains_technical_release(self):
        order = self.order(names=('UV12',))
        cabinets = self.cabinets(order)
        fields = ['state', 'sab_technical_released_at', 'sab_technical_released_by_id',
                  'sab_handover_package_id', 'write_date']
        before = cabinets.read(fields)
        before_wizards = self.env['sab.procurement.package.wizard'].search_count([])
        with self.assertRaisesRegex(ValidationError, 'UV12') as failure:
            order.action_open_procurement_package_wizard()
        self.assertIn('Technik abschließen und freigeben', str(failure.exception))
        self.assertEqual(cabinets.read(fields), before)
        self.assertEqual(order.sab_bom_ids, cabinets)
        self.assertEqual(self.env['sab.procurement.package.wizard'].search_count([]), before_wizards)
        self.assertFalse(cabinets.purchase_requirement_ids)

    def test_selection_with_ready_cabinet_opens_without_automatic_selection(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].action_release()
        action = order.action_open_procurement_package_wizard()
        self.assertEqual(action['res_model'], 'sab.procurement.package.wizard')
        self.assertEqual(action['context']['default_order_id'], order.id)
        self.assertTrue(action['context']['default_sab_cabinet_first'])
        self.assertEqual(action['context']['default_cabinet_bom_ids'], [Command.set([])])
        self.assertEqual(cabinets[0].state, 'released')
        self.assertEqual(cabinets[1].state, 'draft')
        self.assertEqual(set(order.sab_bom_ids.ids), set(cabinets.ids))
        self.assertFalse(cabinets.mapped('purchase_requirement_ids'))

    def test_selection_with_all_cabinets_grouped_points_to_existing_package(self):
        order = self.order(names=('UV12',))
        cabinets = self.cabinets(order)
        cabinets.action_release()
        package = self.package(order, cabinets)
        before_ids = set(order.sab_bom_ids.ids)
        with self.assertRaisesRegex(ValidationError, 'Stücklisten öffnen'):
            order.action_open_procurement_package_wizard()
        self.assertEqual(set(order.sab_bom_ids.ids), before_ids)
        self.assertEqual(cabinets.sab_handover_package_id, package)
        self.assertEqual(package.purchase_release_state, 'not_released')
        self.assertFalse(package.purchase_requirement_ids)

    def test_selection_keeps_existing_legacy_boms_on_legacy_route(self):
        order = self.order(names=('UV12',))
        order.action_generate_sab_bom()
        cabinets = order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet')
        cabinets.action_release()
        before_ids = set(order.sab_bom_ids.ids)
        action = order.action_open_procurement_package_wizard()
        self.assertEqual(action['res_model'], 'sab.procurement.package.wizard')
        self.assertEqual(action['context']['default_cabinet_bom_ids'], cabinets.ids)
        self.assertFalse(action['context'].get('default_sab_cabinet_first'))
        self.assertFalse(order.sab_bom_cabinet_first)
        self.assertEqual(set(order.sab_bom_ids.ids), before_ids)

    def test_legacy_total_does_not_auto_approve_unchecked_cabinets_in_new_flow(self):
        order = self.order()
        # Simulate existing old documents. They are preserved, not deleted.
        order.action_generate_sab_bom()
        total = order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'total')
        self.assertTrue(total)
        before = total.line_ids.ids
        cabinets = self.cabinets(order)
        self.assertEqual(total.line_ids.ids, before)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            total.action_release()
        self.assertEqual(set(cabinets.mapped('state')), {'draft'})

    def test_direct_cabinet_purchasing_stays_blocked(self):
        bom = self.cabinets(self.order())[0]; bom.action_release()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bom.action_generate_purchase_requirements()

    def test_meta_and_workflow_cannot_be_forged_or_reset(self):
        order = self.order(); bom = self.cabinets(order)[0]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.write({'sab_bom_cabinet_first': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bom.write({'sab_technical_released_by_id': self.env.user.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bom.write({'sab_handover_package_id': bom.id})

    def test_released_list_cannot_receive_a_moved_draft_line(self):
        boms = self.cabinets(self.order()); boms[0].action_release()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            boms[1].line_ids.write({'bom_id': boms[0].id})

    def test_new_generation_has_no_purchase_or_stock_side_effects(self):
        before = self.env['purchase.order'].search_count([])
        cabinets = self.cabinets(self.order()); cabinets.action_release()
        self.package(cabinets[0].order_id, cabinets)
        self.assertEqual(self.env['purchase.order'].search_count([]), before)
        self.assertFalse(cabinets.mapped('purchase_requirement_ids'))

    def test_ui_uses_new_generation_and_exposes_green_selection(self):
        arch = etree.fromstring(self.env['sale.order'].get_view(
            view_id=self.env.ref('sale.view_order_form').id, view_type='form')['arch'].encode())
        self.assertTrue(arch.xpath("//button[@name='action_generate_sab_cabinet_boms']"))
        self.assertFalse(arch.xpath("//button[@name='action_generate_sab_bom']"))
        invisible, = arch.xpath("//button[@name='action_open_procurement_package_wizard']/@invisible")
        self.assertIn('sab_bom_cabinet_first or not sab_bom_count', invisible)
        arch = etree.fromstring(self.env['sab.project.bom'].get_view(
            view_id=self.env.ref('sab_project.view_sab_project_bom_list').id, view_type='list')['arch'].encode())
        self.assertTrue(arch.xpath("//header/button[@name='action_combine_released_cabinets']"))
        self.assertIn('released', arch.get('decoration-success'))

    def test_dashboard_list_preserves_package_columns_and_project_identity(self):
        dashboard = etree.fromstring(self.env['sab.project.bom'].get_view(
            view_id=self.env.ref('sab_project.view_sab_procurement_dashboard_list').id,
            view_type='list')['arch'].encode())
        columns = dashboard.xpath('./field/@name')
        self.assertLess(columns.index('project_id'), columns.index('procurement_reference'))
        for field in ('project_id', 'procurement_reference', 'source_cabinet_count',
                      'purchase_requirement_count', 'picking_user_id', 'purchase_release_state',
                      'sab_material_available_percent', 'sab_material_missing_percent'):
            self.assertEqual(columns.count(field), 1, field)
        self.assertEqual(dashboard.xpath('./field[@name="name"]/@optional'), ['hide'])
        self.assertEqual(self.env.ref('sab_project.sab_procurement_dashboard_menu').name,
                         'Freigegebene Stücklisten')
        self.assertEqual((dashboard.get('action'), dashboard.get('type')),
                         ('action_sab_open_buyer_matrix', 'object'))
        self.assertEqual(dashboard.xpath('./button/@name'),
                         ['action_sab_open_buyer_matrix', 'action_open_procurement_workspace'])
        self.assertTrue(dashboard.xpath('./header/button[@name="action_sab_review_order_costs"]'))
        buttons = dashboard.xpath('./button[@name="action_open_procurement_workspace"]')
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get('string'), 'Details')
        self.assertEqual(buttons[0].get('context'), "{'sab_open_procurement_matrix': True}")
        for name in ('action_sab_procurement_dashboard', 'action_sab_procurement_new_boms'):
            action = self.env.ref('sab_project.' + name)
            self.assertEqual(action.view_mode, 'list,form')
            self.assertIn('procurement', action.domain)
        projects = etree.fromstring(self.env['project.project'].get_view(
            view_id=self.env.ref('sab_project.sab_project_overview_list').id,
            view_type='list')['arch'].encode())
        for field in ('sab_project_reference', 'name', 'partner_id'):
            self.assertTrue(projects.xpath('./field[@name="%s"]' % field))
            self.assertFalse(projects.xpath('./field[@name="%s"]/@optional' % field))
        self.assertEqual(projects.xpath('./field[@name="sab_status"]/@optional'), ['show'])
        self.assertTrue(projects.xpath('./button[@name="action_sab_view_cabinet_delivery_drafts"]'))
        search = etree.fromstring(self.env['sab.project.bom'].get_view(
            view_id=self.env.ref('sab_project.view_sab_procurement_dashboard_search').id,
            view_type='search')['arch'].encode())
        for filter_name in ('picking_mine_open', 'picking_unassigned',
                            'group_picking_user', 'group_picking_state'):
            self.assertEqual(len(search.xpath('//filter[@name=$name]', name=filter_name)), 1)

    def test_purchasing_workspace_waits_for_explicit_handover(self):
        order = self.order(); boms = self.cabinets(order); boms.action_release()
        package = self.package(order, boms)
        self.assertFalse(package.purchase_requirement_ids)
        package._sab_push_to_procurement_workspace()
        self.assertFalse(package.purchase_requirement_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.action_open_procurement_workspace()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.with_context(sab_open_procurement_matrix=True).action_open_procurement_workspace()
        self.assertFalse((package | boms).filtered('sab_handed_over'))
        for xml_id in ('action_sab_procurement_dashboard', 'action_sab_procurement_new_boms'):
            domain = literal_eval(self.env.ref('sab_project.' + xml_id).domain)
            self.assertFalse(package.filtered_domain(domain))
        queue = self.env.ref('sab_project.action_sab_technical_queue')
        self.assertEqual((package | boms).filtered_domain(literal_eval(queue.domain)), package | boms)
        self.assertEqual(package.purchase_release_state, 'not_released')
        self.assertFalse(package.procurement_acknowledged)
        self.assertFalse(package.purchase_requirement_ids)

    def test_explicit_handover_creates_requirements_once_without_supplier_order(self):
        order = self.order(); boms = self.cabinets(order); boms.action_release()
        package = self.package(order, boms)
        before = self.env['purchase.order'].search_count([])
        package.action_release_for_purchase()
        self.assertEqual(package.purchase_release_state, 'released')
        self.assertFalse(package.procurement_acknowledged)
        self.assertTrue(all((package | boms).mapped('sab_handed_over')))
        dashboard = self.env.ref('sab_project.action_sab_procurement_dashboard')
        self.assertEqual(package.filtered_domain(literal_eval(dashboard.domain)), package)
        self.assertEqual(len(package.purchase_requirement_ids), 2)
        ids = set(package.purchase_requirement_ids.ids)
        grouped = package.action_open_procurement_workspace()
        self.assertEqual(grouped['res_model'], 'sab.bom.material.group')
        direct = package.with_context(sab_open_procurement_matrix=True).action_open_procurement_workspace()
        self.assertEqual(direct['res_model'], 'sab.project.bom')
        self.assertEqual(direct['res_id'], package.id)
        self.assertEqual(direct['views'], [(self.env.ref('sab_project.view_sab_project_bom_form').id, 'form')])
        self.assertFalse(direct['context']['sab_open_procurement_matrix'])
        self.assertEqual(set(package.purchase_requirement_ids.ids), ids)
        self.assertEqual(self.env['purchase.order'].search_count([]), before)

    def test_production_material_navigation_is_scoped_to_cabinet(self):
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order()
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(
            boms[0].action_create_production_order()['res_id'])
        package = self.package(order, boms)
        Requirement = self.env['sab.purchase.requirement']
        action = production.action_sab_view_dispatch_material()
        self.assertFalse(Requirement.search(action['domain']))
        package.action_release_for_purchase()
        action = production.action_sab_view_dispatch_material()
        expected = package.purchase_requirement_ids.filtered(
            lambda row: row.source_cabinet_bom_id == boms[0])
        self.assertTrue(expected)
        self.assertEqual(Requirement.search(action['domain']), expected)
        self.assertIn(('bom_id', 'in', package.ids), action['domain'])
        self.assertIn(('bom_line_id.sab_material_removed', '=', False), action['domain'])
        self.assertEqual(action['views'], [(self.env.ref(
            'sab_project.view_sab_production_material_readonly_list').id, 'list')])
        self.assertFalse(action['context']['create'])
        self.assertFalse(action['context']['edit'])
        self.assertFalse(action['context']['delete'])
        other = self.env['sab.production.order'].browse(
            boms[1].action_create_production_order()['res_id'])
        self.assertFalse(Requirement.search(other.action_sab_view_dispatch_material()['domain']) & expected)
        commission = production.action_sab_view_dispatch_commissioning()
        self.assertFalse(self.env['stock.move'].search(commission['domain']))
        self.assertIn(('sab_source_cabinet_bom_id', '=', boms[0].id), commission['domain'])
        self.assertEqual(commission['views'], [(self.env.ref(
            'sab_project.view_sab_production_commission_readonly_list').id, 'list')])

    def test_direct_state_write_cannot_bypass_technical_release(self):
        order = self.order(); bom = self.cabinets(order)[0]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bom.with_context(sab_cabinet_first_release=True).write({'state': 'released'})
        self.assertEqual(bom.state, 'draft')
        bom.action_release()
        self.assertEqual(bom.state, 'released')

    def test_dispatch_release_requires_actual_finished_cabinet(self):
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2')); boms = self.cabinets(order); boms.action_release()
        Production = self.env['sab.production.order']
        first = Production.browse(boms[0].action_create_production_order()['res_id'])
        second = Production.browse(boms[1].action_create_production_order()['res_id'])
        self.assertEqual(first.sab_dispatch_state, 'blocked')
        # No purchasing package exists yet: mandatory material must not vanish
        # from the manufacturing cost review merely because there are no demands.
        self.env.ref('stock.group_stock_user').write({'user_ids': [Command.link(self.env.user.id)]})
        first_cost = first._sab_production_cost_review()
        self.assertEqual(first_cost['required'], 0)
        self.assertEqual(len(first_cost['coverage']), 1)
        self.assertEqual(first_cost['coverage'][0]['source'], boms[0].line_ids.quantity)
        self.assertEqual(first_cost['coverage'][0]['demand'], 0)
        self.assertIn('Keine vollständige Materialdeckung', first.sab_production_cost_overview)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_release_for_dispatch()
        # A mistaken all-skipped cabinet used to be permanently closed while
        # dispatch remained blocked. The order must stay editable instead.
        first.step_ids.action_skip()
        self.assertTrue(first.sab_completion_hint)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_mark_done()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'state': 'done', 'finished_at': fields.Datetime.now()})
        self.assertNotEqual(first.state, 'done')
        self.assertFalse(first.finished_at)
        corrected = first.step_ids.sorted('sequence')[0]
        self.assertTrue(corrected.finished_at)
        corrected.action_sab_reopen_skipped()
        self.assertEqual(corrected.state, 'pending')
        self.assertFalse(corrected.finished_at)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            corrected.action_sab_reopen_skipped()
        corrected.action_done()
        first.action_mark_done()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.step_ids.filtered(lambda row: row.state == 'skipped')[0].action_sab_reopen_skipped()
        self.assertEqual(first.sab_dispatch_state, 'ready')
        self.assertFalse(first.sab_dispatch_approved_at)
        models = ('stock.picking', 'stock.move', 'account.move', 'purchase.order')
        before = {name: self.env[name].search_count([]) for name in models}
        quote_before = order.read(['state', 'amount_total'])[0]
        list_action = self.env.ref('sab_project.action_sab_production_order')
        self.assertEqual(literal_eval(list_action.context)['search_default_open_production'], 1)
        search = etree.fromstring(list_action.search_view_id.arch_db.encode())
        def listed(name='open_production'):
            domain = literal_eval(search.xpath('//filter[@name=$name]', name=name)[0].get('domain'))
            return set(Production.search([('order_id', '=', order.id)] + domain).ids)
        self.assertEqual(listed(), {first.id, second.id})
        self.assertFalse(listed('dispatch_released'))
        first.action_sab_release_for_dispatch()
        self.assertEqual(first.sab_dispatch_state, 'released')
        self.assertEqual(listed(), {second.id})
        self.assertEqual(listed('dispatch_released'), {first.id})
        self.assertEqual(first.sab_dispatch_approved_by_id, self.env.user)
        approval = first.sab_dispatch_approved_at
        self.assertTrue(approval)
        first.action_sab_release_for_dispatch()
        self.assertEqual(first.sab_dispatch_approved_at, approval)
        self.assertEqual(second.sab_dispatch_state, 'blocked')
        self.assertFalse(second.sab_dispatch_approved_at)
        self.assertEqual(first.sab_dispatch_cabinet_name, 'UV1')
        self.assertEqual(second.sab_dispatch_cabinet_name, 'UV2')
        self.assertEqual(first.sab_dispatch_ordered_quantity, boms[0].cabinet_line_id.quantity)
        self.assertEqual(first.sab_dispatch_approved_quantity, first.sab_dispatch_ordered_quantity)
        self.assertEqual(first.sab_dispatch_approved_cabinet_name, 'UV1')
        snapshot = dict(first.sab_dispatch_approved_scope)
        self.assertEqual(snapshot['cabinet_id'], boms[0].cabinet_line_id.id)
        self.assertEqual(snapshot['order_id'], order.id)
        self.assertEqual(snapshot['quantity'], first.sab_dispatch_approved_quantity)
        # Synthetic fixture only: simulate a changed valid ordered count behind the
        # frozen offer guard, then restore it. Never update historical production data.
        cabinet = boms[0].cabinet_line_id
        quantity = cabinet.quantity
        self.env.flush_all()
        try:
            self.env.cr.execute("UPDATE sab_offer_calculation_line SET quantity = %s WHERE id = %s",
                                [quantity + 1, cabinet.id])
            cabinet.invalidate_recordset(['quantity'], flush=False)
            first.invalidate_recordset(['sab_dispatch_state'], flush=False)
            self.assertEqual(first.sab_dispatch_state, 'review')
            self.assertEqual(listed(), {first.id, second.id})
            self.assertEqual(first.sab_dispatch_approved_quantity, quantity)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                first.action_sab_release_for_dispatch()
            self.assertEqual(first.sab_dispatch_approved_scope, snapshot)
        finally:
            self.env.cr.execute("UPDATE sab_offer_calculation_line SET quantity = %s WHERE id = %s",
                                [quantity, cabinet.id])
            cabinet.invalidate_recordset(['quantity'], flush=False)
            first.invalidate_recordset(['sab_dispatch_state'], flush=False)
        self.assertEqual(first.sab_dispatch_state, 'released')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'sab_dispatch_approved_scope': {}})
        original_steps = first.step_ids.ids
        Step = self.env['sab.production.step']
        for values in ({'name': 'SYN forbidden', 'production_order_id': first.id},
                       {'name': 'SYN forbidden default'}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                Step.with_context(default_production_order_id=first.id).create(values)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.step_ids[0].unlink()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.step_ids[0].write({'production_order_id': first.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.step_ids[0].with_context(sab_legacy_migration=True).write({'state': 'pending'})
        extra = Step.create({'name': 'SYN open step', 'production_order_id': second.id})
        extra.unlink()
        self.assertEqual(first.step_ids.ids, original_steps)
        self.assertEqual(first.sab_dispatch_state, 'released')
        self.assertEqual(first.sab_dispatch_approved_at, approval)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_sab_release_for_dispatch()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.unlink()
        action = self.project.action_view_sab_dispatch_releases()
        self.assertEqual(action['res_model'], 'sab.production.order')
        self.assertEqual(set(Production.search(action['domain']).ids), set((first | second).ids))
        self.assertFalse(action['context']['create'])
        self.assertNotIn('search_default_open_production', action['context'])
        self.assertEqual({name: self.env[name].search_count([]) for name in models}, before)
        self.assertEqual(order.read(['state', 'amount_total'])[0], quote_before)

    def test_dispatch_release_fields_cannot_be_forged_and_employee_cannot_approve(self):
        from odoo.exceptions import AccessError
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        bom = self.cabinets(self.order(names=('UV-SYN',)))[0]; bom.action_release()
        Production = self.env['sab.production.order']
        vals = {'name': 'SYN forged', 'bom_id': bom.id}
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            Production.create(dict(vals, sab_dispatch_approved_by_id=self.env.user.id))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            Production.with_context(default_sab_dispatch_approved_by_id=self.env.user.id).create(vals)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            Production.create(dict(vals, sab_dispatch_approved_scope={'quantity': 1}))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            Production.with_context(default_sab_dispatch_approved_scope={'quantity': 1}).create(vals)
        production = Production.browse(bom.action_create_production_order()['res_id'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            production.write({'sab_dispatch_approved_by_id': self.env.user.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            production.write({'sab_dispatch_approved_scope': {'quantity': 1}})
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Versand Mitarbeiter', 'login': 'syn.dispatch.employee@example.invalid',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('sab_project.group_sab_employee').id])],
        })
        self.assertFalse(user.has_group('project.group_project_manager'))
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            production.with_user(user).action_sab_release_for_dispatch()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.project.with_user(user).action_view_sab_dispatch_releases()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.project.with_user(user).action_sab_create_cabinet_delivery_draft()
        self.assertFalse(production.sab_dispatch_approved_at)
        self.assertFalse(production.sab_dispatch_approved_by_id)

    def test_original_batch_exports_each_physical_cabinet(self):
        from io import BytesIO
        from zipfile import ZipFile
        from unittest.mock import patch
        from odoo.exceptions import UserError, AccessError
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'), quantities=(2, 1))
        first, second = self.cabinets(order)
        (first | second).action_release()
        production = self.env['sab.production.order'].browse(first.action_create_production_order()['res_id'])
        other = self.env['sab.production.order'].browse(second.action_create_production_order()['res_id'])
        with self.assertRaises(UserError):
            production.action_sab_original_batch()
        production.action_prepare_production_documents()
        other.action_prepare_production_documents()
        docs = production._sab_original_batch_documents()
        self.assertEqual(docs.mapped('cabinet_instance_no'), [1, 2])
        self.assertEqual(docs.cabinet_bom_id, first)
        action = production.action_sab_original_batch()
        self.assertEqual(action['url'], '/sab/original-folder-batch/%d' % production.id)
        def synthetic_export(doc):
            return ('SYN-%d-%d' % (doc.cabinet_bom_id.id, doc.cabinet_instance_no)).encode()
        with patch.object(type(docs), '_sab_original_export', synthetic_export):
            data = production._sab_original_batch_export()
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ['Schrank-001.zip', 'Schrank-002.zip'])
            self.assertEqual(archive.read('Schrank-001.zip'), synthetic_export(docs[0]))
            self.assertEqual(archive.read('Schrank-002.zip'), synthetic_export(docs[1]))
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN batch reader', 'login': 'syn.batch.reader@example.invalid',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            production.with_user(user).action_sab_original_batch()
        docs[1].unlink()
        with self.assertRaises(UserError):
            production._sab_original_batch_export()

    def test_production_documents_follow_own_cabinet_and_complete_print_selection(self):
        from ..models.sab_production_document import PRODUCTION_DOCUMENT_TYPES
        from ..models.sab_production_document_printing import EXTRA_PRODUCTION_DOCUMENT_TYPES

        order = self.order(names=('UV1', 'UV2'), quantities=(2, 1))
        first, second = self.cabinets(order)
        (first | second).action_release()
        Production = self.env['sab.production.order']
        a, b = [Production.browse(c.action_create_production_order()['res_id'])
                for c in (first, second)]
        expected_types = set(dict(PRODUCTION_DOCUMENT_TYPES + EXTRA_PRODUCTION_DOCUMENT_TYPES))
        for production, cabinet, quantity in ((a, first, 2), (b, second, 1)):
            production.action_prepare_production_documents()
            docs = production.document_ids
            self.assertEqual(docs.mapped('cabinet_bom_id'), cabinet)
            self.assertEqual(len(docs), quantity * len(expected_types))
            self.assertEqual(set(docs.mapped('document_type')), expected_types)
            self.assertEqual(set(docs.mapped('cabinet_instance_no')), set(range(1, quantity + 1)))
            production.action_prepare_production_documents()
            self.assertEqual(production.document_ids, docs)
        Document = self.env['sab.production.document']
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            Document.create({'production_order_id': a.id, 'cabinet_bom_id': second.id,
                             'document_type': 'run_card', 'cabinet_instance_no': 1})
        Wizard = self.env['sab.production.print.wizard'].with_context(
            default_production_order_id=a.id, active_id=a.id)
        wizard = Wizard.create(Wizard.default_get(['production_order_id', 'line_ids']))
        self.assertEqual(len(wizard.line_ids), 2)
        self.assertEqual(wizard.line_ids.mapped('cabinet_bom_id'), first)
        # A partially populated dialog must refresh both physical cabinets.
        wizard.line_ids.filtered(lambda line: line.cabinet_instance_no == 2).unlink()
        wizard.action_select_all()
        self.assertEqual(len(wizard.line_ids), 2)
        self.assertEqual(len(wizard._selected_documents()), 20)
        wizard.action_clear_all()
        row = wizard.line_ids.filtered(lambda line: line.cabinet_instance_no == 1)
        row.write({'print_run_card': True, 'print_nameplate': True})
        self.assertEqual(len(wizard._selected_documents()), 2)
        missing = a.document_ids.filtered(lambda d: d.cabinet_instance_no == 1
                                          and d.document_type == 'nameplate')
        missing.unlink()
        with self.assertRaisesRegex(ValidationError, 'fehlt'), self.env.cr.savepoint():
            wizard.action_print_selected()
        a.action_prepare_production_documents()
        self.assertEqual(len(wizard._selected_documents()), 2)
        foreign_row = self.env['sab.production.print.wizard.line'].create({
            'wizard_id': wizard.id, 'cabinet_bom_id': second.id,
            'cabinet_instance_no': 1, 'print_run_card': True})
        with self.assertRaisesRegex(ValidationError, 'Schrankzuordnung'), self.env.cr.savepoint():
            wizard.action_print_selected()
        foreign_row.unlink()
        self.assertEqual(len(wizard._selected_documents()), 2)

    def test_production_test_records_individual_results_and_print_data(self):
        from ..models.sab_production_document import PRODUCTION_TEST_CHECK_CODES

        order = self.order(names=('UV-SYN-PROTOCOL',), quantities=(2,))
        cabinet = self.cabinets(order)[0]
        cabinet.action_release()
        production = self.env['sab.production.order'].browse(
            cabinet.action_create_production_order()['res_id'])
        production.action_prepare_production_documents()
        docs = production.document_ids.filtered(lambda d: d.document_type == 'production_test')
        first = docs.filtered(lambda d: d.cabinet_instance_no == 1)
        second = docs.filtered(lambda d: d.cabinet_instance_no == 2)
        self.assertEqual(len(PRODUCTION_TEST_CHECK_CODES), 25)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        plate = production.document_ids.filtered(
            lambda d: d.document_type == 'nameplate' and d.cabinet_instance_no == 1)
        plate.action_assign_cabinet_serial()
        self.assertTrue(first.sab_cabinet_serial)
        self.assertEqual(first.sab_cabinet_serial, plate.sab_cabinet_serial)
        self.assertFalse(second.sab_cabinet_serial)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_mark_completed()
        values = {'inspector_name': 'SYN-Pruefer-315',
                  'inspection_date': '2026-12-24',
                  'sab_test_device_reference': 'SYN-Geraet-315',
                  'sab_test_measurement_status': 'recorded',
                  'test_voltage': 500, 'insulation_resistance': 250,
                  'protective_conductor_resistance': 0}
        # Use the database date rather than a fixed future date on other runners.
        from odoo import fields
        values['inspection_date'] = fields.Date.context_today(first)
        values.update({'sab_test_%s_result' % code: 'iO' for code in PRODUCTION_TEST_CHECK_CODES})
        values['sab_test_1_0_result'] = 'niO'
        first.write(values)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'state': 'completed'})
        self.assertEqual(first.state, 'draft')
        first.write({'sab_test_1_0_note': 'SYN-Abweichung-315'})
        first.action_mark_completed()
        self.assertEqual(first.state, 'completed')
        self.assertEqual(second.state, 'draft')
        second.action_mark_printed()
        self.assertEqual(second.state, 'draft')
        self.assertTrue(second.sab_print_marked_at)
        first.action_mark_printed()
        self.assertEqual(first.state, 'completed')
        self.assertTrue(first.sab_print_marked_at)
        for invalid in (
            {'sab_test_1_0_note': False}, {'test_voltage': 0},
            {'sab_test_device_reference': False}, {'inspector_name': False},
            {'state': 'printed'}, {'state': 'draft'}, {'document_type': 'nameplate'},
        ):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                first.write(invalid)
        self.assertEqual(first.state, 'completed')
        self.assertEqual(first.sab_test_1_0_note, 'SYN-Abweichung-315')
        self.assertFalse(second.sab_test_1_0_result)
        report = self.env.ref('sab_project.action_report_sab_production_test_studio')
        html = self.env['ir.actions.report']._render_qweb_html(report.report_name, first.ids)[0]
        from lxml import html as lxml_html
        tree = lxml_html.fromstring(html)
        body = tree.text_content()
        self.assertIn('SYN-Pruefer-315', body)
        self.assertIn(first.sab_cabinet_serial, body)
        self.assertIn('SYN-Geraet-315', body)
        self.assertIn('SYN-Abweichung-315', body)
        self.assertIn('niO', body)
        row = tree.xpath("//tr[td[normalize-space(.)='1.0']]")[0]
        self.assertEqual(row.xpath('./td[3]')[0].text_content().strip(), 'niO')
        self.assertTrue(tree.xpath("//tr[td[contains(., 'Ergebnis Rpe:')]]/td[2][contains(., '0')]"))
        blank = self.env['ir.actions.report']._render_qweb_html(report.report_name, second.ids)[0]
        blank_body = lxml_html.fromstring(blank).text_content()
        self.assertNotIn('SYN-Pruefer-315', blank_body)
        self.assertNotIn('SYN-Abweichung-315', blank_body)
        conformities = production.document_ids.filtered(lambda d: d.document_type == 'conformity')
        conf_first = conformities.filtered(lambda d: d.cabinet_instance_no == 1)
        conf_second = conformities.filtered(lambda d: d.cabinet_instance_no == 2)
        proof = conf_first._sab_conformity_protocol_evidence()
        self.assertEqual(proof['production_test']['checks']['1_0']['result'], 'niO')
        self.assertEqual(proof['production_test']['inspector'], 'SYN-Pruefer-315')
        self.assertFalse(conf_second._sab_conformity_protocol_evidence()['production_test']['checks'])
        for report_id in ('action_report_sab_conformity_studio', 'action_report_sab_production_documents'):
            conformity_report = self.env.ref('sab_project.' + report_id)
            content = self.env['ir.actions.report']._render_qweb_html(conformity_report.report_name, conf_first.ids)[0]
            page_tree = lxml_html.fromstring(content)
            pages = page_tree.xpath("//div[@class='sab-conf-page']")
            self.assertEqual(len(pages), 6, report_id)
            for page in pages:
                self.assertIn('keine Konformitätsfreigabe', page.text_content(), report_id)
            self.assertIn('SYN-Pruefer-315', page_tree.text_content())
            self.assertIn(first.sab_cabinet_serial, page_tree.text_content())
            row = page_tree.xpath("//tr[td[normalize-space(.)='1.0']]")[0]
            self.assertEqual(row.xpath('./td[3]')[0].text_content().strip(), 'niO')
            self.assertIn('SYN-Abweichung-315', row.xpath('./td[4]')[0].text_content())
            other_content = self.env['ir.actions.report']._render_qweb_html(conformity_report.report_name, conf_second.ids)[0]
            other_tree = lxml_html.fromstring(other_content)
            self.assertEqual(len(other_tree.xpath("//div[@class='sab-conf-page']")), 6, report_id)
            self.assertNotIn('SYN-Abweichung-315', other_tree.text_content())
        # Folder labels still dispatch to their own template, never conformity.
        folder = production.document_ids.filtered(
            lambda d: d.document_type == 'folder_label' and d.cabinet_instance_no == 1)[:1]
        self.assertTrue(folder)
        folder_report = self.env.ref('sab_project.action_report_sab_production_documents')
        folder_content = self.env['ir.actions.report']._render_qweb_html(folder_report.report_name, folder.ids)[0]
        folder_tree = lxml_html.fromstring(folder_content)
        self.assertFalse(folder_tree.xpath("//div[@class='sab-conf-page']"))
        self.assertNotIn('keine Konformitätsfreigabe', folder_tree.text_content())
        final_doc = production.document_ids.filtered(
            lambda d: d.document_type == 'final_inspection' and d.cabinet_instance_no == 1)
        final_doc.write({'inspector_name': 'SYN-Endpruefer-315',
                         'inspection_date': fields.Date.context_today(final_doc)})
        final_report = self.env.ref('sab_project.action_report_sab_final_inspection_studio')
        final_html = final_report._render_qweb_html(final_report.report_name, final_doc.ids)[0]
        self.assertIn('SYN-Endpruefer-315', lxml_html.fromstring(final_html).text_content())
        # Closed evidence is immutable, even when the changed result would be valid.
        self.assertTrue(first.sab_protocol_completed_at)
        self.assertEqual(first.sab_protocol_completed_by_id, self.env.user)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'sab_test_1_0_result': 'iO'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.unlink()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'sab_protocol_header_snapshot': {}})
        old_date = first.delivery_date
        from datetime import timedelta
        production.project_id.write({'sab_delivery_date': (old_date or fields.Date.context_today(first)) + timedelta(days=14)})
        self.assertEqual(first.delivery_date, old_date)
        self.assertNotEqual(second.delivery_date, old_date)
        repeat = self.env[first._name].browse(first.action_start_reinspection()['res_id'])
        self.assertEqual(repeat.sab_protocol_revision, 2)
        self.assertEqual(repeat.sab_previous_protocol_id, first)
        self.assertEqual(repeat.state, 'draft')
        self.assertFalse(repeat.inspector_name)
        self.assertFalse(repeat.sab_test_1_0_result)
        self.assertEqual(repeat.sab_cabinet_serial, first.sab_cabinet_serial)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            repeat.unlink()
        self.assertFalse(repeat.sab_print_marked_at)
        self.assertEqual(first.action_start_reinspection()['res_id'], repeat.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            repeat.write({'cabinet_instance_no': 2})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            repeat.write({'sab_protocol_revision': 10})
        self.assertEqual(first.sab_test_1_0_result, 'niO')
        pending_proof = conf_first._sab_conformity_protocol_evidence()['production_test']
        self.assertFalse(pending_proof['checks'])
        self.assertIn('Prüfstand 2', pending_proof['summary'])
        self.assertIn('nicht abgeschlossen', pending_proof['summary'])
        production.action_prepare_production_documents()
        self.assertEqual(len(production.document_ids.filtered(
            lambda d: d.document_type == 'production_test' and d.cabinet_instance_no == 1)), 2)
        wizard = self.env['sab.production.print.wizard'].with_context(
            default_production_order_id=production.id).create({})
        wizard.line_ids.filtered(lambda l: l.cabinet_instance_no == 1).write({'print_production_test': True})
        self.assertEqual(wizard._selected_documents(), repeat)

    def test_final_inspection_records_each_check_and_prints_per_instance(self):
        from odoo import fields
        from lxml import html as lxml_html
        from ..models.sab_production_document import FINAL_INSPECTION_CHECK_CODES

        order = self.order(names=('UV-SYN-ENDKONTROLLE',), quantities=(2,))
        cabinet = self.cabinets(order)[0]
        cabinet.action_release()
        production = self.env['sab.production.order'].browse(
            cabinet.action_create_production_order()['res_id'])
        production.action_prepare_production_documents()
        docs = production.document_ids.filtered(lambda d: d.document_type == 'final_inspection')
        first = docs.filtered(lambda d: d.cabinet_instance_no == 1)
        second = docs.filtered(lambda d: d.cabinet_instance_no == 2)
        self.assertEqual(len(FINAL_INSPECTION_CHECK_CODES), 20)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_mark_completed()
        values = {'inspector_name': 'SYN-Endpruefer-316',
                  'inspection_date': fields.Date.context_today(first)}
        for code in FINAL_INSPECTION_CHECK_CODES:
            values['sab_final_%s_result' % code] = 'iO'
            values['sab_final_%s_initials' % code] = 'SY316'
        values['sab_final_1_0_result'] = 'niO'
        values['sab_final_3_7_result'] = 'nr'
        values['sab_final_3_7_initials'] = False
        first.write(values)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'state': 'completed'})
        first.write({'sab_final_1_0_note': 'SYN-Abweichung-316',
                     'sab_final_3_7_note': 'SYN-Nicht-anwendbar-316'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_mark_completed()
        first.write({'sab_final_3_7_initials': 'XY316'})
        first.action_mark_completed()
        self.assertEqual(first.state, 'completed')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'sab_final_3_7_result': False})
        self.assertEqual(first.sab_final_3_7_result, 'nr')
        self.assertEqual(second.state, 'draft')
        first.action_mark_printed()
        self.assertEqual(first.state, 'completed')
        self.assertTrue(first.sab_print_marked_at)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'state': 'printed'})
        # Legacy printed blank templates are still fillable and can be completed.
        second.write({'state': 'printed'})
        second_values = dict(values, sab_final_1_0_note='SYN Zweitprüfung',
                             sab_final_3_7_note='SYN Nicht anwendbar',
                             sab_final_3_7_initials='XY317')
        second_values.update({'sab_final_%s_initials' % code: 'SECOND317' for code in FINAL_INSPECTION_CHECK_CODES})
        second.write(second_values)
        second.action_mark_completed()
        self.assertEqual(second.state, 'completed')
        self.assertEqual(first.sab_final_1_0_note, 'SYN-Abweichung-316')
        # Keep the second report free of first-instance marks.
        self.assertEqual(second.sab_final_1_0_note, 'SYN Zweitprüfung')
        report = self.env.ref('sab_project.action_report_sab_final_inspection_studio')
        html = self.env['ir.actions.report']._render_qweb_html(report.report_name, first.ids)[0]
        tree = lxml_html.fromstring(html)
        row = tree.xpath("//tr[td[normalize-space(.)='1.0']]")[0]
        self.assertIn('SY316', row.xpath('./td[3]')[0].text_content())
        self.assertIn('niO', row.xpath('./td[3]')[0].text_content())
        self.assertIn('SYN-Abweichung-316', row.xpath('./td[4]')[0].text_content())
        row = tree.xpath("//tr[td[normalize-space(.)='3.7']]")[0]
        self.assertIn('XY316', row.xpath('./td[3]')[0].text_content())
        self.assertIn('nr', row.xpath('./td[3]')[0].text_content())
        self.assertIn('SYN-Nicht-anwendbar-316', row.xpath('./td[4]')[0].text_content())
        blank = self.env['ir.actions.report']._render_qweb_html(report.report_name, second.ids)[0]
        self.assertNotIn('SY316', lxml_html.fromstring(blank).text_content())
        self.assertNotIn('SYN-Abweichung-316', lxml_html.fromstring(blank).text_content())
        repeat = self.env[first._name].browse(first.action_start_reinspection()['res_id'])
        self.assertEqual(repeat.sab_protocol_revision, 2)
        self.assertFalse(repeat.sab_final_1_0_result)
        self.assertFalse(repeat.sab_final_1_0_initials)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            repeat.action_mark_completed()
        self.assertEqual(first.sab_final_1_0_result, 'niO')
        self.assertEqual(second.sab_protocol_revision, 1)
        self.assertIn('Prüfstand 2', repeat._sab_pdf_filename())

    def test_delivery_entry_from_specific_confirmed_order(self):
        from odoo.exceptions import AccessError
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        first = self.order(names=('UV1',))
        second = self.order(names=('UV2',))
        for order in (first, second):
            bom = self.cabinets(order)[0]
            bom.action_release()
            bom.action_create_production_order()
        action = self.project.action_sab_create_cabinet_delivery_draft()
        project_wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertFalse(project_wizard.order_id)
        self.assertFalse(project_wizard.line_ids)
        self.assertFalse(project_wizard.order_fixed)
        project_wizard.order_id = second
        project_wizard.action_reload_cabinets()
        self.assertEqual(project_wizard.line_ids.mapped('cabinet_name'), ['UV2'])
        project_wizard.order_id = first
        project_wizard.action_reload_cabinets()
        self.assertEqual(project_wizard.line_ids.mapped('cabinet_name'), ['UV1'])
        for order, label in ((first, 'UV1'), (second, 'UV2')):
            self.assertTrue(order.sab_can_create_order_cabinet_delivery)
            action = order.action_sab_create_order_cabinet_delivery()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.project_id, self.project)
            self.assertEqual(wizard.order_id, order)
            self.assertTrue(wizard.order_fixed)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.order_id = second if order == first else first
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.order_fixed = False
            self.assertEqual(wizard.order_id, order)
            self.assertEqual(wizard.line_ids.mapped('cabinet_name'), [label])
            self.assertFalse(wizard.line_ids.available_quantity)
            self.assertFalse(wizard.picking_id)
        draft = self.env['sale.order'].create({'partner_id': self.partner.id,
            'sab_project_id': self.project.id, 'sab_calculation_source': 'schematic'})
        self.assertFalse(draft.sab_can_create_order_cabinet_delivery)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            draft.action_sab_create_order_cabinet_delivery()
        other_project = self.env['project.project'].create({'name': 'SYN anderes Lieferprojekt'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            other_project._sab_open_cabinet_delivery_wizard(order=first)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Versand nur Lager', 'login': 'syn.dispatch.stock.only@example.invalid',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('stock.group_stock_user').id])],
        })
        self.assertFalse(user.has_group('project.group_project_manager'))
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            first.with_user(user).action_sab_create_order_cabinet_delivery()

    def test_delivery_selection_includes_cabinets_without_production(self):
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'), quantities=(2, 3))
        def selection():
            action = order.action_sab_create_order_cabinet_delivery()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            return wizard, {line.cabinet_name: line for line in wizard.line_ids}
        wizard, rows = selection()
        self.assertEqual(set(rows), {'UV1', 'UV2'})
        for name, quantity in (('UV1', 2), ('UV2', 3)):
            row = rows[name]
            self.assertFalse(row.production_id)
            self.assertEqual(row.cabinet_line_id.description, name)
            self.assertEqual(row.ordered_quantity, quantity)
            self.assertEqual(row.open_quantity_display, str(quantity))
            self.assertEqual(row.delivery_status, 'Keine sichtbare Einzelstückliste')
            self.assertEqual(row.available_quantity, 0)
            source_action = row.action_sab_open_cabinet_source()
            self.assertEqual((source_action['res_model'], source_action['res_id']), ('sale.order', order.id))
        self.assertFalse(wizard.picking_id)
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(
            boms[0].action_create_production_order()['res_id'])
        wizard, rows = selection()
        self.assertEqual(set(rows), {'UV1', 'UV2'})
        self.assertEqual(rows['UV1'].production_id, production)
        self.assertEqual(rows['UV2'].delivery_status, 'Kein sichtbarer Fertigungsauftrag')
        self.assertFalse(rows['UV2'].eligible_product_ids)
        uv1_source = rows['UV1'].action_sab_open_cabinet_source()
        uv2_source = rows['UV2'].action_sab_open_cabinet_source()
        self.assertEqual((uv1_source['res_model'], uv1_source['res_id']), ('sab.production.order', production.id))
        self.assertEqual((uv2_source['res_model'], uv2_source['res_id']), ('sab.project.bom', boms[1].id))
        self.assertFalse(wizard.picking_id)
        with self.assertRaisesRegex(ValidationError, 'Fertigungsauftrag'), self.env.cr.savepoint():
            rows['UV2'].quantity = 1
            wizard.action_create_delivery_draft()
        self.assertFalse(wizard.picking_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            rows['UV2'].action_sab_view_cabinet_documents()

    def test_production_wallboard_readonly_scope(self):
        from datetime import timedelta
        from odoo import fields
        from odoo.exceptions import AccessError
        self.project.sab_delivery_date = fields.Date.context_today(self.project) - timedelta(days=1)
        order = self.order(names=('MON-UV1', 'MON-UV2'), quantities=(2, 3))
        boms = self.cabinets(order)
        boms.action_release()
        Production = self.env['sab.production.order']
        production = Production.browse(boms[0].action_create_production_order()['res_id'])
        group = self.env.ref('sab_project.group_sab_production_wallboard')
        internal = self.env.ref('base.group_user')
        Users = self.env['res.users'].with_context(no_reset_password=True)
        reader = Users.create({
            'name': 'SYN Fertigungsmonitor', 'login': 'syn-wallboard@example.invalid',
            'company_id': self.env.company.id,
            'company_ids': [Command.set([self.env.company.id])],
            'group_ids': [Command.set([internal.id, group.id])],
        })
        outsider = Users.create({
            'name': 'SYN ohne Fertigungsmonitor', 'login': 'syn-no-wallboard@example.invalid',
            'company_id': self.env.company.id,
            'company_ids': [Command.set([self.env.company.id])],
            'group_ids': [Command.set([internal.id])],
        })
        with self.assertRaises(AccessError):
            Production.with_user(outsider).sab_wallboard_snapshot()
        with self.assertRaises(AccessError):
            production.with_user(reader).check_access('write')
        snapshot = Production.with_user(reader).sab_wallboard_snapshot()
        admin = Users.create({
            'name': 'SYN Monitor Administrator', 'login': 'syn-wallboard-admin@example.invalid',
            'company_id': self.env.company.id,
            'company_ids': [Command.set([self.env.company.id])],
            'group_ids': [Command.set([internal.id, self.env.ref('base.group_system').id])],
        })
        menu = self.env.ref('sab_project.sab_production_wallboard_menu')
        Menu = self.env['ir.ui.menu']
        self.assertIn(menu.id, Menu.with_user(admin)._visible_menu_ids())
        self.assertIn(menu.id, Menu.with_user(reader)._visible_menu_ids())
        self.assertNotIn(menu.id, Menu.with_user(outsider)._visible_menu_ids())
        cabinet_ids = order.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'cabinet').ids
        admin_rows = [r for r in Production.with_user(admin).sab_wallboard_snapshot()['rows'] if r['key'] in cabinet_ids]
        self.assertEqual(admin_rows, [r for r in snapshot['rows'] if r['key'] in cabinet_ids])
        rows = {r['cabinet']: r for r in snapshot['rows'] if r['key'] in cabinet_ids}
        self.assertEqual(set(rows), {'MON-UV1', 'MON-UV2'})
        self.assertEqual(rows['MON-UV1']['production'], 'Geplant')
        self.assertEqual(rows['MON-UV1']['open'], 2)
        self.assertEqual(rows['MON-UV1']['due'], 'late')
        self.assertEqual(rows['MON-UV2']['production'], 'Nicht angelegt')
        self.assertEqual(rows['MON-UV2']['open'], 3)
        self.assertNotIn('price', rows['MON-UV1'])
        self.assertEqual(production.state, 'planned')
        self.project.sab_delivery_date = fields.Date.context_today(self.project) + timedelta(days=31)
        snapshot = Production.with_user(reader).sab_wallboard_snapshot()
        self.assertFalse(any(r['key'] in cabinet_ids for r in snapshot['rows']))

    def test_production_overview_cabinet_status(self):
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order()
        boms = self.cabinets(order)
        boms.action_release()
        Production = self.env['sab.production.order']
        first, second = [Production.browse(bom.action_create_production_order()['res_id']) for bom in boms]
        self.assertIn(first.step_ids[0].name, first.sab_current_step_label)
        self.assertFalse(first.sab_material_availability_known)
        self.assertTrue(first.sab_material_availability_label)
        package = self.package(order, boms)
        package.action_release_for_purchase()
        self.assertTrue(first.sab_material_availability_known)
        self.assertEqual(first.sab_material_availability_percent, 0)
        requirement = package.purchase_requirement_ids.filtered(lambda req: req.source_cabinet_bom_id == boms[0])
        self.assertEqual(requirement.quantity, 6)
        Movement = self.env['sab.stock.movement'].sudo()
        product = requirement._movement_product_values()
        Movement.create(dict(product, movement_type='receipt', quantity=6, unit=requirement.unit, unit_cost=10))
        values = dict(product, unit=requirement.unit, project_id=self.project.id,
                      purchase_requirement_id=requirement.id, source_cabinet_bom_id=boms[0].id)
        Movement.create(dict(values, movement_type='reserve', quantity=3))
        self.assertEqual(first.sab_material_availability_percent, 50)
        self.assertEqual(first.sab_material_availability_label, '50 %')
        self.assertTrue(second.sab_material_availability_known)
        self.assertEqual(second.sab_material_availability_percent, 0)
        self.assertEqual(package.sab_material_available_percent, 25)
        Movement.create(dict(values, movement_type='release', quantity=3))
        Movement.create(dict(values, movement_type='issue', quantity=3))
        self.assertEqual(first.sab_material_availability_percent, 50)
        Movement.create(dict(values, movement_type='reserve', quantity=3))
        self.assertEqual(first.sab_material_availability_percent, 100)
        # A formally linked requirement with rejected provenance must not make
        # the production list claim that all material is available.
        from unittest.mock import patch
        fields_to_refresh = ['sab_material_availability_percent',
                             'sab_material_availability_known', 'sab_material_availability_label']
        with patch.object(type(requirement), '_sab_check_bom_source',
                          side_effect=ValidationError('SYN Herkunft nicht nachweisbar')):
            first.invalidate_recordset(fields_to_refresh)
            self.assertFalse(first.sab_material_availability_known)
            self.assertNotEqual(first.sab_material_availability_label, '100 %')
        first.invalidate_recordset(fields_to_refresh)
        self.assertTrue(first.sab_material_availability_known)
        self.assertEqual(first.sab_material_availability_percent, 100)
        self.assertEqual(second.sab_material_availability_percent, 0)
        first.action_start()
        step = first.step_ids[1]
        step.write({'state': 'in_progress'})
        self.assertEqual(first.sab_current_step_label, step.name)
        step.write({'state': 'paused'})
        self.assertIn(step.name, first.sab_current_step_label)
        self.assertNotEqual(first.sab_current_step_label, step.name)

    def test_production_cost_requires_exact_cabinet_sources(self):
        from unittest.mock import patch
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order()
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(
            boms[0].action_create_production_order()['res_id'])
        package = self.package(order, boms)
        package.action_release_for_purchase()
        requirement = package.purchase_requirement_ids.filtered(
            lambda row: row.source_cabinet_bom_id == boms[0])
        self.assertTrue(requirement)
        valid = production._sab_production_cost_review()
        self.assertFalse(valid['coverage'])
        self.assertFalse(valid['source_review'])
        self.assertFalse(valid['review'])
        self.assertGreater(valid['open'], 0)
        with patch.object(type(requirement), '_sab_check_bom_source',
                          side_effect=ValidationError('SYN Herkunft nicht nachweisbar')):
            invalid = production._sab_production_cost_review()
            self.assertFalse(invalid['coverage'])  # Aggregate quantities still match.
            self.assertTrue(invalid['source_review'])
            self.assertTrue(invalid['review'])
            self.assertIsNone(invalid['native'])
            self.assertIsNone(invalid['ledger'])
            production.invalidate_recordset(['sab_production_cost_overview'])
            self.assertIn('Materialherkunft prüfen', production.sab_production_cost_overview)
        production.invalidate_recordset(['sab_production_cost_overview'])
        self.assertFalse(production._sab_production_cost_review()['source_review'])

    def test_production_wallboard_cabinet_dates(self):
        from datetime import timedelta

        manager = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Monitor Termine', 'login': 'syn-wall-dates@example.invalid',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('project.group_project_manager').id])],
        })
        Production = self.env['sab.production.order']
        board = Production.with_user(manager)
        today = fields.Date.context_today(board)
        yesterday = today - timedelta(days=1)
        limit = today + timedelta(days=30)
        self.project.sab_delivery_date = limit + timedelta(days=1)
        boms = self.cabinets(self.order(names=('SYN Früh', 'SYN Spät', 'SYN Ungeplant')))
        boms.action_release()
        first, second, third = [bom.cabinet_line_id.id for bom in boms]
        early, late = [Production.browse(bom.action_create_production_order()['res_id'])
                       for bom in boms[:2]]
        early.write({'delivery_date': fields.Date.to_string(yesterday)})
        late.write({'delivery_date': fields.Date.to_string(limit + timedelta(days=2))})

        def dates():
            snapshot = board.sab_wallboard_snapshot()
            rows = [r for r in snapshot['rows'] if r['key'] in (first, second, third)]
            self.assertEqual(set(snapshot['controls']) & {str(first), str(second), str(third)},
                             {str(row['key']) for row in rows})
            return [(row['key'], row['deadline'], row['due']) for row in rows]

        overdue = (first, fields.Date.to_string(yesterday), 'late')
        unplanned = (third, fields.Date.to_string(today), 'today')
        last_day = (second, fields.Date.to_string(limit), 'planned')
        self.assertEqual(dates(), [overdue])
        self.project.sab_delivery_date = today
        self.assertEqual(dates(), [overdue, unplanned])
        late.write({'delivery_date': fields.Date.to_string(limit)})
        self.assertEqual(dates(), [overdue, unplanned, last_day])
        self.project.sab_delivery_date = False
        self.assertEqual(dates(), [overdue, last_day, (third, '', 'missing')])

    def test_production_wallboard_selection(self):
        from odoo.exceptions import AccessError

        def board(login, *roles):
            user = self.env['res.users'].with_context(no_reset_password=True).create({
                'name': 'SYN ' + login, 'login': login + '@example.invalid',
                'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
                'group_ids': [Command.set([self.env.ref(role).id for role in ('base.group_user', *roles)])],
            })
            return self.env['sab.production.order'].with_user(user)

        self.project.sab_delivery_date = fields.Date.context_today(self.project)
        order = self.order(names=('SYN MON-1', 'SYN MON-2'))
        boms = self.cabinets(order)
        boms.action_release()
        job = self.env['sab.production.order'].browse(boms[0].action_create_production_order()['res_id'])
        first, second = [b.cabinet_line_id.id for b in boms]
        display = board('syn-wall-view', 'sab_project.group_sab_production_wallboard')
        manager = board('syn-wall-manage', 'sab_project.group_sab_wallboard_manager')
        lead = board('syn-wall-project', 'project.group_project_manager')

        def keys(model, hidden=False):
            return {r['key'] for r in model.sab_wallboard_snapshot(hidden)['rows']} & {first, second}

        self.assertEqual(keys(display), {first, second})
        self.assertFalse(display.sab_wallboard_snapshot()['controls'])
        with self.assertRaises(AccessError):
            display.sab_wallboard_snapshot(True)
        with self.assertRaises(AccessError):
            display.sab_wallboard_set_hidden([first], True, True)
        with self.assertRaises(AccessError):
            display.sab_wallboard_finish(first, job.id, True)
        with self.assertRaises(ValidationError):
            manager.sab_wallboard_finish(first, job.id, True)
        with self.assertRaises(ValidationError):
            manager.sab_wallboard_set_hidden([first], True)
        for invalid in ([first, first], [first, 2**31], [True], []):
            with self.assertRaises(ValidationError):
                manager.sab_wallboard_set_hidden(invalid, True, True)
        controls = lead.sab_wallboard_snapshot()['controls']
        self.assertEqual(controls[str(first)]['finish_id'], job.id)
        self.assertEqual(controls[str(first)]['project_id'], controls[str(second)]['project_id'])
        manager.sab_wallboard_set_hidden([first, second], True, True)
        self.assertFalse(keys(display))
        self.assertEqual(keys(lead, True), {first, second})
        with self.assertRaises(ValidationError):
            lead.sab_wallboard_finish(first, job.id, True)
        lead.sab_wallboard_set_hidden([first], False, True)
        self.assertEqual(keys(display), {first})
        self.assertEqual(keys(manager, True), {second})
        with self.assertRaises(ValidationError):
            lead.sab_wallboard_set_hidden([first, second], False, True)
        manager.sab_wallboard_set_hidden([second], False, True)
        self.assertEqual(keys(display), {first, second})
        self.assertEqual((job.state, order.state), ('planned', 'sale'))
        self.assertFalse(boms[1].production_order_ids)
        with self.assertRaisesRegex(ValidationError, 'Fertigungsschritte'):
            lead.sab_wallboard_finish(first, job.id, True)
        job.step_ids.sorted('sequence')[0].action_done()
        for step in job.step_ids.filtered(lambda row: row.state != 'done'):
            step.action_skip()
        with self.assertRaises(ValidationError):
            lead.sab_wallboard_finish(second, job.id, True)
        with self.assertRaises(ValidationError):
            lead.sab_wallboard_finish(first, job.id, False)
        lead.sab_wallboard_finish(first, job.id, True)
        self.assertEqual(job.state, 'done')
        self.assertFalse(job.sab_dispatch_approved_at)
        self.assertIn(first, keys(display))
        # Completion and dispatch approval are separate decisions. Reproduce
        # both users' permissions independently of any default local sales ACL.
        # Only the synthetic dispatcher has the additional inventory role.
        approver = board('syn-wall-approval', 'project.group_project_manager', 'stock.group_stock_user')
        self.env['ir.rule'].create({
            'name': 'SYN Production lead without sales order access',
            'model_id': self.env.ref('sale.model_sale_order').id,
            'domain_force': f"[('id', '=', 0)] if user.id == {lead.env.uid} else []",
        })
        with self.assertRaises(AccessError):
            order.with_user(lead.env.user).check_access('read')
        order.with_user(approver.env.user).check_access('read')
        self.env.invalidate_all()
        open_job = [('id', '=', job.id), ('sab_dispatch_state', '!=', 'released')]
        self.assertEqual(lead.search(open_job).ids, job.ids)
        self.assertEqual(lead.browse(job.id).sab_dispatch_state, 'blocked')
        self.assertEqual(approver.browse(job.id).sab_dispatch_state, 'ready')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            lead.browse(job.id).action_sab_release_for_dispatch()
        self.assertFalse(job.sab_dispatch_approved_at)
        self.assertIn(first, keys(display))
        approver.browse(job.id).action_sab_release_for_dispatch()
        self.assertEqual(job.sab_dispatch_approved_by_id.id, approver.env.uid)
        self.assertFalse(lead.search(open_job))
        self.assertFalse(approver.search(open_job))
        self.assertEqual(lead.browse(job.id).sab_dispatch_state, 'released')
        with self.assertRaises(AccessError):
            order.with_user(lead.env.user).check_access('read')
        self.assertEqual(keys(display), {second})
        self.assertEqual(keys(lead), {second})
        self.assertNotIn(str(first), lead.sab_wallboard_snapshot()['controls'])
        self.assertNotIn(first, keys(lead, True))
        self.assertEqual(job.state, 'done')
        self.assertTrue(job.sab_dispatch_approved_at)

    def test_customer_suggestion_requires_all_cabinets_and_release(self):
        for xmlid in ('project.group_project_manager', 'sab_project.group_sab_customer_release'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'))
        status = self.env['sab.customer.project.status'].create({'project_id': self.project.id})
        self.assertEqual(status.suggested_milestone, 'planning')
        boms = self.cabinets(order)
        boms.action_release()
        Production = self.env['sab.production.order']

        def finish(bom):
            job = Production.browse(bom.action_create_production_order()['res_id'])
            job.step_ids.sorted('sequence')[0].action_done()
            job.step_ids.filtered(lambda step: step.state != 'done').action_skip()
            job.action_mark_done()
            return job

        first = finish(boms[0])
        first.action_sab_release_for_dispatch()
        status._compute_suggested_milestone()
        self.assertEqual(status.suggested_milestone, 'procurement')
        self.assertIn('1/2', status.suggested_milestone_reason)
        self.assertIn('2/2', status.suggested_milestone_reason)
        self.assertFalse(boms[1].production_order_ids)
        status.action_apply_suggestion()
        self.assertEqual(status.milestone, 'procurement')
        status.action_release()
        previous = status.milestone
        second = Production.browse(boms[1].action_create_production_order()['res_id'])
        steps = second.step_ids.sorted('sequence')
        # An early inspection does not complete the outstanding mechanical work.
        steps[-1].action_done()
        status._compute_suggested_milestone()
        self.assertEqual(status.suggested_milestone, 'mechanical')
        steps.filtered(lambda step: step.sequence <= 40).action_done()
        status._compute_suggested_milestone()
        self.assertEqual(status.suggested_milestone, 'wiring')
        steps.filtered(lambda step: step.state not in ('done', 'skipped')).action_skip()
        second.action_mark_done()
        status._compute_suggested_milestone()
        self.assertFalse(status.suggested_milestone)
        self.assertEqual(status.portal_status_review, 'unverifiable')
        notification = status.action_apply_suggestion()
        self.assertEqual(notification['params']['type'], 'warning')
        self.assertEqual(status.milestone, previous)
        self.assertTrue(status.released)
        second.action_sab_release_for_dispatch()
        status.action_apply_suggestion()
        self.assertEqual(status.milestone, 'ready')
        self.assertFalse(status.released)

    def test_native_cabinet_delivery_release_ready_and_full_billing_gate(self):
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'))
        customer_status = self.env['sab.customer.project.status'].create({'project_id': self.project.id})
        boms = self.cabinets(order)
        boms.action_release()
        Production = self.env['sab.production.order']
        first, second = [Production.browse(b.action_create_production_order()['res_id']) for b in boms]
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', order.company_id.id), ('delivery_steps', '=', 'ship_only')], limit=1)
        self.assertTrue(warehouse)
        finished = self.env['product.product'].create({
            'name': 'SYN fertige Verteilung', 'type': 'consu', 'is_storable': True,
            'company_id': order.company_id.id, 'uom_id': self.env.ref('uom.product_uom_unit').id,
            'sab_is_finished_switchboard': True,
        })
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': finished.id, 'location_id': warehouse.lot_stock_id.id,
        })
        quant.inventory_quantity = 2
        self.assertFalse(quant.action_apply_inventory())
        Picking = self.env['stock.picking']
        scope = [('sab_dispatch_order_id', '=', order.id)]

        def finish(production):
            production.step_ids.sorted('sequence')[0].action_done()
            for step in production.step_ids.filtered(lambda row: row.state != 'done'):
                step.action_skip()
            production.action_mark_done()
            self.assertEqual(production.sab_dispatch_state, 'ready')
            self.assertFalse(production.sab_dispatch_approved_at)

        def deliver(production, remaining):
            previous = Picking.search(scope)
            action = order.action_sab_create_order_cabinet_delivery()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            rows = {line.production_id: line for line in wizard.line_ids}
            self.assertEqual(rows[production].available_quantity, 1)
            self.assertEqual(rows[production].approved_quantity, 0)
            self.assertIn(finished, rows[production].eligible_product_ids)
            if production == first:
                self.assertEqual(rows[second].available_quantity, 0)
                self.assertFalse(rows[second].eligible_product_ids)
            self.assertFalse(wizard.picking_id or production.sab_dispatch_approved_at)
            self.assertFalse(any(wizard.line_ids.mapped('quantity')))
            self.assertFalse(wizard.has_ready_selection)
            self.assertEqual((quant.quantity, quant.reserved_quantity), (remaining, 0))
            wizard.picking_type_id = warehouse.out_type_id
            rows[production].write({'quantity': 1, 'product_id': finished.id})
            self.assertTrue(wizard.has_ready_selection)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_create_delivery_draft()
            self.assertFalse(wizard.picking_id or production.sab_dispatch_approved_at)
            self.assertEqual(Picking.search(scope), previous)

            picking = Picking.browse(wizard.action_sab_release_and_prepare_delivery()['res_id'])
            self.assertEqual(wizard.action_sab_release_and_prepare_delivery()['res_id'], picking.id)
            self.assertEqual(Picking.search(scope) - previous, picking)
            self.assertEqual(production.sab_dispatch_state, 'released')
            self.assertEqual(production.sab_dispatch_approved_by_id, self.env.user)
            self.assertEqual((wizard.picking_id, picking.state), (picking, 'draft'))
            self.assertEqual(picking.move_ids.sab_dispatch_production_id, production)
            self.assertEqual(picking.move_ids.product_id, finished)
            self.assertEqual((quant.quantity, quant.reserved_quantity), (remaining, 0))
            picking.action_sab_reserve_cabinets()
            self.assertEqual((picking.state, quant.reserved_quantity), ('assigned', 1))
            picking.action_sab_book_cabinets()
            self.assertEqual(picking.state, 'done')
            self.assertEqual((quant.quantity, quant.reserved_quantity), (remaining - 1, 0))
            self.assertEqual(set(order.sab_bom_ids.ids), set(boms.ids))
            self.assertFalse(order.invoice_ids)
            return picking

        finish(first)
        partial = deliver(first, 2)
        self.assertTrue(partial._sab_ntg_full_delivery_problem())
        customer_status._compute_suggested_milestone()
        self.assertNotIn(customer_status.suggested_milestone, ('ready', 'delivered'))
        self.assertEqual((second.state, second.sab_dispatch_state), ('planned', 'blocked'))
        self.assertFalse(second.sab_dispatch_approved_at or second.sab_dispatch_draft_generation)
        finish(second)
        final = deliver(second, 1)
        self.assertFalse(final._sab_ntg_full_delivery_problem())
        self.assertFalse(partial._sab_ntg_full_delivery_problem())
        customer_status.action_apply_suggestion()
        self.assertEqual(customer_status.milestone, 'delivered')
        self.assertFalse(customer_status.released)
        # Native completed deliveries; isolate the missing inventory-role branch
        # without altering the administrator's other rights or the stored data.
        from unittest.mock import patch
        user_type = type(self.env.user)
        original_has_group = user_type.has_group
        def without_stock(user, xmlid):
            return False if xmlid == 'stock.group_stock_user' else original_has_group(user, xmlid)
        with patch.object(user_type, 'has_group', without_stock):
            warning = customer_status.action_apply_suggestion()
            self.assertEqual(warning['params']['type'], 'warning')
            self.assertFalse(customer_status.suggested_milestone)
            self.assertEqual(customer_status.milestone, 'delivered')
        pending = Picking.browse(partial.action_sab_prepare_cabinet_return()['res_id'])
        self.assertEqual((pending.return_id, pending.state), (partial, 'assigned'))
        self.assertTrue(partial._sab_ntg_full_delivery_problem())
        customer_status.action_apply_suggestion()
        self.assertEqual(customer_status.milestone, 'ready')
        self.assertFalse(customer_status.released)
        self.assertFalse(order.invoice_ids)

    def test_native_cabinet_delivery_draft_selection_partial_and_cancel(self):
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        self.assertTrue(self.project.sab_can_create_cabinet_delivery)
        order = self.order(names=('UV1', 'UV2', 'UV3'), quantities=(3, 1, 1))
        boms = self.cabinets(order)
        boms.action_release()
        Production = self.env['sab.production.order']
        productions = [Production.browse(b.action_create_production_order()['res_id']) for b in boms]
        for production in (productions[0], productions[2]):
            production.step_ids.sorted('sequence')[0].action_done()
            for step in production.step_ids.filtered(lambda row: row.state != 'done'):
                step.action_skip()
            production.action_mark_done()
            production.action_sab_release_for_dispatch()
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id), ('delivery_steps', '=', 'ship_only')], limit=1)
        self.assertTrue(warehouse)
        unit = self.env.ref('uom.product_uom_unit')
        finished = self.env['product.product'].create({
            'name': 'SYN fertige Schaltanlage', 'type': 'consu', 'is_storable': True,
            'company_id': self.env.company.id, 'uom_id': unit.id,
            'sab_is_finished_switchboard': True,
        })
        alternative_finished = self.env['product.product'].create({
            'name': 'SYN alternatives Fertigprodukt', 'type': 'consu', 'is_storable': True,
            'company_id': self.env.company.id, 'uom_id': unit.id,
            'sab_is_finished_switchboard': True,
        })
        pack = self.env['uom.uom'].create({
            'name': 'SYN Lieferpaket statt Stück', 'relative_uom_id': unit.id, 'relative_factor': 5,
        })
        wrong_uom_finished = self.env['product.product'].create({
            'name': 'SYN Fertigprodukt falsche Einheit', 'type': 'consu', 'is_storable': True,
            'company_id': self.env.company.id, 'uom_id': pack.id,
            'sab_is_finished_switchboard': True,
        })
        def new_wizard():
            action = self.project.action_sab_create_cabinet_delivery_draft()
            self.assertEqual(action['views'], [(self.env.ref('sab_project.view_sab_cabinet_delivery_wizard_form').id, 'form')])
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.order_id, order)
            eligible = wizard._eligible_delivery_picking_types()
            self.assertIn(warehouse.out_type_id, eligible)
            self.assertNotIn(warehouse.in_type_id, eligible)
            self.assertEqual(wizard.eligible_picking_type_ids, eligible)
            self.assertEqual(wizard.picking_type_id, eligible if len(eligible) == 1 else self.env['stock.picking.type'])
            wizard.picking_type_id = warehouse.out_type_id
            return wizard
        def row(wizard, name):
            return wizard.line_ids.filtered(lambda line: line.cabinet_name == name)
        focused_action = productions[0].action_sab_prepare_cabinet_delivery()
        focused = self.env[focused_action['res_model']].browse(focused_action['res_id'])
        self.assertEqual(focused.production_fixed_id, productions[0])
        self.assertTrue(focused.order_fixed)
        self.assertEqual(focused.order_id, order)
        self.assertEqual(focused.line_ids.production_id, productions[0])
        self.assertEqual(len(focused.line_ids), 1)
        self.assertFalse(any(focused.line_ids.mapped('quantity')))
        self.assertFalse(focused.picking_id)
        focused.action_reload_cabinets()
        self.assertEqual(focused.line_ids.production_id, productions[0])
        with self.assertRaisesRegex(ValidationError, 'feste Verteiler'), self.env.cr.savepoint():
            focused.production_fixed_id = productions[2]
        with self.assertRaisesRegex(ValidationError, 'freigegebener Verteiler'), self.env.cr.savepoint():
            productions[1].action_sab_prepare_cabinet_delivery()
        focused.picking_type_id = warehouse.out_type_id
        with self.assertRaisesRegex(ValidationError, 'ausschließlich'), self.env.cr.savepoint():
            focused.line_ids = [Command.create({
                'production_id': productions[2].id, 'cabinet_line_id': boms[2].cabinet_line_id.id,
                'cabinet_name': 'UV3', 'quantity': 1, 'product_id': finished.id,
            })]
            focused.action_create_delivery_draft()
        self.assertEqual(focused.line_ids.production_id, productions[0])
        self.assertFalse(focused.picking_id)
        full_action = focused.action_sab_open_full_order()
        full = self.env[full_action['res_model']].browse(full_action['res_id'])
        self.assertFalse(full.production_fixed_id)
        self.assertEqual(set(full.line_ids.mapped('cabinet_name')), {'UV1', 'UV2', 'UV3'})
        self.assertFalse(any(full.line_ids.mapped('quantity')))
        self.assertFalse(full.picking_id)
        first = new_wizard()
        first.picking_type_id = warehouse.in_type_id
        first.action_reload_cabinets()
        self.assertFalse(first.picking_type_id)
        first.picking_type_id = warehouse.out_type_id
        first.action_reload_cabinets()
        self.assertEqual(first.picking_type_id, warehouse.out_type_id)
        with self.assertRaisesRegex(ValidationError, 'direkte einstufige'), self.env.cr.savepoint():
            first.picking_type_id = warehouse.in_type_id
            row(first, 'UV1').write({'quantity': 1, 'product_id': finished.id})
            first.action_create_delivery_draft()
        self.assertFalse(first.picking_id)
        self.assertEqual(row(first, 'UV1').available_quantity, 3)
        self.assertEqual(row(first, 'UV2').available_quantity, 0)
        self.assertEqual(row(first, 'UV3').available_quantity, 1)
        self.assertIn(finished, row(first, 'UV1').eligible_product_ids)
        self.assertIn(alternative_finished, row(first, 'UV1').eligible_product_ids)
        self.assertNotIn(wrong_uom_finished, row(first, 'UV1').eligible_product_ids)
        self.assertFalse(row(first, 'UV2').eligible_product_ids)
        self.assertIn(finished, row(first, 'UV3').eligible_product_ids)
        with self.assertRaisesRegex(ValidationError, 'Fertigprodukt'), self.env.cr.savepoint():
            row(first, 'UV1').write({'quantity': 1, 'product_id': wrong_uom_finished.id})
            self.assertTrue(row(first, 'UV1').product_selection_hint)
            first.action_create_delivery_draft()
        self.assertFalse(first.picking_id)
        self.assertEqual(row(first, 'UV1').open_quantity_display, '3')
        self.assertEqual(row(first, 'UV1').delivery_status, 'Freigegeben – auswählbar')
        self.assertEqual(row(first, 'UV2').open_quantity_display, '1')
        self.assertEqual(row(first, 'UV2').delivery_status, 'Fertigung nicht abgeschlossen')
        row(first, 'UV1').write({'quantity': 2, 'product_id': finished.id})
        row(first, 'UV3').write({'quantity': 1, 'product_id': alternative_finished.id})
        first.action_reload_cabinets()
        self.assertEqual(row(first, 'UV1').quantity, 2)
        self.assertEqual(row(first, 'UV1').product_id, finished)
        self.assertEqual(row(first, 'UV3').quantity, 1)
        self.assertEqual(row(first, 'UV3').product_id, alternative_finished)
        self.assertFalse(first.reload_notice)
        self.assertFalse(first.picking_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            row(first, 'UV2').write({'quantity': 1, 'product_id': finished.id})
            first.action_create_delivery_draft()
        stale = new_wizard()
        row(first, 'UV1').write({'quantity': 1, 'product_id': finished.id})
        row(first, 'UV3').write({'quantity': 1, 'product_id': finished.id})
        self.assertEqual(first._sab_selected_stock_readiness(), [
            {'product_id': finished.id, 'product': finished.display_name,
             'demand': 2, 'free': 0, 'shortage': 2}])
        self.assertIn('Bedarf 2 Stk. | frei 0 Stk. | Fehlmenge 2 Stk.', first.selected_stock_overview)
        self.assertFalse(first.picking_id)
        self.assertFalse(self.env['stock.quant'].search([('product_id', '=', finished.id)]))
        picking = self.env['stock.picking'].browse(first.action_create_delivery_draft()['res_id'])
        self.assertEqual(first.action_create_delivery_draft()['res_id'], picking.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.order_id = False
        self.assertEqual(first.order_id, order)
        self.assertEqual(first.action_create_delivery_draft()['res_id'], picking.id)
        self.assertEqual(picking.state, 'draft')
        self.assertEqual(picking.partner_id, order.partner_shipping_id)
        self.assertEqual(picking.sab_dispatch_order_id, order)
        self.assertEqual(picking.move_ids.mapped('sab_dispatch_production_id'), productions[0] | productions[2])
        self.assertEqual(set(picking.move_ids.mapped('sab_dispatch_cabinet_label')), {'UV1', 'UV3'})
        self.assertEqual(picking._sab_cabinet_stock_readiness(), [
            {'product_id': finished.id, 'product': finished.display_name,
             'demand': 2, 'free': 0, 'shortage': 2}])
        self.assertFalse(picking.move_line_ids)
        self.assertTrue(all(not move.quantity and move.state == 'draft' for move in picking.move_ids))
        self.assertEqual(productions[0].sab_dispatch_draft_generation, 1)
        row(stale, 'UV1').write({'quantity': 3, 'product_id': finished.id})
        # A stale wizard must no longer preview quantities already bound by another draft.
        with self.assertRaisesRegex(ValidationError, 'Freigabeumfang'):
            stale._sab_selected_stock_readiness()
        self.assertIn('Freigabeumfang', stale.selected_stock_overview)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_create_delivery_draft()
        stale.action_reload_cabinets()
        self.assertEqual(row(stale, 'UV1').quantity, 0)
        self.assertIn('UV1', stale.reload_notice)
        self.assertFalse(stale.picking_id)
        second = new_wizard()
        self.assertEqual(row(second, 'UV1').available_quantity, 2)
        self.assertEqual(row(second, 'UV3').available_quantity, 0)
        self.assertEqual(row(second, 'UV1').eligible_product_ids, finished)
        self.assertFalse(row(second, 'UV3').eligible_product_ids)
        with self.assertRaisesRegex(ValidationError, 'bereits durch einen Lieferentwurf'), self.env.cr.savepoint():
            row(second, 'UV1').write({'quantity': 1, 'product_id': alternative_finished.id})
            self.assertTrue(row(second, 'UV1').product_selection_hint)
            second.action_create_delivery_draft()
        self.assertFalse(second.picking_id)
        self.assertEqual(row(second, 'UV1').open_quantity_display, '3')
        self.assertEqual(row(second, 'UV3').open_quantity_display, '1')
        self.assertEqual(row(second, 'UV3').delivery_status, 'Offene Menge in Lieferentwürfen gebunden')
        row(second, 'UV1').write({'quantity': 2, 'product_id': finished.id})
        second_picking = self.env['stock.picking'].browse(second.action_create_delivery_draft()['res_id'])
        self.assertNotEqual(second_picking, picking)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 0)
        # A combined draft belongs to two cabinets. The second draft only ties
        # up UV1. Navigation must use the exact production, not the product.
        def documents(action):
            self.assertEqual(action['res_model'], 'stock.picking')
            self.assertEqual(action['views'], [
                (self.env.ref('sab_project.view_sab_cabinet_delivery_picking_list').id, 'list'),
                (self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id, 'form')])
            return self.env['stock.picking'].search(action['domain'])

        overview = new_wizard()
        all_documents = order.action_sab_view_order_cabinet_documents()
        self.assertIn(('sab_dispatch_order_id', '=', order.id), all_documents['domain'])
        self.assertEqual(set(documents(all_documents).ids), {picking.id, second_picking.id})
        project_documents = self.project.action_sab_view_cabinet_delivery_drafts()
        self.assertEqual(set(documents(project_documents).ids), {picking.id, second_picking.id})
        self.assertIn(('company_id', '=', self.env.company.id), project_documents['domain'])
        search_view = self.env.ref('sab_project.view_sab_cabinet_delivery_picking_search')
        self.assertEqual(project_documents['search_view_id'][0], search_view.id)
        self.assertEqual(all_documents['search_view_id'][0], search_view.id)
        search = etree.fromstring(self.env['stock.picking'].get_view(
            view_id=search_view.id, view_type='search')['arch'].encode())
        def filtered_documents(filter_name):
            domain = literal_eval(search.xpath('//filter[@name=$name]/@domain', name=filter_name)[0])
            return self.env['stock.picking'].search(project_documents['domain'] + domain)
        self.assertEqual(set(filtered_documents('sab_dispatch_draft').ids), {picking.id, second_picking.id})
        self.assertFalse(filtered_documents('sab_dispatch_done'))
        self.assertFalse(filtered_documents('sab_dispatch_returns'))
        self.assertEqual(set(filtered_documents('sab_dispatch_outgoing').ids), {picking.id, second_picking.id})
        self.assertEqual(self.env['stock.picking'].search(project_documents['domain'] +
            [('move_ids.sab_dispatch_cabinet_label', 'ilike', 'UV3')]), picking)
        uv1_documents = row(overview, 'UV1').action_sab_view_cabinet_documents()
        uv3_documents = row(overview, 'UV3').action_sab_view_cabinet_documents()
        self.assertEqual(uv3_documents['target'], 'current')
        self.assertEqual(set(documents(uv1_documents).ids), {picking.id, second_picking.id})
        self.assertEqual(documents(uv3_documents), picking)
        self.assertEqual(documents(productions[2].action_sab_view_dispatch_documents()), picking)
        self.assertFalse(documents(productions[1].action_sab_view_dispatch_documents()))
        self.assertFalse(documents(row(overview, 'UV2').action_sab_view_cabinet_documents()))
        self.assertEqual(set(picking.sab_dispatch_cabinet_overview.split(', ')), {'1 × UV1', '1 × UV3'})
        self.assertEqual(second_picking.sab_dispatch_cabinet_overview, '2 × UV1')
        self.assertFalse(overview.picking_id)
        for operation in (picking.action_confirm, picking.action_assign, picking.button_validate, picking.copy):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                operation()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.move_ids[0].write({'product_uom_qty': 10})
        # Odoo's standard first-print configurator is a window action for an
        # administrator when the company layout has not yet been configured.
        action = picking.action_sab_print_cabinet_delivery_draft()
        if action['type'] == 'ir.actions.act_window':
            self.assertFalse(self.env.company.external_report_layout_id)
            action = action['context']['report_action']
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(action['report_name'], 'sab_project.report_sab_cabinet_delivery_draft')
        self.assertEqual(action['context']['active_ids'], picking.ids)
        direct = picking.with_context(discard_logo_check=True).action_sab_print_cabinet_delivery_draft()
        self.assertEqual(direct['report_name'], action['report_name'])
        report = self.env.ref('sab_project.action_report_sab_cabinet_delivery_draft')
        from odoo.tools.safe_eval import safe_eval
        self.assertEqual(safe_eval(report.print_report_name, {'object': picking}),
                         'Lieferschein_ENTWURF_' + picking.name.replace('/', '-'))
        html, output_format = report._render_qweb_html(report.report_name, picking.ids)
        self.assertEqual(output_format, 'html')
        document = etree.HTML(html)
        labels = document.xpath('//table[thead/tr/th[contains(., "Verteiler")]]/tbody/tr/td[1]//text()')
        self.assertEqual({label.strip() for label in labels if label.strip()}, {'UV1', 'UV3'})
        body = ' '.join(document.xpath('//body//text()'))
        for value in ('Lieferschein', 'ENTWURF', 'Keine Auslieferungsbestätigung', order.name, self.project.name):
            self.assertIn(value, body)
        self.assertNotIn('Original material', body)
        # A partner can keep the same identity while its company-dependent
        # customer stock destination changes. Existing drafts must not print
        # as valid against that stale route; no delivery or reservation is made.
        with self.assertRaisesRegex(ValidationError, 'Auslieferungsroute'), self.env.cr.savepoint():
            alternative_destination = self.env['stock.location'].create({
                'name': 'SYN alternatives Kundenlager', 'usage': 'customer',
                'company_id': order.company_id.id,
            })
            order.partner_shipping_id.with_company(order.company_id).property_stock_customer = alternative_destination
            self.assertIn('Auslieferungsroute', picking.sab_cabinet_draft_review_reason() or '')
            blocked_html, _format = report._render_qweb_html(report.report_name, picking.ids)
            self.assertIn('Entwurf gesperrt', ' '.join(etree.HTML(blocked_html).xpath('//body//text()')))
            self.assertFalse(picking.move_line_ids)
            picking.action_sab_print_cabinet_delivery_draft()
        self.assertEqual(picking.state, 'draft')
        self.assertFalse(picking.sab_cabinet_draft_review_reason())
        # Re-evaluate the selected finished product before printing an existing draft.
        finished.product_tmpl_id.sab_is_finished_switchboard = False
        with self.assertRaisesRegex(ValidationError, 'Fertigprodukt'), self.env.cr.savepoint():
            picking.action_sab_print_cabinet_delivery_draft()
        blocked_html, _format = report._render_qweb_html(report.report_name, picking.ids)
        blocked_doc = etree.HTML(blocked_html)
        self.assertIn('Entwurf gesperrt', ' '.join(blocked_doc.xpath('//body//text()')))
        self.assertFalse(blocked_doc.xpath('//table[thead/tr/th[contains(., "Verteiler")]]'))
        finished.product_tmpl_id.sab_is_finished_switchboard = True
        self.assertFalse(picking.sab_cabinet_draft_review_reason())
        picking.action_cancel()
        self.assertEqual(picking.state, 'cancel')
        self.assertEqual(filtered_documents('sab_dispatch_cancelled'), picking)
        self.assertEqual(filtered_documents('sab_dispatch_draft'), second_picking)
        after = new_wizard()
        self.assertEqual(row(after, 'UV1').available_quantity, 1)
        self.assertEqual(row(after, 'UV3').available_quantity, 1)
        self.assertEqual(row(after, 'UV1').eligible_product_ids, finished)
        self.assertIn(alternative_finished, row(after, 'UV3').eligible_product_ids)
        finished.product_tmpl_id.sab_is_finished_switchboard = False
        invalid_product = new_wizard()
        self.assertFalse(row(invalid_product, 'UV1').eligible_product_ids)
        self.assertTrue(row(invalid_product, 'UV1').product_selection_hint)
        self.assertIn(alternative_finished, row(invalid_product, 'UV3').eligible_product_ids)
        finished.product_tmpl_id.sab_is_finished_switchboard = True
        self.assertFalse(second_picking.move_line_ids)
        self.assertFalse(self.env['stock.quant'].search([('product_id', '=', finished.id)]))

        # A regular native customer movement may already exist for the same
        # order without a cabinet identity. Never interpret it as zero delivered.
        stale_history = new_wizard()
        row(stale_history, 'UV1').write({'quantity': 1, 'product_id': finished.id})
        source = warehouse.lot_stock_id
        destination = order.partner_shipping_id.with_company(order.company_id).property_stock_customer
        move_values = {'product_id': finished.id, 'product_uom_qty': 1, 'product_uom': unit.id,
                       'company_id': order.company_id.id, 'location_id': source.id, 'location_dest_id': destination.id}
        if 'name' in self.env['stock.move']._fields:
            move_values['name'] = 'SYN native unlinked delivery'
        legacy = self.env['stock.picking'].create({
            'company_id': order.company_id.id, 'partner_id': order.partner_shipping_id.id,
            'picking_type_id': warehouse.out_type_id.id, 'location_id': source.id,
            'location_dest_id': destination.id, 'origin': 'SYN unrelated order',
            'move_ids': [Command.create(move_values)],
        })
        self.assertFalse(legacy.sab_dispatch_order_id)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        legacy.origin = order.name
        review = new_wizard()
        self.assertTrue(row(review, 'UV1').review)
        self.assertTrue(row(review, 'UV1').review_reason)
        self.assertEqual(row(review, 'UV1').open_quantity_display, 'Ungeklärt')
        self.assertEqual(row(review, 'UV1').delivery_status, 'Prüfung erforderlich')
        self.assertEqual(row(review, 'UV1').available_quantity, 0)
        self.assertEqual(row(review, 'UV3').available_quantity, 0)
        with self.assertRaisesRegex(ValidationError, 'Kundenbewegungen'), self.env.cr.savepoint():
            stale_history.action_create_delivery_draft()
        self.assertFalse(stale_history.picking_id)
        self.assertEqual(legacy.state, 'draft')
        # A draft created earlier must also be blocked, including direct report rendering.
        with self.assertRaisesRegex(ValidationError, 'Kundenbewegungen'), self.env.cr.savepoint():
            second_picking.action_sab_print_cabinet_delivery_draft()
        blocked_html, _format = report._render_qweb_html(report.report_name, second_picking.ids)
        self.assertIn('Entwurf gesperrt', ' '.join(etree.HTML(blocked_html).xpath('//body//text()')))
        self.assertEqual(second_picking.state, 'draft')
        legacy.action_cancel()
        self.assertFalse(second_picking.sab_cabinet_draft_review_reason())
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertFalse(self.env['stock.quant'].search([('product_id', '=', finished.id)]))

        # Real native quant data, only synthetic product/warehouse fixture.
        Quant = self.env['stock.quant']
        self.assertEqual(second_picking._sab_cabinet_stock_readiness()[0]['shortage'], 2)
        # Older packaged and consigned quants are not eligible for this
        # explicitly loose, firm-owned direct cabinet delivery.
        package = self.env['stock.package'].create({'name': 'SYN cabinet package'})
        Quant._update_available_quantity(finished, warehouse.lot_stock_id, 10, package_id=package)
        Quant._update_available_quantity(finished, warehouse.lot_stock_id, 10, owner_id=order.partner_id)
        self.assertEqual(second_picking._sab_cabinet_stock_readiness()[0]['free'], 0)
        with self.assertRaisesRegex(ValidationError, 'Fertigproduktbestand'), self.env.cr.savepoint():
            second_picking.action_sab_reserve_cabinets()
        self.assertEqual(second_picking.state, 'draft')
        self.assertFalse(second_picking.move_line_ids)
        Quant._update_available_quantity(finished, warehouse.lot_stock_id, 3)
        self.assertEqual(second_picking._sab_cabinet_stock_readiness()[0]['free'], 3)
        stock_wizard = new_wizard()
        stock_row = row(stock_wizard, 'UV1')
        stock_row.product_id = finished
        stock_action = stock_row.action_sab_view_finished_stock()
        self.assertEqual(stock_action['res_model'], 'stock.quant')
        self.assertFalse(stock_action['context']['inventory_mode'])
        stock_rows = Quant.search(stock_action['domain'])
        self.assertEqual(sum(stock_rows.mapped('quantity')), 3)
        self.assertFalse(stock_rows.owner_id or stock_rows.package_id or stock_rows.lot_id)
        self.assertFalse(stock_wizard.picking_id)
        self.assertFalse(stock_row.quantity)
        Quant._update_reserved_quantity(finished, warehouse.lot_stock_id, 2)
        try:
            expected = {'product_id': finished.id, 'product': finished.display_name,
                        'demand': 2, 'free': 1, 'shortage': 1}
            before = Quant.search([('product_id', '=', finished.id)]).read(['quantity', 'reserved_quantity'])
            self.assertEqual(second_picking._sab_cabinet_stock_readiness(), [expected])
            second_picking.invalidate_recordset(['sab_dispatch_stock_overview'])
            self.assertIn('Fehlmenge 1 Stk.', second_picking.sab_dispatch_stock_overview)
            self.assertEqual(second_picking.action_sab_refresh_cabinet_stock()['tag'], 'reload')
            self.assertEqual(second_picking.state, 'draft')
            self.assertFalse(second_picking.move_line_ids)
            self.assertEqual(Quant.search([('product_id', '=', finished.id)]).read(['quantity', 'reserved_quantity']), before)
        finally:
            Quant._update_reserved_quantity(finished, warehouse.lot_stock_id, -2)

        # Explicit reservation, not delivery. A competitor cannot take the
        # same firm-owned stock and two cabinet identities must never merge.
        owner_quant = Quant.search([('product_id', '=', finished.id), ('owner_id', '=', order.partner_id.id)])
        own_quant = Quant.search([('product_id', '=', finished.id), ('owner_id', '=', False), ('package_id', '=', False)])
        package_quant = Quant.search([('product_id', '=', finished.id), ('package_id', '=', package.id)])
        self.assertEqual(sum(package_quant.mapped('quantity')), 10)
        self.assertEqual(sum(own_quant.mapped('quantity')), 3)
        self.assertEqual(second_picking.action_sab_reserve_cabinets()['tag'], 'reload')
        self.assertEqual(second_picking.state, 'assigned')
        self.assertEqual(filtered_documents('sab_dispatch_assigned'), second_picking)
        self.assertFalse(filtered_documents('sab_dispatch_done'))
        self.assertEqual(sum(own_quant.mapped('quantity')), 3)
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        self.assertEqual(sum(owner_quant.mapped('reserved_quantity')), 0)
        self.assertEqual(sum(package_quant.mapped('reserved_quantity')), 0)
        self.assertFalse(second_picking.move_line_ids.package_id)
        self.assertFalse(second_picking.move_line_ids.owner_id)
        # Remove only the synthetic packaged fixture after proving the native
        # reservation chose loose stock; subsequent posting checks stay intact.
        Quant._update_available_quantity(finished, warehouse.lot_stock_id, -10, package_id=package)
        self.assertEqual(second_picking.action_sab_reserve_cabinets()['tag'], 'reload')
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        self.assertFalse(second_picking.sab_cabinet_draft_review_reason())
        # Repeating the reservation action on an assigned picking must also
        # recheck the route, without releasing or duplicating reserved stock.
        with self.assertRaisesRegex(ValidationError, 'Auslieferungsroute'), self.env.cr.savepoint():
            alternative_destination = self.env['stock.location'].create({
                'name': 'SYN Kundenlager nach Reservierung', 'usage': 'customer',
                'company_id': order.company_id.id,
            })
            order.partner_shipping_id.with_company(order.company_id).property_stock_customer = alternative_destination
            second_picking.action_sab_reserve_cabinets()
        self.assertEqual(second_picking.state, 'assigned')
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        self.assertFalse(second_picking.sab_cabinet_draft_review_reason())
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        third = new_wizard()
        row(third, 'UV1').write({'quantity': 1, 'product_id': finished.id})
        row(third, 'UV3').write({'quantity': 1, 'product_id': finished.id})
        before_generations = [p.sab_dispatch_draft_generation for p in productions]
        with self.assertRaisesRegex(ValidationError, 'Fertigproduktbestand'):
            third.action_create_and_reserve_delivery()
        self.assertFalse(third.picking_id)
        self.assertEqual([p.sab_dispatch_draft_generation for p in productions], before_generations)
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(row(new_wizard(), 'UV3').available_quantity, 1)
        third_picking = self.env['stock.picking'].browse(third.action_create_delivery_draft()['res_id'])
        with self.assertRaisesRegex(ValidationError, 'Fertigproduktbestand'), self.env.cr.savepoint():
            third_picking.action_sab_reserve_cabinets()
        self.assertEqual(third_picking.state, 'draft')
        self.assertFalse(third_picking.move_line_ids)
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        Quant._update_available_quantity(finished, warehouse.lot_stock_id, 1)
        third.action_create_and_reserve_delivery()
        self.assertEqual(third.picking_id, third_picking)
        self.assertEqual(third_picking.state, 'assigned')
        self.assertEqual(len(third_picking.move_ids), 2)
        self.assertEqual(set(third_picking.move_ids.mapped('sab_dispatch_cabinet_label')), {'UV1', 'UV3'})
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 4)
        self.assertEqual(sum(own_quant.mapped('quantity')), 4)
        self.assertEqual(sum(owner_quant.mapped('reserved_quantity')), 0)
        for operation in (third_picking.button_validate, third_picking.move_line_ids.unlink,
                          lambda: third_picking.move_line_ids.write({'picked': False}),
                          lambda: third_picking.move_line_ids.write({'picked': True}),
                          lambda: third_picking.move_ids.write({'picked': False}),
                          lambda: third_picking.move_line_ids.write({'quantity': 0})):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                operation()
        self.assertEqual(third_picking.state, 'assigned')
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 4)
        third_picking.action_cancel()
        self.assertFalse(third_picking.move_line_ids)
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 2)
        second_picking.action_cancel()
        self.assertFalse(second_picking.move_line_ids)
        self.assertEqual(third_picking.state, 'cancel')
        self.assertEqual(second_picking.state, 'cancel')
        self.assertEqual(sum(own_quant.mapped('reserved_quantity')), 0)
        self.assertEqual(sum(own_quant.mapped('quantity')), 4)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 3)
        self.assertEqual(row(new_wizard(), 'UV3').available_quantity, 1)

        # Genuine native posting from the production order's focused dialog and a separately booked full correction.
        final_action = productions[0].action_sab_prepare_cabinet_delivery()
        final = self.env[final_action['res_model']].browse(final_action['res_id'])
        self.assertEqual(final.line_ids.production_id, productions[0])
        final.picking_type_id = warehouse.out_type_id
        row(final, 'UV1').write({'quantity': 2, 'product_id': finished.id})
        outgoing = self.env['stock.picking'].browse(final.action_create_and_reserve_delivery()['res_id'])
        self.assertEqual(outgoing.state, 'assigned')
        self.assertFalse(outgoing.sab_dispatch_booked_at)
        self.assertEqual(final.action_create_and_reserve_delivery()['res_id'], outgoing.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outgoing.button_validate()
        self.assertFalse(outgoing.move_ids.move_dest_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outgoing.move_ids.write({'move_dest_ids': []})
        original_return_type = warehouse.out_type_id.return_picking_type_id
        self.assertTrue(original_return_type)
        warehouse.out_type_id.return_picking_type_id = False
        with self.assertRaisesRegex(ValidationError, 'Rücknahmeroute'), self.env.cr.savepoint():
            outgoing.action_sab_book_cabinets()
        self.assertEqual(outgoing.state, 'assigned')
        self.assertFalse(outgoing.sab_dispatch_booked_at)
        self.assertEqual(sum(Quant.search([('product_id','=',finished.id),('location_id','=',source.id),('owner_id','=',False)]).mapped('quantity')), 4)
        warehouse.out_type_id.return_picking_type_id = original_return_type
        outgoing.action_sab_book_cabinets()
        self.assertEqual(outgoing.state, 'done')
        self.assertEqual(filtered_documents('sab_dispatch_done'), outgoing)
        self.assertFalse(outgoing.move_ids.move_dest_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outgoing.move_ids.write({'move_dest_ids': []})
        self.assertTrue(outgoing.sab_dispatch_booked_at)
        self.assertEqual(outgoing.sab_dispatch_booked_by_id, self.env.user)
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 2)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(outgoing.action_sab_book_cabinets()['tag'], 'reload')
        self.env.ref('sab_project.group_sab_production_wallboard').write(
            {'user_ids': [Command.link(self.env.user.id)]})
        cabinet_ids = boms.cabinet_line_id.ids
        monitor_rows = {r['cabinet']: r for r in Production.sab_wallboard_snapshot()['rows']
                        if r['key'] in cabinet_ids}
        # The dispatch wizard still shows the open unit. Both released
        # cabinets have already left the manufacturing queue.
        self.assertEqual(set(monitor_rows), {'UV2'})
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 2)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(monitor_rows['UV2']['delivered'], 0)
        self.assertEqual(monitor_rows['UV2']['open'], 1)
        # Fault injection on this synthetic fixture only; rollback before any
        # subsequent real posting. Neither the native movement nor the quant is changed.
        with self.assertRaisesRegex(ValidationError, 'SYN-Rollback Buchungsnachweis'), self.env.cr.savepoint():
            self.env.cr.execute(
                "UPDATE stock_picking SET sab_dispatch_booked_at = date_done + interval '1 minute' WHERE id = %s",
                [outgoing.id])
            outgoing.invalidate_recordset(['sab_dispatch_booked_at'], flush=False)
            invalid = row(new_wizard(), 'UV1')
            self.assertTrue(invalid.review)
            self.assertEqual(invalid.available_quantity, 0)
            self.assertEqual(invalid.open_quantity_display, 'Ungeklärt')
            for operation in (outgoing.action_sab_book_cabinets,
                              outgoing.action_sab_prepare_cabinet_return,
                              outgoing.action_sab_open_partial_cabinet_return,
                              outgoing.action_sab_print_cabinet_delivery_draft):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    operation()
            self.assertTrue(outgoing.sab_cabinet_report_review_reason())
            raise ValidationError('SYN-Rollback Buchungsnachweis')
        self.env.invalidate_all()
        self.assertEqual(outgoing.sab_dispatch_booked_at, outgoing.date_done)
        self.assertFalse(outgoing.sab_cabinet_report_review_reason())
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(safe_eval(report.print_report_name, {'object': outgoing}),
                         'Lieferschein_' + outgoing.name.replace('/', '-'))
        final_html, _format = report._render_qweb_html(report.report_name, outgoing.ids)
        self.assertNotIn('ENTWURF', ' '.join(etree.HTML(final_html).xpath('//body//text()')))
        self.assertIn(order.name, ' '.join(etree.HTML(final_html).xpath('//body//text()')))
        self.assertEqual(sum(Quant.search([('product_id','=',finished.id),('location_id','=',source.id),('owner_id','=',False)]).mapped('quantity')), 2)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outgoing.write({'sab_dispatch_booked_at': False})
        return_id = outgoing.action_sab_prepare_cabinet_return()['res_id']
        correction = self.env['stock.picking'].browse(return_id)
        self.assertEqual(outgoing.action_sab_prepare_cabinet_return()['res_id'], return_id)
        self.assertEqual(correction.state, 'assigned')
        self.assertEqual(documents(outgoing.action_sab_view_cabinet_returns()), correction)
        self.assertEqual(documents(outgoing.action_sab_open_partial_cabinet_return()), correction)
        self.assertEqual(correction.action_sab_open_original_cabinet_delivery()['res_id'], outgoing.id)
        self.assertEqual(correction.return_id, outgoing)
        self.assertEqual(correction.move_ids.origin_returned_move_id, outgoing.move_ids)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(safe_eval(report.print_report_name, {'object': correction}),
                         'Ruecknahmeschein_ENTWURF_' + correction.name.replace('/', '-'))
        correction.action_sab_book_cabinets()
        self.assertEqual(correction.state, 'done')
        self.assertEqual(safe_eval(report.print_report_name, {'object': correction}),
                         'Ruecknahmeschein_' + correction.name.replace('/', '-'))
        self.assertEqual(outgoing.state, 'done')
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 0)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 3)
        self.assertEqual(sum(Quant.search([('product_id','=',finished.id),('location_id','=',source.id),('owner_id','=',False)]).mapped('quantity')), 4)
        self.assertEqual(correction.action_sab_book_cabinets()['tag'], 'reload')
        self.assertEqual(outgoing.action_sab_prepare_cabinet_return()['res_id'], return_id)
        self.assertEqual(documents(outgoing.action_sab_open_partial_cabinet_return()), correction)

        # Two actual independent deliveries plus a selected partial return.
        # All quantities are whole synthetic finished products in the same warehouse.
        batch = new_wizard()
        row(batch, 'UV1').write({'quantity': 2, 'product_id': finished.id})
        row(batch, 'UV3').write({'quantity': 1, 'product_id': finished.id})
        batch_picking = self.env['stock.picking'].browse(batch.action_create_delivery_draft()['res_id'])
        batch_picking.action_sab_reserve_cabinets()
        batch_picking.action_sab_book_cabinets()
        last = new_wizard()
        self.assertEqual(row(last, 'UV1').available_quantity, 1)
        self.assertEqual(row(last, 'UV3').available_quantity, 0)
        row(last, 'UV1').write({'quantity': 1, 'product_id': finished.id})
        last_picking = self.env['stock.picking'].browse(last.action_create_delivery_draft()['res_id'])
        last_picking.action_sab_reserve_cabinets()
        last_picking.action_sab_book_cabinets()
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 3)
        self.assertEqual(row(new_wizard(), 'UV1').open_quantity_display, '0')
        self.assertEqual(row(new_wizard(), 'UV1').delivery_status, 'Vollständig geliefert')
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 0)
        self.assertEqual(row(new_wizard(), 'UV3').delivered_quantity, 1)
        def return_wizard():
            action = batch_picking.action_sab_open_partial_cabinet_return()
            return self.env[action['res_model']].browse(action['res_id'])
        from odoo.exceptions import AccessError
        for group, login in [('project.group_project_manager', 'syn.return.project@example.invalid'),
                             ('stock.group_stock_user', 'syn.return.stock@example.invalid')]:
            single_role = self.env['res.users'].with_context(no_reset_password=True).create({
                'name': login, 'login': login,
                'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref(group).id])],
            })
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                batch_picking.with_user(single_role).action_sab_open_partial_cabinet_return()
        forged = return_wizard()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            forged.line_ids[0].write({'origin_move_id': last_picking.move_ids.id, 'quantity': 1})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['sab.cabinet.return.wizard.line'].create({
                'wizard_id': forged.id, 'origin_move_id': last_picking.move_ids.id, 'quantity': 1})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            forged.line_ids[0].write({'remaining_quantity': 99})
        partial = return_wizard()
        stale_return = return_wizard()
        partial.line_ids.filtered(lambda l: l.cabinet_label == 'UV1').quantity = 1
        stale_return.line_ids.filtered(lambda l: l.cabinet_label == 'UV1').quantity = 2
        partial_id = partial.action_prepare_return()['res_id']
        self.assertEqual(partial.action_prepare_return()['res_id'], partial_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale_return.action_prepare_return()
        partial_picking = self.env['stock.picking'].browse(partial_id)
        self.assertEqual(partial_picking.state, 'assigned')
        self.assertEqual(len(partial_picking.move_ids), 1)
        self.assertEqual(partial_picking.move_ids.sab_dispatch_cabinet_label, 'UV1')
        self.assertEqual(partial_picking.move_ids.product_uom_qty, 1)
        self.assertEqual(documents(batch_picking.action_sab_open_partial_cabinet_return()), partial_picking)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 0)
        partial_picking.action_sab_book_cabinets()
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 2)
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 1)
        self.assertEqual(row(new_wizard(), 'UV3').delivered_quantity, 1)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale_return.action_prepare_return()
        rest_picking = self.env['stock.picking'].browse(batch_picking.action_sab_prepare_cabinet_return()['res_id'])
        self.assertEqual(len(rest_picking.move_ids), 2)
        self.assertEqual(set(rest_picking.move_ids.mapped('sab_dispatch_cabinet_label')), {'UV1', 'UV3'})
        self.assertEqual(rest_picking.move_ids.mapped('product_uom_qty'), [1, 1])
        rest_picking.action_sab_book_cabinets()
        self.assertEqual(set(documents(batch_picking.action_sab_view_cabinet_returns()).ids),
                         {partial_picking.id, rest_picking.id})
        self.assertEqual(set(documents(batch_picking.action_sab_open_partial_cabinet_return()).ids),
                         {partial_picking.id, rest_picking.id})
        self.assertFalse(documents(last_picking.action_sab_view_cabinet_returns()))
        self.assertEqual(rest_picking.action_sab_open_original_cabinet_delivery()['res_id'], batch_picking.id)
        self.assertEqual(partial_picking.state, 'done')
        self.assertEqual(rest_picking.state, 'done')
        # Linked returns and canceled drafts stay traceable. A return for UV1
        # alone must never appear in UV3's document list.
        self.assertIn(partial_picking, documents(uv1_documents))
        self.assertNotIn(partial_picking, documents(uv3_documents))
        self.assertIn(rest_picking, documents(uv3_documents))
        self.assertIn(third_picking, documents(uv3_documents))
        self.assertIn(last_picking, documents(all_documents))
        self.assertEqual(partial_picking.sab_dispatch_cabinet_overview, '1 × UV1')
        self.assertEqual(row(new_wizard(), 'UV1').delivered_quantity, 1)
        self.assertEqual(row(new_wizard(), 'UV1').open_quantity_display, '2')
        self.assertEqual(row(new_wizard(), 'UV1').delivery_status, 'Freigegeben – auswählbar')
        self.assertEqual(row(new_wizard(), 'UV1').available_quantity, 2)
        self.assertEqual(row(new_wizard(), 'UV3').available_quantity, 1)
        self.assertEqual(batch_picking.state, 'done')
        self.assertEqual(last_picking.state, 'done')
        self.assertEqual(sum(Quant.search([('product_id','=',finished.id),('location_id','=',source.id),('owner_id','=',False)]).mapped('quantity')), 3)

    def test_sab_dispatch_queue_checks_actual_direct_route(self):
        from ..models.sab_cabinet_delivery import _cabinet_delivery_type_eligible
        for xmlid in ('project.group_project_manager', 'stock.group_stock_manager'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1',))
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(boms.action_create_production_order()['res_id'])
        production.step_ids.sorted('sequence')[0].action_done()
        production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        production.action_mark_done()
        production.action_sab_release_for_dispatch()
        picking_type = order.warehouse_id.out_type_id
        self.assertTrue(_cabinet_delivery_type_eligible(picking_type, order.company_id))
        self.assertEqual(production.sab_booking_route, 'Direkt möglich')
        self.assertEqual(production.sab_booking_output, 'Erstellen')
        # A genuine internal sublocation is not the supported warehouse root.
        alternative = self.env['stock.location'].create({
            'name': 'SYN abweichende Versandquelle', 'usage': 'internal',
            'location_id': order.warehouse_id.lot_stock_id.id, 'company_id': order.company_id.id})
        picking_type.default_location_src_id = alternative
        self.assertFalse(_cabinet_delivery_type_eligible(picking_type, order.company_id))
        self.assertEqual(production.sab_booking_route, 'Lieferweg prüfen')
        self.assertEqual(production.sab_booking_output, 'Lieferweg prüfen')
        self.assertIn('0/1 geliefert', production.sab_booking_delivery_quantities)
        self.assertIn('1 offen (Lieferweg prüfen)', production.sab_booking_delivery_quantities)
        self.assertFalse(production._sab_finished_output_move())
        self.assertFalse(self.env['stock.picking'].search([('sab_dispatch_order_id', '=', order.id)]))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            production.action_sab_dispatch_document()
        picking_type.default_location_src_id = order.warehouse_id.lot_stock_id
        self.assertEqual(production.sab_booking_route, 'Direkt möglich')
        self.assertEqual(production.sab_booking_output, 'Erstellen')

    def test_sab_finished_output_account_reconciliation(self):
        from unittest.mock import patch
        from odoo.exceptions import AccessError
        from odoo.tests.common import new_test_user
        for xmlid in ('project.group_project_manager', 'stock.group_stock_manager',
                      'sab_project.group_sab_warehouse', 'account.group_account_manager'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'), quantities=(3, 1))
        company = order.company_id
        accounts = self.env['account.account'].sudo().with_company(company)
        expense = company.expense_account_id or accounts.create({
            'name': 'SYN Herstellwert Aufwand', 'code': 'SBP530E', 'account_type': 'expense',
            'company_ids': [Command.set(company.ids)]})
        valuation = accounts.create({'name': 'SYN Fertigprodukt Bewertung', 'code': 'SBP530V',
                                     'account_type': 'asset_current', 'company_ids': [Command.set(company.ids)],
                                     'account_stock_variation_id': expense.id})
        default_valuation = company.account_stock_valuation_id or accounts.create({
            'name': 'SYN Sonstige Bewertung', 'code': 'SBP530D', 'account_type': 'asset_current',
            'company_ids': [Command.set(company.ids)], 'account_stock_variation_id': expense.id})
        journal = self.env['account.journal'].sudo().create({
            'name': 'SYN Fertigprodukt Abschluss', 'code': 'SB530', 'type': 'general', 'company_id': company.id})
        company.sudo().write({'account_stock_journal_id': journal.id,
                              'account_stock_valuation_id': default_valuation.id})
        category = self.env['product.category'].with_company(company).create({
            'name': 'SYN Fertigprodukt Bewertung', 'property_valuation': 'periodic',
            'property_cost_method': 'average', 'property_stock_valuation_account_id': valuation.id,
            'property_account_expense_categ_id': expense.id})
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(boms[0].action_create_production_order()['res_id'])
        other = self.env['sab.production.order'].browse(boms[1].action_create_production_order()['res_id'])
        production.step_ids.sorted('sequence')[0].action_done()
        production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        production.action_sab_finish_and_open_output()
        source = self.env['stock.location'].create({'name': 'SYN Produktionsort', 'usage': 'production',
                                                     'company_id': company.id})
        # The independent material-source gate is covered elsewhere. The output, valuation and closing are native.
        with patch.object(type(production), '_sab_finished_output_material_source', return_value=(source, 200.0)):
            move = production._sab_book_finished_output(category, 300.0, 'SYN bestätigter Herstellwert')
        self.assertEqual(move.state, 'done')
        self.assertEqual(move.quantity, 3)
        action = production.action_sab_finished_stock_balance()
        before = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(before.production_id, production)
        self.assertFalse(before.assignment_line_id)
        self.assertEqual(before.account_id, valuation)
        self.assertEqual(before.product_count, 1)
        self.assertAlmostEqual(before.stock_value, 300.0, places=2)
        self.assertEqual(before.accounting_value, 0.0)
        self.assertAlmostEqual(before.difference, 300.0, places=2)
        with self.assertRaises(ValidationError):
            self.env['sab.receipt.stock.balance'].create({'production_id': production.id, 'assignment_line_id': 1})
        with self.assertRaises(ValidationError):
            other.action_sab_finished_stock_balance()
        warehouse = new_test_user(self.env, login='syn_finished_balance_warehouse',
                                  groups='project.group_project_manager,stock.group_stock_manager,sab_project.group_sab_warehouse',
                                  company_id=company.id, company_ids=[Command.set(company.ids)])
        with self.assertRaises(AccessError):
            production.with_user(warehouse).action_sab_finished_stock_balance()
        closing_company = company.with_context({}, allowed_company_ids=company.ids).with_company(company)
        close_action = closing_company.action_close_stock_valuation(at_date=before.as_of)
        close = closing_company.env['account.move'].browse(close_action['res_id'])
        self.assertEqual(close.state, 'draft')
        close.action_post()
        after_action = production.action_sab_finished_stock_balance()
        after = self.env[after_action['res_model']].browse(after_action['res_id'])
        self.assertAlmostEqual(after.stock_value, 300.0, places=2)
        self.assertAlmostEqual(after.accounting_value, 300.0, places=2)
        self.assertEqual(after.difference, 0.0)
        self.assertEqual(before.difference, 300.0)
        posted = closing_company.env['account.move.line'].search(after.action_open_posted_lines()['domain'])
        self.assertAlmostEqual(sum(posted.mapped('balance')), 300.0, places=2)
        self.assertEqual(production._sab_finished_output_move(), move)
        self.assertEqual(move.quantity, 3)

    def test_sab_finished_output_single_native_booking(self):
        from unittest.mock import patch
        from odoo.exceptions import AccessError
        for xmlid in ('project.group_project_manager', 'stock.group_stock_manager', 'sab_project.group_sab_warehouse'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'), quantities=(3, 1))
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(boms[0].action_create_production_order()['res_id'])
        other = self.env['sab.production.order'].browse(boms[1].action_create_production_order()['res_id'])
        category = self.env['product.category'].create({
            'name': 'SYN Fertigprodukt', 'property_cost_method': 'average',
            'property_valuation': 'periodic'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            production._sab_book_finished_output(category, 300.0, 'SYN bestätigter Wert')
        production.step_ids.sorted('sequence')[0].action_done()
        production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        action = production.action_sab_finish_and_open_output()
        self.assertEqual(action['res_model'], 'sab.finished.output.wizard')
        self.assertEqual(production.state, 'done')
        self.assertFalse(production._sab_finished_output_move())
        production.invalidate_recordset()
        self.assertTrue(production.sab_can_open_finished_output)
        self.assertFalse(other.sab_can_open_finished_output)
        self.assertEqual(production.action_sab_open_finished_output()['res_model'], 'sab.finished.output.wizard')
        arch = self.env.ref('sab_project.view_sab_production_finished_output_form')._get_combined_arch()
        buttons = arch.xpath('//button[@name="action_sab_open_finished_output"]')
        self.assertEqual(len(buttons), 1)
        self.assertIn('sab_can_open_finished_output', buttons[0].get('invisible'))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            production._sab_book_finished_output(category, 300.0, 'SYN fehlendes Material')
        Wizard = self.env['sab.finished.output.wizard'].with_context(default_production_id=production.id)
        preview = Wizard.create(Wizard.default_get(['production_id', 'direct_value', 'direct_known', 'cost_status']))
        self.assertFalse(preview.direct_known)
        self.assertEqual(preview.action_sab_open_cost_material(), production.action_sab_view_dispatch_material())
        self.assertEqual(preview.action_sab_open_cost_commissioning(), production.action_sab_view_dispatch_commissioning())
        self.assertEqual(preview.action_sab_open_cost_times(), production.action_sab_view_dispatch_time_entries())
        material = preview.action_sab_open_cost_material_booking()
        self.assertEqual(material['res_id'], production.id)
        self.assertEqual(material['res_model'], production._name)
        times = preview.action_sab_open_cost_time_booking()
        self.assertEqual(times['res_model'], 'sab.dispatch.time.wizard')
        self.assertEqual(self.env[times['res_model']].browse(times['res_id']).production_id, production)
        self.assertFalse(production._sab_finished_output_move())
        # Exercise the actual native output accounting and quant path independently
        # of the separately tested material-source prerequisite.
        source = self.env['stock.location'].create({
            'name': 'SYN Produktionsort', 'usage': 'production', 'company_id': order.company_id.id})
        Move = self.env['stock.move']
        before = Move.search_count([])
        with patch.object(type(production), '_sab_finished_output_material_source',
                          return_value=(source, 200.0)):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                production._sab_book_finished_output(category, 100.0, 'SYN zu niedriger Wert')
            Wizard = self.env['sab.finished.output.wizard'].with_context(default_production_id=production.id)
            defaults = Wizard.default_get(['production_id', 'direct_value', 'direct_known', 'cost_status'])
            self.assertEqual(defaults['direct_value'], 200.0)
            self.assertTrue(defaults['direct_known'])
            wizard = Wizard.create(dict(defaults, category_id=category.id, auxiliary_value=30.0,
                                        other_value=70.0, reason='SYN belegte Zusatzkosten', confirmed=True))
            self.assertEqual(wizard.value, 300.0)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_book()
            wizard.costs_confirmed = True
            with self.assertRaisesRegex(ValidationError, 'Kosten neu prüfen'), self.env.cr.savepoint():
                wizard.direct_value = 199.0
                wizard.action_book()
            wizard.action_refresh_costs()
            self.assertEqual(wizard.direct_value, 200.0)
            self.assertFalse(wizard.costs_confirmed)
            self.assertFalse(wizard.confirmed)
            wizard.write({'costs_confirmed': True, 'confirmed': True})
            wizard.action_book()
            move = production._sab_finished_output_move()
            self.assertEqual(move.sab_finished_cost_breakdown, {'version': 1, 'direct': 200.0,
                'auxiliary': 30.0, 'other': 70.0, 'total': 300.0})
            wizard.action_book()
            self.assertEqual(production._sab_finished_output_move(), move)
        self.assertEqual(Move.search_count([]), before + 1)
        production.invalidate_recordset()
        self.assertFalse(production.sab_can_open_finished_output)
        self.assertEqual(production.action_sab_open_finished_output()['res_model'], 'stock.move')
        self.assertEqual(move.state, 'done')
        self.assertEqual(move.quantity, 3)
        self.assertEqual(move.value, 300.0)
        self.assertEqual(move.sab_finished_production_id, production)
        self.assertEqual(move.location_id, source)
        self.assertEqual(move.location_dest_id, order.warehouse_id.lot_stock_id)
        self.assertFalse(move.is_inventory)
        for followup in (preview.action_sab_open_cost_material_booking, preview.action_sab_open_cost_time_booking):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                followup()
        self.assertFalse(other._sab_finished_output_move())
        quants = self.env['stock.quant'].search([
            ('product_id', '=', move.product_id.id), ('location_id', '=', move.location_dest_id.id)])
        self.assertEqual(sum(quants.mapped('quantity')), 3)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            move.write({'product_uom_qty': 6})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            move.copy()
        production.action_sab_release_for_dispatch()
        wizard = self.env['sab.cabinet.delivery.wizard'].browse(
            production.action_sab_prepare_cabinet_delivery()['res_id'])
        self.assertEqual(wizard.line_ids.product_id, move.product_id)
        self.assertEqual(wizard.line_ids.eligible_product_ids, move.product_id)
        rows = {r['name']: r for r in order._sab_cabinet_evaluation_rows(order)}
        self.assertEqual(rows['UV1']['delivery_mode'], 'stock')
        self.assertEqual(rows['UV1']['stock_qty'], 3)
        self.assertEqual(rows['UV1']['delivered_qty'], 0)
        self.assertEqual(rows['UV1']['reserved_delivery_qty'], 0)
        self.assertEqual(rows['UV1']['open_delivery_qty'], 3)
        self.assertIsNone(rows['UV2']['delivered_qty'])
        self.assertEqual(rows['UV1']['finished_value'], 300.0)
        self.assertEqual(rows['UV1']['auxiliary_actual'], 30.0)
        self.assertEqual(rows['UV1']['other_actual'], 70.0)
        self.assertIsNone(rows['UV2']['auxiliary_actual'])
        self.assertIsNone(rows['UV2']['finished_value'])
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            move.write({'sab_finished_cost_breakdown': {}})
        # The inventory receipt and actual customer dispatch are distinct evidence.
        # The existing native output fixture above isolates the material source;
        # every subsequent picking, reservation, return and quant is native.
        self.assertEqual(production.sab_finished_output_status, 'Eingelagert')
        self.assertEqual(production.sab_booking_output, 'Erstellen')
        self.assertEqual(production.sab_booking_route, 'Lagerlieferung')
        self.assertIn('0/3 geliefert', production.sab_booking_delivery_quantities)
        # The synthetic output fixture deliberately bypasses actual source costs.
        # Its booked stock evidence must not hide missing material and time proofs.
        self.assertEqual(production.sab_booking_material, 'Bedarf prüfen')
        self.assertEqual(production.sab_booking_time, 'Fehlt')
        self.assertFalse(production.sab_booking_editable)
        self.assertFalse(production.sab_booking_can_store)
        self.assertIn('Nachbuchung gesperrt', production.sab_booking_note)
        with patch.object(type(production), '_sab_production_cost_review',
                          side_effect=ValidationError('SYN Kostennachweis unlesbar')):
            production.invalidate_recordset()
            self.assertEqual(production.sab_booking_material, 'Prüfen')
            self.assertEqual(production.sab_booking_time, 'Prüfen')
            self.assertEqual(production.sab_booking_output, 'Erstellen')
            self.assertIn('0/3 geliefert', production.sab_booking_delivery_quantities)
            self.assertFalse(production.sab_booking_editable)
        production.invalidate_recordset()
        queue = self.env.ref('sab_project.view_sab_dispatch_booking_list')._get_combined_arch()
        self.assertTrue(queue.xpath('//field[@name="sab_finished_output_status"]'))
        self.assertTrue(queue.xpath('//field[@name="sab_booking_delivery_quantities"]'))
        self.assertTrue(queue.xpath('//field[@name="sab_booking_route"]'))
        self.assertTrue(queue.xpath('//button[@name="action_sab_open_finished_output"]'))
        self.assertTrue(queue.xpath('//button[@name="action_sab_view_finished_output"]'))

        def stock_dispatch(selection, quantity):
            selection.picking_type_id = order.warehouse_id.out_type_id
            selection.line_ids.quantity = quantity
            picking = self.env['stock.picking'].browse(selection.action_create_delivery_draft()['res_id'])
            self.assertEqual(picking.state, 'draft')
            self.assertIn('%s vorbereitet' % quantity, production.sab_booking_delivery_quantities)
            picking.action_sab_reserve_cabinets()
            picking.action_sab_book_cabinets()
            self.assertEqual(picking.state, 'done')
            self.assertEqual(production.sab_finished_output_status, 'Eingelagert')
            return picking

        def on_hand():
            return sum(self.env['stock.quant'].search([
                ('product_id', '=', move.product_id.id),
                ('location_id', '=', move.location_dest_id.id)]).mapped('quantity'))

        first = stock_dispatch(wizard, 1)
        self.assertEqual(production.sab_booking_output, 'Teillieferung')
        self.assertIn('1/3 geliefert', production.sab_booking_delivery_quantities)
        remaining = self.env['sab.cabinet.delivery.wizard'].browse(
            production.action_sab_prepare_cabinet_delivery()['res_id'])
        self.assertEqual(remaining.line_ids.available_quantity, 2)
        stock_dispatch(remaining, 2)
        self.assertEqual(production.sab_booking_output, 'Geliefert')
        self.assertIn('3/3 geliefert', production.sab_booking_delivery_quantities)
        self.assertEqual(on_hand(), 0)

        correction = self.env['stock.picking'].browse(first.action_sab_prepare_cabinet_return()['res_id'])
        self.assertEqual(production.sab_booking_output, 'Rücknahme offen')
        correction.action_sab_book_cabinets()
        self.assertEqual(production.sab_booking_output, 'Teillieferung')
        self.assertIn('2/3 geliefert', production.sab_booking_delivery_quantities)
        self.assertIn('1 auswählbar', production.sab_booking_delivery_quantities)
        self.assertEqual(on_hand(), 1)
        self.assertEqual(production._sab_finished_output_move(), move)

        # The other cabinet follows the direct route of the very same order.
        other.step_ids.sorted('sequence')[0].action_done()
        other.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        other.action_mark_done()
        other.action_sab_release_for_dispatch()
        self.assertEqual(other.sab_booking_route, 'Direkt möglich')
        count = self.env['stock.picking'].search_count([('sab_dispatch_order_id', '=', order.id)])
        with self.assertRaisesRegex(ValidationError, 'Lagerlieferweg'), self.env.cr.savepoint():
            (production | other).action_sab_prepare_direct_delivery_quantities()
        with self.assertRaisesRegex(ValidationError, 'Lagerlieferweg'), self.env.cr.savepoint():
            production.action_sab_direct_delivery()
        overview = self.env['sab.cabinet.delivery.wizard'].browse(
            order.action_sab_create_order_cabinet_delivery()['res_id'])
        stock_line = overview.line_ids.filtered(lambda line: line.production_id == production)
        direct_line = overview.line_ids.filtered(lambda line: line.production_id == other)
        self.assertEqual(stock_line.delivery_route, 'Lagerlieferung')
        self.assertEqual(stock_line.direct_available_quantity, 0)
        self.assertEqual(direct_line.delivery_route, 'Direkt möglich')
        self.assertEqual(direct_line.direct_available_quantity, 1)
        overview.picking_type_id = False
        general_view = self.env.ref('sab_project.view_sab_cabinet_delivery_wizard_form')._get_combined_arch()
        self.assertFalse(general_view.xpath('//field[@name="picking_type_id"]')[0].get('required'))
        self.assertTrue(general_view.xpath('//button[@name="action_sab_select_direct_quantities"]'))
        row_selection = self.env['sab.cabinet.delivery.wizard'].browse(
            direct_line.action_sab_select_direct_quantities()['res_id'])
        self.assertEqual(row_selection.line_ids.production_id, other)
        self.assertEqual(row_selection.line_ids.quantity, 1)
        with self.assertRaisesRegex(ValidationError, 'Lagerlieferweg'), self.env.cr.savepoint():
            stock_line.action_sab_select_direct_quantities()
        selection = self.env['sab.cabinet.delivery.wizard'].browse(
            overview.action_sab_open_direct_quantities()['res_id'])
        self.assertEqual(selection.line_ids.production_id, other)
        self.assertEqual(selection.line_ids.quantity, 0)
        selected = self.env['sab.cabinet.delivery.wizard'].browse(
            other.action_sab_prepare_direct_delivery_quantities()['res_id'])
        self.assertEqual(selected.line_ids.production_id, other)
        self.assertEqual(selected.line_ids.quantity, 1)
        direct_view = self.env.ref('sab_project.view_sab_direct_delivery_quantities_form')._get_combined_arch()
        self.assertTrue(direct_view.xpath('//button[@name="action_sab_reload_direct_quantities"]'))
        self.assertTrue(direct_view.xpath('//field[@name="direct_available_quantity"]'))
        self.assertEqual(selected.action_sab_reload_direct_quantities()['views'],
                         [(self.env.ref('sab_project.view_sab_direct_delivery_quantities_form').id, 'form')])
        self.assertEqual(selected.line_ids.production_id, other)
        self.assertEqual(selected.line_ids.quantity, 1)
        self.assertFalse(selected.reload_notice)
        selection.action_sab_reload_direct_quantities()
        self.assertEqual(selection.line_ids.production_id, other)
        self.assertEqual(selection.line_ids.quantity, 0)
        self.assertEqual(self.env['stock.picking'].search_count([('sab_dispatch_order_id', '=', order.id)]), count)
        self.assertEqual(on_hand(), 1)
        direct = self.env['stock.picking'].browse(other.action_sab_dispatch_document()['res_id'])
        selected.action_sab_reload_direct_quantities()
        self.assertEqual(selected.line_ids.production_id, other)
        self.assertEqual(selected.line_ids.direct_available_quantity, 0)
        self.assertEqual(selected.line_ids.quantity, 0)
        self.assertIn('UV2', selected.reload_notice)
        self.assertEqual(self.env['stock.picking'].search_count([('sab_dispatch_order_id', '=', order.id)]), count + 1)
        self.assertEqual(on_hand(), 1)
        refreshed_overview = self.env['sab.cabinet.delivery.wizard'].browse(
            order.action_sab_create_order_cabinet_delivery()['res_id'])
        self.assertFalse(refreshed_overview.line_ids.filtered(lambda line: line.production_id == other).product_id)
        self.assertTrue(direct.sab_direct_dispatch)
        self.assertEqual(other.sab_booking_route, 'Direktlieferung')
        self.assertEqual(other.sab_booking_output, 'Entwurf')
        self.assertIn('0/1 geliefert', other.sab_booking_delivery_quantities)
        direct.action_sab_confirm_direct_delivery()
        self.assertEqual(other.sab_booking_output, 'Geliefert')
        self.assertIn('1/1 geliefert', other.sab_booking_delivery_quantities)
        self.assertFalse(other._sab_finished_output_move())
        self.assertIn('Lieferbeleg vorhanden', other.sab_finished_output_status)
        self.assertEqual(production.sab_booking_output, 'Teillieferung')
        self.assertFalse(order.invoice_ids)

    def test_sab_cabinet_evaluation_includes_unstarted_and_booked_hours(self):
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV1', 'UV2'))
        boms = self.cabinets(order)
        boms.action_release()
        production = self.env['sab.production.order'].browse(boms[0].action_create_production_order()['res_id'])
        self.env['sab.time.entry'].create({
            'name': 'SYN Mechanik', 'production_step_id': production.step_ids[0].id,
            'activity_type': 'mechanical', 'hours': 2.5, 'state': 'confirmed'})
        self.env['sab.time.entry'].create({
            'name': 'SYN Sonstige Tätigkeit', 'production_step_id': production.step_ids[0].id,
            'activity_type': 'documentation', 'hours': 0.75, 'state': 'confirmed'})
        self.env['sab.time.entry'].create({
            'name': 'SYN Entwurf', 'production_step_id': production.step_ids[0].id,
            'activity_type': 'mechanical', 'hours': 1.0, 'state': 'draft'})
        action = order.action_sab_cabinet_evaluation()
        self.assertEqual(action['res_id'], order.id)
        self.assertEqual(action['views'], [(self.env.ref('sab_project.view_sab_cabinet_evaluation_form').id, 'form')])
        rows = order._sab_cabinet_evaluation_rows(order)
        by_name = {row['name']: row for row in rows}
        self.assertEqual(set(by_name), {'UV1', 'UV2'})
        self.assertEqual(by_name['UV1']['actual'], 3.25)
        self.assertEqual(by_name['UV1']['actual_other'], 0.75)
        self.assertIsNone(by_name['UV2']['actual_other'])
        self.assertEqual(by_name['UV1']['actual_mechanical'], 2.5)
        self.assertEqual(by_name['UV1']['draft'], 1.0)
        self.assertIsNone(by_name['UV2']['actual'])
        self.assertEqual(by_name['UV1']['material'], 60.0)
        self.assertEqual(by_name['UV2']['material'], 60.0)
        self.assertEqual(by_name['UV1']['ntg_planned'], 0.0)
        self.assertEqual(by_name['UV1']['planned_with_ntg'], by_name['UV1']['planned'])
        self.assertIn('UV1', order.sab_cabinet_evaluation_html)
        self.assertIn('UV2', order.sab_cabinet_evaluation_html)
        self.assertIn('2.50 h', order.sab_cabinet_evaluation_html)
        root = etree.HTML(str(order.sab_cabinet_evaluation_html))
        # Both tables have their own responsive wrapper. Locate time by its heading.
        time_total, = root.xpath('//table[thead/tr/th[6][normalize-space(.)="Ist gebucht"]]/tbody/tr[last()]')
        self.assertEqual(time_total.xpath('string(td[1])'), 'Verteiler gesamt')
        self.assertIn('3.25 h', time_total.xpath('string(td[6])'))
        self.assertIn('1/2 Verteiler ohne Nachweis', time_total.xpath('string(td[6])'))
        self.assertEqual(time_total.xpath('string(td[7])'), 'Nicht erfasst')
        self.assertIn('Abweichung', time_total.xpath('string(td[8])'))
        self.assertIn('Nicht erfasst', time_total.xpath('string(td[8])'))
        self.assertIn('0.75 h', time_total.xpath('string(td[11])'))
        self.assertIn('Sonstige Ist-Zeiten', str(order.sab_cabinet_evaluation_html))
        self.assertIn('Projektzeiten an Fertigungsaufträgen außerhalb des ausgewerteten Verteilerumfangs',
                      str(order.sab_cabinet_evaluation_html))

        # Project-level time and another commissioned order must not disappear
        # or enter the current cabinet subtotal when only this order is evaluated.
        Time = self.env['sab.time.entry']
        Time.create({'name': 'SYN Projektzeit', 'project_id': order.sab_project_id.id,
                     'activity_type': 'engineering', 'hours': 2.0, 'state': 'confirmed'})
        Time.create({'name': 'SYN Projektzeit offen', 'project_id': order.sab_project_id.id,
                     'activity_type': 'engineering', 'hours': 0.5, 'state': 'draft'})
        other_order = self.order(names=('UV3',))
        other_bom = self.cabinets(other_order)
        other_bom.action_release()
        other_production = self.env['sab.production.order'].browse(
            other_bom.action_create_production_order()['res_id'])
        Time.create({'name': 'SYN anderer Auftrag', 'production_step_id': other_production.step_ids[0].id,
                     'activity_type': 'mechanical', 'hours': 4.0, 'state': 'confirmed'})
        Time.create({'name': 'SYN anderer Auftrag offen', 'production_step_id': other_production.step_ids[0].id,
                     'activity_type': 'wiring', 'hours': 1.0, 'state': 'draft'})
        gaps = order._sab_cabinet_evaluation_project_time_gaps(rows)
        self.assertEqual(gaps, {'unassigned': (2.0, 0.5), 'outside': (4.0, 1.0),
                                'total': (9.25, 2.5)})
        all_rows = order._sab_cabinet_evaluation_rows(order | other_order)
        self.assertEqual(order._sab_cabinet_evaluation_project_time_gaps(all_rows),
                         {'unassigned': (2.0, 0.5), 'outside': (0.0, 0.0), 'total': (9.25, 2.5)})
        self.assertEqual(by_name['UV1']['actual'], 3.25)
        review = order.action_sab_cabinet_evaluation_project_times()
        self.assertEqual(review['res_model'], 'sab.time.entry')
        self.assertEqual(review['domain'], [('id', 'in', Time.search([
            ('project_id', '=', order.sab_project_id.id)]).ids)])
        self.assertEqual(review['views'], [(self.env.ref(
            'sab_project.view_sab_cabinet_evaluation_time_list').id, 'list')])
        self.assertFalse(review['context']['create'])
        order.invalidate_recordset(['sab_cabinet_evaluation_html'])
        self.assertIn('Projekt gesamt – alle Zeitbuchungen', str(order.sab_cabinet_evaluation_html))
        self.assertIn('9.25 h gebucht / 2.50 h offen', str(order.sab_cabinet_evaluation_html))

    def test_sab_cabinet_evaluation_discloses_flat_lv_without_assignment(self):
        self.env.ref('project.group_project_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'lv',
        })
        line = self.env['sab.offer.calculation.line'].create({
            'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 2,
        })
        self.assertFalse(line.parent_cabinet_id)
        self.assertEqual(order.action_sab_cabinet_evaluation()['res_id'], order.id)
        self.assertFalse(order._sab_cabinet_evaluation_rows(order))
        gaps = order._sab_cabinet_evaluation_gaps(order)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]['material'], 40.0)
        self.assertEqual(gaps[0]['auxiliary'], line.auxiliary_purchase_total)
        self.assertEqual(gaps[0]['planned'], line.total_hours)
        html = str(order.sab_cabinet_evaluation_html)
        self.assertIn('Kalkulationsposition ohne Verteiler', html)
        self.assertIn('Nicht zugeordnete Positionen', html)
        self.assertIn(line.description, html)
        arch = self.env.ref('sab_project.view_sab_cabinet_evaluation_button')._get_combined_arch()
        buttons = arch.xpath('//button[@name="action_sab_cabinet_evaluation"]')
        self.assertTrue(buttons)
        self.assertTrue(all('sab_calculation_source' not in (b.get('invisible') or '') for b in buttons))
        assigned = self.order(names=('UV1',))
        self.assertFalse(assigned._sab_cabinet_evaluation_gaps(assigned))

    def test_sab_cabinet_evaluation_subtotals_preserve_unknowns_and_currencies(self):
        from types import SimpleNamespace
        from ..models.sab_cabinet_evaluation import _known_subtotal, _currency_total_text
        self.assertEqual(_known_subtotal([2.5, None]), (2.5, 1))
        self.assertEqual(_known_subtotal([None, None]), (None, 2))
        self.assertEqual(_known_subtotal([0.0, None]), (0.0, 1))
        self.assertEqual(_known_subtotal([2.5, 1.0]), (3.5, 0))
        eur = SimpleNamespace(id=1, name='EUR')
        usd = SimpleNamespace(id=2, name='USD')
        rows = [dict(currency=eur, amount=10), dict(currency=usd, amount=20),
                dict(currency=eur, amount=5)]
        result = _currency_total_text(rows, 'currency', lambda members, currency:
            str(sum(row['amount'] for row in members)))
        self.assertEqual(result, 'EUR: 15; USD: 20')
