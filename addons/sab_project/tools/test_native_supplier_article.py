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
                             "_sab_native_supplier_line_description",
                             "_validated_supplier_article_number",
                             "_document_supplier_reference"}]
exec(compile(ast.Module(body=METHODS, type_ignores=[]), str(SOURCE), "exec"), SCOPE)
description = SCOPE["_sab_native_supplier_line_description"]
COMPANY = Record(id=1)
OTHER_COMPANY = Record(id=2)


class Requirements(list):
    env = Record(company=COMPANY)


def preflight(requirements, company=None):
    return SCOPE["_sab_check_native_supplier_articles"](Requirements(requirements), company=company)


def requirement(**overrides):
    product = Record(id=1, active=True, company_id=False)
    partner = Record(id=7, active=True, company_id=False)
    supplier = Record(active=True, partner_id=partner)
    article = Record(active=True, odoo_product_id=product,
                     product_id=Record(odoo_product_id=product),
                     valid_from=False, valid_until=False,
                     supplier_article_number="001SL1922A00", supplier_id=supplier)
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

    def test_inactive_or_missing_supplier_and_contact(self):
        for supplier in (False, Record(active=False, partner_id=Record(active=True)),
                         Record(active=True, partner_id=False),
                         Record(active=True, partner_id=Record(active=False))):
            with self.subTest(supplier=supplier), self.assertRaisesRegex(ValidationError, "inaktiv oder fehlt"):
                preflight([requirement(supplier_id=supplier)])

    def test_inactive_product(self):
        req = requirement()
        req.odoo_product_id.active = False
        with self.assertRaisesRegex(ValidationError, "Artikel ist inaktiv"):
            preflight([req])

    def test_foreign_product_or_partner(self):
        for field in ("product", "partner"):
            req = requirement()
            record = req.odoo_product_id if field == "product" else req.supplier_product_id.supplier_id.partner_id
            record.company_id = OTHER_COMPANY
            with self.subTest(field=field), self.assertRaisesRegex(ValidationError, "anderen Unternehmen"):
                preflight([req])

    def test_explicit_order_company_not_active_company(self):
        req = requirement()
        req.odoo_product_id.company_id = OTHER_COMPANY
        req.supplier_product_id.supplier_id.partner_id.company_id = OTHER_COMPANY
        self.assertTrue(preflight([req], company=OTHER_COMPANY))
        with self.assertRaises(ValidationError):
            preflight([req])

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


class TestDocumentSupplierReference(unittest.TestCase):
    def make_line(self, project=True, stock=False, suite=True, display=False,
                  name="Artikel\nLieferanten-Art.-Nr.: 001SL1922A00"):
        return Record(display_type=display, order_id=Record(sab_is_suite_order=suite),
                      sab_purchase_requirement_id=project, sab_free_stock_article_id=stock, name=name)

    def test_valid_code_preserves_zeros_and_normalizes_padding(self):
        validate = SCOPE["_validated_supplier_article_number"]
        for raw, expected in (("001SL1922A00", "001SL1922A00"),
                              (" 001SL1922A00 ", "001SL1922A00"), ("1", "1")):
            with self.subTest(raw=raw):
                self.assertEqual(validate(requirement(supplier_article_number=raw).supplier_product_id, "BED"),
                                 expected)

    def test_invalid_multiline_or_blank_code_at_preflight(self):
        for raw in (False, "", "  ", "A\n1", "A\r1", "A\n", "\nA", "A\u20281", "A\v1"):
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                preflight([requirement(supplier_article_number=raw)])

    def test_document_uses_project_or_free_stock_without_master(self):
        read = SCOPE["_document_supplier_reference"]
        for project, stock in ((True, False), (False, True)):
            self.assertEqual(read(self.make_line(project, stock)), "001SL1922A00")

    def test_document_ignores_non_suite_unclassified_and_text(self):
        read = SCOPE["_document_supplier_reference"]
        for line in (self.make_line(suite=False), self.make_line(project=False),
                     self.make_line(stock=True), self.make_line(display="line_note")):
            self.assertFalse(read(line))

    def test_document_missing_duplicate_and_blank(self):
        read = SCOPE["_document_supplier_reference"]
        for name in ("Artikel", "Lieferanten-Art.-Nr.: ",
                     "Lieferanten-Art.-Nr.: 1\nLieferanten-Art.-Nr.: 2",
                     "Lieferanten-Art.-Nr.: 1\nLieferanten-Art.-Nr.: 1"):
            with self.subTest(name=name):
                self.assertFalse(read(self.make_line(name=name)))

    def prepare_description(self, code, display="[1SL1922A00] Artikel"):
        req = requirement(supplier_article_number=code)
        req.ensure_one = Mock()
        req.env = Record(user=Record(lang="en_US"))
        req.odoo_product_id.with_context = Mock(return_value=Record(display_name=display))
        return req

    def test_description_actual_selected_code(self):
        req = self.prepare_description(" 001SL1922A00 ")
        self.assertEqual(description(req, Record(lang="de_DE")),
                         "[1SL1922A00] Artikel\nLieferanten-Art.-Nr.: 001SL1922A00")
        req.odoo_product_id.with_context.assert_called_once_with(
            lang="de_DE", partner_id=False, seller_id=False, display_default_code=True)

    def test_description_rejects_injected_reference(self):
        for req in (self.prepare_description("A\nLieferanten-Art.-Nr.: 1"),
                    self.prepare_description("A", "Artikel\nLieferanten-Art.-Nr.: 1")):
            with self.assertRaises(ValidationError):
                description(req, Record(lang="de_DE"))


if __name__ == "__main__":
    unittest.main()
