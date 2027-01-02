"""Synthetic regression for visible original-workbook formula caches."""
import importlib.util
from pathlib import Path
import unittest
from lxml import etree as ET

spec = importlib.util.spec_from_file_location(
    "sab_original_excel", Path(__file__).resolve().parents[1]
    / "addons/sab_project/models/sab_original_excel.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class OriginalFolderContract(unittest.TestCase):
    def test_folder_barcode_cache_and_empty_reference(self):
        ns = module.NS
        root = ET.Element(ns + "worksheet")
        for addr in ("A4", "A7", "A10", "A15", "A22", "A23", "A24", "A25"):
            cell = ET.SubElement(root, ns + "c", r=addr)
            ET.SubElement(cell, ns + "f").text = "0"
            ET.SubElement(cell, ns + "v").text = "0"
        values = ("SYN-123", "SYN Projekt", "UV3", "SYN Kunde", "", "")
        module.refresh_print_formula_caches(root, "Ordner", values)
        self.assertEqual(root.find(f".//{ns}c[@r='A22']/{ns}v").text, "*SYN-123*")
        module.refresh_print_formula_caches(root, "Ordner", ("", *values[1:]))
        self.assertEqual(root.find(f".//{ns}c[@r='A22']/{ns}v").text, "")

    def test_cover_type_is_not_cabinet(self):
        values = ("SYN-123", "SYN Projekt", "UV3", "SYN Kunde", "", "")
        self.assertEqual(module.original_cover_fields(values, {"B5": "SYN-TYP"}),
                         {"G13": "SYN Kunde", "G14": "SYN-123",
                          "G15": "SYN Projekt / UV3", "G17": "SYN-TYP"})
        self.assertIs(module.original_cover_fields(values, {})["G17"], False)

    def test_proof_identity_must_match(self):
        identity = dict(project_reference="SYN-123", project_name="SYN Projekt",
                        customer_name="SYN Kunde", cabinet_name="UV3")
        check = module.protocol_matches_print_identity
        self.assertTrue(check(identity, identity, "SN1", "SN1"))
        self.assertFalse(check(identity, identity, "SN2", "SN1"))
        self.assertFalse(check(dict(identity, customer_name="SYN OTHER"), identity, "SN1", "SN1"))
        self.assertFalse(check({}, identity, "SN1", "SN1"))


    def test_batch_exact_bytes(self):
        from io import BytesIO
        from zipfile import ZipFile
        data = module.package_cabinets(2, [(1, b'first'), (2, b'second')])
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ['Schrank-001.zip', 'Schrank-002.zip'])
            self.assertEqual(archive.read('Schrank-001.zip'), b'first')
            self.assertEqual(archive.read('Schrank-002.zip'), b'second')

    def test_batch_invalid_sets(self):
        for count, entries in [(0, []), (2, [(1, b'a')]), (2, [(1,b'a'),(1,b'b')]), (1, [(2,b'a')]), (1, [(True,b'a')]), (1, [(1,b'')]), (1, [(1,'text')])]:
            with self.subTest(count=count, entries=entries), self.assertRaises(ValueError):
                module.package_cabinets(count, entries)


    def test_original_print_profile_geometry_and_instructions(self):
        ns = module.NS
        root = ET.Element(ns + 'worksheet')
        props = ET.SubElement(root, ns + 'sheetPr')
        ET.SubElement(props, ns + 'pageSetUpPr', fitToPage='1')
        ET.SubElement(root, ns + 'sheetData')
        setup = ET.SubElement(root, ns + 'pageSetup', {'fitToWidth': '1',
            'fitToHeight': '1', module.RID: 'rId1', 'paperSize': '9'})
        profile = dict(paper_kind='custom', orientation='portrait', width_mm=38.,
                       height_mm=190., margin_top_mm=2., margin_bottom_mm=3.,
                       margin_left_mm=1., margin_right_mm=1., scale_percent=90.,
                       copies=2, printer_name='SYN DYMO')
        self.assertTrue(module.apply_original_print_profile(root, profile))
        self.assertEqual((setup.get('paperWidth'), setup.get('paperHeight'),
                          setup.get('copies'), setup.get('scale')), ('38mm', '190mm', '2', '90'))
        self.assertNotIn(module.RID, setup.attrib)
        self.assertNotIn('fitToWidth', setup.attrib)
        self.assertEqual(root.find('.//' + ns + 'pageSetUpPr').get('fitToPage'), '0')
        self.assertAlmostEqual(float(root.find(ns + 'pageMargins').get('top')), 2/25.4)
        instructions = module.original_print_instructions({'Ordner': profile,
            'Endprüfung': {'problem': 'Unterschiedliche Profile'}}, 3)
        self.assertIn('Ordner: SYN DYMO, 38 × 190 mm, 2 Exemplar(e), 90 %', instructions)
        self.assertIn('Unterschiedliche Profile', instructions)
        self.assertIn('Materialliste: 3', instructions)
        for override in ({'scale_percent': 9}, {'scale_percent': 90.5}, {'width_mm': float('nan')},
                         {'margin_left_mm': 38}, {'copies': True}, {'printer_name': 'x\ny'},
                         {'paper_kind': 'a4'}, {'problem': 'conflict'}):
            before = ET.tostring(root)
            with self.subTest(override=override):
                self.assertFalse(module.apply_original_print_profile(root, dict(profile, **override)))
                self.assertEqual(ET.tostring(root), before)


if __name__ == "__main__":
    unittest.main()
