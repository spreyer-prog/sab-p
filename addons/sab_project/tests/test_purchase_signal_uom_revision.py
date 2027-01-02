from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestPurchaseSignalUomRevision(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.Uom = cls.env['uom.uom']
        cls.pack = cls.Uom.create({'name': 'Ampel Revisionspackung',
                                   'relative_uom_id': cls.unit.id, 'relative_factor': 6})
        cls.case = cls.Uom.create({'name': 'Ampel Revisionskarton',
                                   'relative_uom_id': cls.pack.id, 'relative_factor': 4})

    def test_ancestor_change_and_restoration(self):
        original = self.case._sab_signal_revision_chain()
        self.assertEqual(original[:2], ((self.case.id, 1), (self.pack.id, 1)))
        self.pack.write({'relative_factor': 8})
        self.assertEqual(self.pack.sab_purchase_uom_revision, 2)
        self.assertNotEqual(original, self.case._sab_signal_revision_chain())
        self.pack.write({'relative_factor': 6})
        self.assertEqual(self.pack.sab_purchase_uom_revision, 3)
        self.assertEqual(self.case.sab_purchase_uom_revision, 1)
        self.assertNotEqual(original, self.case._sab_signal_revision_chain())

    def test_parent_change_and_no_op(self):
        original = self.case._sab_signal_revision_chain()
        self.case.write({'relative_uom_id': self.unit.id})
        self.assertEqual(self.case.sab_purchase_uom_revision, 2)
        self.case.write({'relative_uom_id': self.pack.id})
        self.assertEqual(self.case.sab_purchase_uom_revision, 3)
        self.case.write({'relative_uom_id': self.pack.id, 'name': 'Ampel Karton neu'})
        self.assertEqual(self.case.sab_purchase_uom_revision, 3)
        self.assertNotEqual(original, self.case._sab_signal_revision_chain())

    def test_revision_protected_and_copy(self):
        other = self.Uom.with_context(default_sab_purchase_uom_revision=99).create({
            'name': 'Ampel Testschutz', 'relative_uom_id': self.unit.id,
            'relative_factor': 5, 'sab_purchase_uom_revision': 99,
        })
        self.assertEqual(other.sab_purchase_uom_revision, 1)
        with self.assertRaises(AccessError):
            other.sudo().with_context(sab_purchase_signal_revision=True).write({
                'sab_purchase_uom_revision': 99,
            })
        other.write({'relative_factor': 7})
        self.assertEqual(other.copy().sab_purchase_uom_revision, 1)
