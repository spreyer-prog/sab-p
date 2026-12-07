from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestPurchaseSignalRevision(TransactionCase):
    def _template(self, **vals):
        return self.env['product.template'].create({'name': 'Ampelrevision Test', **vals})

    def test_revision_increments_even_when_old_rule_is_restored(self):
        product = self._template()
        self.assertEqual(product.sab_purchase_rule_revision, 1)
        product.write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 10})
        self.assertEqual(product.sab_purchase_rule_revision, 2)
        product.write({'sab_purchase_max_quantity': 12})
        self.assertEqual(product.sab_purchase_rule_revision, 3)
        product.write({'sab_purchase_max_quantity': 10})
        self.assertEqual(product.sab_purchase_rule_revision, 4)
        product.write({'sab_purchase_signal': 'green'})
        self.assertEqual(product.sab_purchase_rule_revision, 5)

    def test_unrelated_or_identical_update_does_not_change_revision(self):
        product = self._template(sab_purchase_signal='yellow', sab_purchase_max_quantity=10)
        product.write({'name': 'Aktualisierter Artikel', 'sab_purchase_max_quantity': 10})
        self.assertEqual(product.sab_purchase_rule_revision, 1)
        product.write({'uom_id': product.uom_id.id})
        self.assertEqual(product.sab_purchase_rule_revision, 1)

    def test_revision_cannot_be_forged_and_copy_starts_new_scope(self):
        product = self._template(sab_purchase_rule_revision=999)
        self.assertEqual(product.sab_purchase_rule_revision, 1)
        injected = self.env['product.template'].with_context(
            default_sab_purchase_rule_revision=999).create({'name': 'Manipulierter Default'})
        self.assertEqual(injected.sab_purchase_rule_revision, 1)
        with self.assertRaises(AccessError):
            product.sudo().write({'sab_purchase_rule_revision': 999})
        product.write({'sab_purchase_signal': 'red'})
        self.assertEqual(product.sab_purchase_rule_revision, 2)
        self.assertEqual(product.copy().sab_purchase_rule_revision, 1)

    def test_variant_and_multi_template_updates_keep_separate_revisions(self):
        first = self._template()
        second = self._template()
        first.product_variant_id.write({'sab_purchase_signal': 'red'})
        self.assertEqual(first.sab_purchase_rule_revision, 2)
        (first | second).write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 5})
        self.assertEqual(first.sab_purchase_rule_revision, 3)
        self.assertEqual(second.sab_purchase_rule_revision, 2)
