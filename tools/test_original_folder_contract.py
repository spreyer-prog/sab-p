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


if __name__ == "__main__":
    unittest.main()
