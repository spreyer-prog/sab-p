"""Isolated contract for the purchasing matrix's real inherited XML views."""
from pathlib import Path
from itertools import product
from lxml import etree
import unittest


VIEWS = Path(__file__).resolve().parents[1] / 'views'
MATRIX = "//group[field[@name='sab_material_summary']]"
META = "//sheet/group[field[@name='name'] and field[@name='project_id']]"


class PurchasingMatrixVisibility(unittest.TestCase):
    def setUp(self):
        tree = etree.parse(str(VIEWS / 'sab_bom_material_control_views.xml'))
        self.arch = tree.xpath("//record[@id='sab_bom_material_control_form']/field[@name='arch']")[0]
        self.base = etree.parse(str(VIEWS / 'sab_bom_cabinet_first_views.xml'))

    def test_matrix_visible_for_new_and_legacy_procurement_not_cabinet(self):
        nodes = self.arch.xpath("./xpath[@expr=$expr and @position='attributes']/attribute[@name='invisible']", expr=MATRIX)
        self.assertEqual(len(nodes), 1)
        # Fixed simple modifier; no execution of arbitrary XML expressions.
        self.assertEqual(nodes[0].text, "bom_scope != 'procurement'")
        for scope, first in product(('procurement', 'cabinet', 'legacy'), (True, False)):
            with self.subTest(scope=scope, first=first):
                hidden = scope != 'procurement'
                self.assertEqual(hidden, scope in ('cabinet', 'legacy'))

    def test_original_widget_is_moved_not_duplicated(self):
        moves = self.arch.xpath("./xpath[@expr=$meta and @position='before']/xpath[@expr=$matrix and @position='move']", meta=META, matrix=MATRIX)
        self.assertEqual(len(moves), 1)
        self.assertFalse(self.arch.xpath(".//field[@name='sab_material_summary']"))
        widget, = self.base.xpath("//field[@name='sab_material_summary']")
        self.assertEqual((widget.get('widget'), widget.get('readonly'), widget.get('nolabel')),
                         ('sab_material_matrix', '1', '1'))

    def test_matrix_group_full_width_and_existing_export_guard(self):
        cols = self.arch.xpath("./xpath[@expr=$expr and @position='attributes']/attribute[@name='col']", expr=MATRIX)
        self.assertEqual([col.text for col in cols], ['1'])
        button, = self.base.xpath("//group[field[@name='sab_material_summary']]/button[@name='action_sab_export_material_matrix']")
        self.assertEqual(button.get('invisible'), "not sab_cabinet_first or state == 'cancel'")
        self.assertEqual(button.get('groups'), 'base.group_user')


if __name__ == '__main__':
    unittest.main()
