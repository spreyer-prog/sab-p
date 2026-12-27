"""Source-level ordering contract; the native get_view test remains authoritative."""
from copy import deepcopy
from pathlib import Path
import unittest

from lxml import etree


VIEWS = Path(__file__).resolve().parents[1] / "views"


class TestOfferWorkspaceTabOrder(unittest.TestCase):
    def test_technical_ntg_reuses_commercial_action_for_revision_and_list(self):
        view = etree.parse(str(VIEWS / 'sale_order_views.xml'))
        technical, = view.xpath("//page[@name='sab_purchase_ntg_reviews']")
        button = "button[@name='action_sab_ntg_commercial']"
        original, = view.xpath("//page[@name='sab_ntg_billing']//" + button)
        direct, = technical.xpath('.//' + button + '[not(ancestor::list)]')
        row, = technical.xpath(".//field[@name='sab_purchase_ntg_review_ids']/list/" + button)
        self.assertEqual(direct.get('invisible'), 'not sab_purchase_ntg_review')
        self.assertTrue(row.getparent().xpath("./button[@name='action_sab_open_updated_offer']"))
        for entry in (direct, row, original):
            self.assertEqual((entry.get('type'), entry.get('string')), ('object', 'Kaufmännisch prüfen'))
            self.assertEqual(set(entry.get('groups').split(',')), {
                'sales_team.group_sale_manager', 'account.group_account_invoice', 'base.group_system'})
        self.assertFalse(technical.xpath(".//button[@name='action_sab_purchase_ntg_approve_customer' "
                                         "or @name='action_sab_purchase_ntg_no_bill']"))

    def test_base_and_switchboard_insertions_keep_calculation_first(self):
        base = etree.parse(str(VIEWS / "sale_order_views.xml"))
        switchboard = etree.parse(str(VIEWS / "sab_offer_switchboard_views.xml"))
        spec = base.xpath("//xpath[@expr=\"//notebook/page[@name='order_lines']\"][@position='before']")
        self.assertEqual(len(spec), 1)
        material = switchboard.xpath("//xpath[@expr=\"//page[@name='sab_calculation']\"][@position='after']/page[@name='sab_material_calculation']")
        self.assertEqual(len(material), 1)
        notebook = etree.XML("<notebook><page name='order_lines'/></notebook>")
        for page in spec[0].xpath("./page"):
            notebook[notebook.index(notebook[-1]):notebook.index(notebook[-1])] = [deepcopy(page)]
        calc = notebook.xpath("./page[@name='sab_calculation']")
        self.assertEqual(len(calc), 1)
        calc[0].addnext(deepcopy(material[0]))
        self.assertEqual([page.get("name") for page in notebook], [
            "sab_calculation", "sab_material_calculation", "sab_cabinet_delivery_schedule",
            "sab_purchase_ntg_reviews", "sab_ntg_billing", "order_lines",
        ])
        schedule, = notebook.xpath("./page[@name='sab_cabinet_delivery_schedule']")
        self.assertEqual(schedule.get("invisible"), "not sab_has_split_delivery")
        self.assertTrue(schedule.xpath("./field[@name='sab_schedule_cabinet_ids'][@readonly='1']"))
        technical, = notebook.xpath("./page[@name='sab_purchase_ntg_reviews']")
        billing, = notebook.xpath("./page[@name='sab_ntg_billing']")
        self.assertFalse(technical.xpath(".//button[contains(@name,'invoice') or contains(@name,'bill')]"))
        self.assertEqual(billing.get("invisible"), "sab_purchase_ntg_review or not sab_purchase_ntg_review_ids")
        self.assertTrue(billing.xpath(".//button[@name='action_sab_ntg_commercial']"))
        self.assertTrue(base.xpath("//header/button[@name='action_sab_send_ntg_offer']") or
                        base.xpath("//xpath/button[@name='action_sab_send_ntg_offer']"))


if __name__ == "__main__":
    unittest.main()
