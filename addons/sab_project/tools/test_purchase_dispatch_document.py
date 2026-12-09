"""Isolated commercial document digest regressions (no ORM)."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

spec = spec_from_file_location('dispatch_document', Path(__file__).resolve().parents[1]
                               / 'models' / 'sab_purchase_dispatch_document.py')
module = module_from_spec(spec)
spec.loader.exec_module(module)


def header(**changes):
    values = {key: (1 if kind == 'id' else None if kind == 'optional_id' else '')
              for key, kind in module.HEADER.items()}
    return {**values, **changes}


def line(**changes):
    return dict(line_id=1, sequence=10, display_type='', product_id=5, uom_id=6,
                name='Kupfer', quantity=2, price_unit='12.50', discount=0,
                date_planned='2026-12-10 08:00:00', tax_ids=[8, 9]) | changes


class DispatchDocumentTests(unittest.TestCase):
    def test_every_header_field_is_bound(self):
        base = header()
        original = module.dispatch_document_digest(base, [line()])
        for key, kind in module.HEADER.items():
            changed = 2 if kind.endswith('id') else 'Änderung'
            with self.subTest(key=key):
                self.assertNotEqual(original, module.dispatch_document_digest(
                    header(**{key: changed}), [line()]))

    def test_every_line_field_is_bound(self):
        original = module.dispatch_document_digest(header(), [line()])
        for key, value in line().items():
            changed = [10] if key == 'tax_ids' else 'Änderung' if isinstance(value, str) and key != 'price_unit' else 42
            with self.subTest(key=key):
                self.assertNotEqual(original, module.dispatch_document_digest(
                    header(), [line(**{key: changed})]))

    def test_order_and_numeric_canonicalization(self):
        a, b = line(), line(line_id=2, sequence=20)
        original = module.dispatch_document_digest(header(), [a, b])
        self.assertRegex(original, r'^[0-9a-f]{64}$')
        self.assertEqual(original, module.dispatch_document_digest(header(), [b,
            line(quantity='2.000', price_unit=12.5, discount=-0.0, tax_ids=[9, 8])]))
        self.assertNotEqual(original, module.dispatch_document_digest(header(), [a,
            line(line_id=2, sequence=5)]))

    def test_notes_and_empty_orders_are_bound(self):
        note = line(line_id=2, display_type='line_note', product_id=None, uom_id=None,
                    name='Lieferhinweis', quantity=0, price_unit=0, tax_ids=[])
        original = module.dispatch_document_digest(header(), [line(), note])
        self.assertNotEqual(original, module.dispatch_document_digest(header(), [line()]))
        self.assertNotEqual(original, module.dispatch_document_digest(header(), [line(),
            note | {'name': 'Neuer Lieferhinweis'}]))
        self.assertNotEqual(module.dispatch_document_digest(header(), []),
                            module.dispatch_document_digest(header(order_id=2), []))

    def test_invalid_inputs_fail_closed(self):
        invalid = [line(price_unit='NaN'), line(quantity=float('inf')), line(quantity=True),
                   line(line_id=0), line(product_id=False), line(tax_ids=[8, 8]),
                   line(tax_ids=[True]), line(name=None), line(extra='x')]
        missing = line()
        del missing['discount']
        for rows in ([row] for row in invalid + [missing]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                module.dispatch_document_digest(header(), rows)
        with self.assertRaises(ValueError):
            module.dispatch_document_digest(header(), [line(), line()])
        with self.assertRaises(ValueError):
            module.dispatch_document_digest(header(company_id=True), [])

    def test_no_rounding_and_no_revision_claim(self):
        original = module.dispatch_document_digest(header(), [line(price_unit='1.00001')])
        self.assertNotEqual(original, module.dispatch_document_digest(header(),
                            [line(price_unit='1.00002')]))
        self.assertEqual(original, module.dispatch_document_digest(header(),
                         [line(price_unit='1.000010')]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
