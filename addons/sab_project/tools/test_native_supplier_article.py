"""Isolated checks of actual native order supplier preflight and description."""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace as Record
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_purchase_bridge.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
TODAY = date(2026, 12, 12)
SCOPE = {"ValidationError": ValidationError, "_": lambda value: value,
         "fields": Record(Date=Record(today=lambda: TODAY))}
METHODS = [node for node in ast.walk(TREE) if isinstance(node, ast.FunctionDef)
           and node.name in {"_sab_check_native_supplier_articles",
                             "_sab_native_supplier_line_description"}]
exec(compile(ast.Module(body=METHODS, type_ignores=[]), str(SOURCE), "exec"), SCOPE)
preflight = SCOPE["_sab_check_native_supplier_articles"]
description = SCOPE["_sab_native_supplier_line_description"]


def requirement(**overrides):
    product = Record(id=1)
    article = Record(active=True, odoo_product_id=product,
                     product_id=Record(odoo_product_id=product),
                     valid_from=False, valid_until=False,
                     supplier_article_number="001SL1922A00")
    article.__dict__.update(overrides)
    return Record(name="BED UV1", odoo_product_id=product, supplier_product_id=article)


class TestNativeSupplierArticle(unittest.TestCase):
    def test_exact_native_product(self):
        self.assertTrue(preflight([requirement(), requirement()]))

    def test_legacy_fallback(self):
        self.assertTrue(preflight([requirement(odoo_product_id=False)]))

    def test_wrong_native_identity_even_if_legacy_matches(self):
        with self.assertRaises(ValidationError):
            preflight([requirement(), requirement(odoo_product_id=Record(id=2))])

    def test_inactive_article(self):
        with self.assertRaises(ValidationError):
            preflight([requirement(active=False)])

    def test_validity_boundaries_inclusive(self):
        self.assertTrue(preflight([requirement(valid_from=TODAY, valid_until=TODAY)]))

    def test_expired_or_future_article(self):
        for overrides in ({"valid_from": date(2026, 12, 13)}, {"valid_until": date(2026, 12, 11)}):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                preflight([requirement(**overrides)])

    def test_blank_reference(self):
        for value in (False, "", "  "):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                preflight([requirement(supplier_article_number=value)])

    def test_supplier_context_removed_exact_reference_preserved(self):
        req = requirement()
        req.ensure_one = Mock()
        req.env = Record(user=Record(lang="en_US"))
        req.odoo_product_id.with_context = Mock(return_value=Record(display_name="[1SL1922A00] Artikel"))
        actual = description(req, Record(lang="de_DE"))
        req.odoo_product_id.with_context.assert_called_once_with(
            lang="de_DE", partner_id=False, seller_id=False, display_default_code=True)
        self.assertEqual(actual, "[1SL1922A00] Artikel\nLieferanten-Art.-Nr.: 001SL1922A00")
        req.ensure_one.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
