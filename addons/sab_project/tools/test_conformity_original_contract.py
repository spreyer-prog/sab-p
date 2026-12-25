"""Isolated original-document/UI contract checks, without Odoo or PostgreSQL.

Original SAB-P six-page conformity set: page 1 overview, page 2 inspection
checklist, pages 3-6 manufacturer, DGUV V3, EMV and low-voltage declarations.
These checks protect structure; they are not a visual PDF comparison.
"""
from pathlib import Path
import unittest
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "views/sab_production_document_views.xml"
REPORT = ROOT / "report/sab_production_document_report_conformity.xml"

class TestConformityOriginalContract(unittest.TestCase):
    def test_inspector_and_date_are_editable_for_conformity(self):
        document = etree.parse(str(VIEW))
        fields = document.xpath(
            "//record[@id='view_sab_production_document_form']"
            "//group[@string='Prüfer und Prüfdatum']"
        )
        self.assertEqual(len(fields), 1)
        self.assertIn("'conformity'", fields[0].get("invisible", ""))
        self.assertEqual(
            [field.get("name") for field in fields[0].xpath("./field")],
            ["inspector_name", "inspection_date"],
        )

    def _both_report_paths(self):
        document = etree.parse(str(REPORT))
        for template in ("report_sab_production_document_conformity",
                         "report_sab_conformity_studio_page"):
            pages = document.xpath(
                "//template[@id='%s']//div[@class='sab-conf-page']" % template
            )
            yield template, pages

    def test_original_six_page_order_and_dynamic_identification(self):
        markers = ("Deckblatt", "Prüfprotokoll", "Erklärung des Herstellers",
                   "Bestätigung der DGUV V3", "(EMV)", "(Niederspannungsrichtlinie)")
        for template, pages in self._both_report_paths():
            with self.subTest(template=template):
                self.assertEqual(len(pages), 6)
                for index, marker in enumerate(markers):
                    rendered = etree.tostring(pages[index], encoding="unicode")
                    self.assertIn(marker, rendered)
                    self.assertIn("keine Konformitätsfreigabe", rendered)
                    if index == 1:
                        self.assertIn("sab_conf_production['date']", rendered)
                        self.assertIn("sab_conf_production['inspector']", rendered)
                        self.assertEqual(len(pages[index].xpath(".//span[contains(@t-out, \"sab_conf_production['checks']\")]")), 50)
                    else:
                        self.assertIn("doc.inspection_date", rendered)
                        self.assertIn("doc.inspector_name", rendered)

    def test_document_dispatch_inheritance_does_not_target_nested_else(self):
        # Odoo applies these sibling extensions in priority order (999, 1020).
        # Reproduce the actual insertion selectors on the base architecture.
        from copy import deepcopy
        report_dir = REPORT.parent
        base = etree.parse(str(report_dir / "sab_production_document_report_exact.xml"))
        dispatch = base.xpath("//t[@t-foreach='docs']/div")[0]
        fallback = dispatch.xpath("./t[@t-else]")[0]
        for filename, kind in (
            ("sab_production_document_report_folder_label.xml", "folder_label"),
            (REPORT.name, "conformity"),
        ):
            extension = etree.parse(str(report_dir / filename))
            insertion = extension.xpath("//template[@inherit_id]/xpath")[0]
            self.assertEqual(insertion.get("position"), "before")
            targets = base.xpath(insertion.get("expr"))
            self.assertEqual(targets, [fallback], filename)
            branch = deepcopy(insertion[0])
            self.assertEqual(branch.get("t-elif"), "doc.document_type == '%s'" % kind)
            fallback.addprevious(branch)
            self.assertEqual(branch.getparent(), dispatch)
        self.assertEqual(len(dispatch.xpath("./t[@t-elif=\"doc.document_type == 'conformity'\"]")), 1)
        self.assertEqual(len(dispatch.xpath("./t[@t-elif=\"doc.document_type == 'folder_label'\"]")), 1)
        self.assertEqual(dispatch[-1], fallback)

    def test_original_inspection_checklist_rows_are_not_lost(self):
        expected = (
            [f"1.{i}" for i in range(8)] +
            [f"2.{i}" for i in range(4)] +
            [f"3.{i}" for i in range(5)] +
            [f"4.{i}" for i in range(4)] +
            ["5.0"] +
            [f"6.{i}" for i in range(3)]
        )
        for template, pages in self._both_report_paths():
            with self.subTest(template=template):
                self.assertEqual(len(pages), 6)
                rows = [text.strip() for text in pages[1].xpath(".//td[1]/text()") if text.strip()]
                self.assertEqual([x for x in rows if x in expected], expected)

if __name__ == "__main__":
    unittest.main(verbosity=2)
