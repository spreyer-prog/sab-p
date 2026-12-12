"""Database/ACL regressions for the private dispatch candidate store.

No SMTP calls, no production data, no operational dispatch authorization.
"""
from psycopg2.errors import UniqueViolation

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import mute_logger

from ..models.sab_purchase_dispatch_binding import PurchaseDispatchBinding, candidate_values


class TestPurchaseDispatchBinding(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['sab.purchase.dispatch.binding'].sudo()
        cls.buyer = new_test_user(cls.env, login='dispatch_binding_buyer',
                                 groups='sab_project.group_sab_purchasing')
        cls.manager = new_test_user(cls.env, login='dispatch_binding_manager',
                                   groups='sab_project.group_sab_purchasing_manager')
        cls.director = new_test_user(cls.env, login='dispatch_binding_director',
                                    groups='sab_project.group_sab_management')
        cls.vendor = cls.env['res.partner'].create({'name': 'Versandaufnahme Testlieferant'})
        cls.order = cls.env['purchase.order'].create({'partner_id': cls.vendor.id})

    def _mail(self):
        return self.env['mail.mail'].sudo().create({
            'model': 'purchase.order', 'res_id': self.order.id,
            'subject': 'Versandaufnahme Test', 'body_html': '<p>Test</p>',
            'email_to': 'vendor@example.invalid', 'auto_delete': True,
        })

    def _values(self, mail):
        return dict(candidate_values(self.order.company_id.id, self.order.id,
                                     mail.id, mail.mail_message_id.id, self.buyer.id,
                                     'a' * 64, 'b' * 64, 'c' * 64),
                    captured_at=fields.Datetime.now())

    def _seed(self, values):
        # Test fixture only: bypass the public create guard exactly as the
        # private persistence method does. Not evidence of valid mail origin.
        return super(PurchaseDispatchBinding, self.store).create(values)

    def test_private_store_has_no_public_acl(self):
        record = self._seed(self._values(self._mail()))
        for user in (self.buyer, self.manager, self.director):
            with self.subTest(user=user.login):
                restricted = record.with_user(user)
                for operation in ('read', 'create', 'write', 'unlink'):
                    self.assertFalse(restricted.has_access(operation))
                with self.assertRaises(AccessError):
                    restricted.check_access('read')

    def test_public_mutation_denied_even_with_sudo_and_context(self):
        values = self._values(self._mail())
        record = self._seed(values)
        disguised = record.with_context(sab_dispatch_binding=True)
        with self.assertRaises(AccessError):
            disguised.create(values)
        with self.assertRaises(AccessError):
            disguised.write({'signal_digest': 'd' * 64})
        with self.assertRaises(AccessError):
            disguised.unlink()
        self.assertEqual(record.signal_digest, 'a' * 64)
        self.assertTrue(record.exists())

    def test_database_unique_mail_identity(self):
        values = self._values(self._mail())
        first = self._seed(values)
        self.store.flush_model()
        # The duplicate is deliberate. Keep its database assertion, but do not
        # classify this expected SQL error as a failed Odoo.sh build.
        with (
            self.assertRaises(UniqueViolation) as raised,
            self.env.cr.savepoint(),
            mute_logger('odoo.sql_db'),
        ):
            self._seed(dict(values, prepared_digest='d' * 64))
            self.store.flush_model()
        self.assertEqual(
            raised.exception.diag.constraint_name,
            'sab_purchase_dispatch_binding_unique_mail',
        )
        self.assertEqual(self.store.search([('mail_snapshot_id', '=', values['mail_snapshot_id'])]), first)
        self.assertEqual(first.prepared_digest, 'c' * 64)

    def test_snapshot_survives_native_mail_unlink(self):
        mail = self._mail()
        values = self._values(mail)
        record = self._seed(values)
        mail.unlink()
        self.assertFalse(mail.exists())
        self.assertTrue(record.exists())
        for field, value in values.items():
            self.assertEqual(record[field], value)
        self.assertEqual(self.order.state, 'draft')

    def test_standard_order_is_not_a_dispatch_candidate(self):
        mail = self._mail()
        store = self.env['sab.purchase.dispatch.binding'].sudo()
        with self.assertRaises(ValidationError):
            store._sab_record_prepared_candidate(mail, [], 'buyer@example.invalid')
        self.assertFalse(store.search([('mail_snapshot_id', '=', mail.id)]))
        self.assertEqual(self.order.state, 'draft')
