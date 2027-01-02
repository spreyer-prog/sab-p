import base64

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestSabPortalVisibility(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sab_project.group_sab_customer_release").write({
            "user_ids": [(4, cls.env.user.id)],
        })
        cls.partner_a = cls.env["res.partner"].create({"name": "Portal Kunde A"})
        cls.partner_b = cls.env["res.partner"].create({"name": "Portal Kunde B"})
        cls.project_a = cls.env["project.project"].create({"name": "Portal Projekt A", "partner_id": cls.partner_a.id})
        cls.project_b = cls.env["project.project"].create({"name": "Portal Projekt B", "partner_id": cls.partner_b.id})

    def _released_status(self, project):
        status = self.env["sab.customer.project.status"].create({"project_id": project.id})
        status.action_release()
        return status

    def _released_document(self, project):
        document = self.env["sab.project.document"].create({
            "name": "Kundenunterlage",
            "project_id": project.id,
            "document_type": "drawing",
            "file_name": "plan.pdf",
            "file_data": base64.b64encode(b"portal-test"),
        })
        document.action_release()
        document.action_release_to_customer()
        return document

    def _released_photo(self, project):
        order = self.env["sale.order"].create({"partner_id": project.partner_id.id, "sab_project_id": project.id})
        bom = self.env["sab.project.bom"].create({"name": f"STL {project.name}", "order_id": order.id, "project_id": project.id})
        bom.state = "released"
        production = self.env["sab.production.order"].create({"name": f"FA {project.name}", "bom_id": bom.id})
        step = production.step_ids.sorted("sequence")[:1]
        feedback = self.env["sab.employee.feedback"].create({
            "name": "Kundenfoto",
            "production_step_id": step.id,
            "feedback_type": "photo",
            "description": "Freigegebener Fertigungsstand",
            "photo_filename": "fertigung.jpg",
            "photo": base64.b64encode(b"fake-image"),
        })
        feedback.action_mark_processed()
        feedback.action_release_to_customer()
        return feedback

    def test_status_is_visible_only_to_same_customer(self):
        status_a = self._released_status(self.project_a)
        self.assertTrue(status_a.is_portal_visible_to(self.partner_a))
        self.assertFalse(status_a.is_portal_visible_to(self.partner_b))
        status_a.action_withdraw()
        self.assertFalse(status_a.is_portal_visible_to(self.partner_a))

    def test_document_is_visible_only_to_same_customer(self):
        document_a = self._released_document(self.project_a)
        self.assertTrue(document_a.is_portal_visible_to(self.partner_a))
        self.assertFalse(document_a.is_portal_visible_to(self.partner_b))
        document_a.action_withdraw_customer_release()
        self.assertFalse(document_a.is_portal_visible_to(self.partner_a))

    def test_photo_is_visible_only_to_same_customer(self):
        photo_a = self._released_photo(self.project_a)
        self.assertTrue(photo_a.is_portal_visible_to(self.partner_a))
        self.assertFalse(photo_a.is_portal_visible_to(self.partner_b))
        photo_a.action_withdraw_customer_release()
        self.assertFalse(photo_a.is_portal_visible_to(self.partner_a))

    def test_customer_content_changes_require_new_release(self):
        status = self._released_status(self.project_a)
        status.write({"note_customer": "Geänderter Kundenhinweis"})
        self.assertFalse(status.is_portal_visible_to(self.partner_a))
        status.action_release()
        with self.assertRaises(ValidationError):
            status.write({"note_customer": "Nicht geprüft", "released": True})
        document = self._released_document(self.project_a)
        document.write({"name": "Neue Kundenbezeichnung"})
        self.assertFalse(document.is_portal_visible_to(self.partner_a))
        document.action_release_to_customer()
        with self.assertRaises(ValidationError):
            document.write({"customer_note": "Nicht geprüft", "customer_visible": True})
        photo = self._released_photo(self.project_a)
        photo.write({"photo": base64.b64encode(b"new-image")})
        self.assertEqual(photo.state, "open")
        self.assertFalse(photo.customer_visible)
        with self.assertRaises(ValidationError):
            photo.action_release_to_customer()
        photo.action_mark_processed()
        photo.action_release_to_customer()
        self.assertTrue(photo.is_portal_visible_to(self.partner_a))

    def test_new_records_cannot_inherit_portal_release_defaults(self):
        status = self.env["sab.customer.project.status"].with_context(default_released=True).create({
            "project_id": self.project_b.id,
        })
        self.assertFalse(status.released)
        document = self.env["sab.project.document"].with_context(default_customer_visible=True).create({
            "name": "Neuer Plan", "project_id": self.project_b.id, "file_name": "plan.pdf",
            "file_data": base64.b64encode(b"plan"),
        })
        self.assertFalse(document.customer_visible)
        with self.assertRaises(ValidationError):
            self.env["sab.project.document"].create({
                "name": "Nicht freigegeben", "project_id": self.project_b.id,
                "file_name": "plan.pdf", "file_data": base64.b64encode(b"plan"),
                "customer_visible": True,
            })

    def test_commercial_customer_change_requires_new_release(self):
        company_a = self.env["res.partner"].create({"name": "Portal Firma A", "is_company": True})
        company_b = self.env["res.partner"].create({"name": "Portal Firma B", "is_company": True})
        contact = self.env["res.partner"].create({"name": "Portal Kontakt", "parent_id": company_a.id})
        self.project_a.partner_id = contact
        status = self._released_status(self.project_a)
        document = self._released_document(self.project_a)
        photo = self._released_photo(self.project_a)
        records = (status, document, photo)
        for record in records:
            self.assertEqual(record.portal_release_partner_id, company_a)
            self.assertTrue(record.portal_release_current)
            self.assertTrue(record.is_portal_visible_to(contact))
            self.assertFalse(record.is_portal_visible_to(company_b))
            with self.assertRaises(AccessError):
                record.write({"portal_release_partner_id": company_b.id})
        # The project's partner_id is unchanged; only the commercial parent changes.
        contact.parent_id = company_b
        self.env.flush_all()
        for record in records:
            self.assertFalse(record.is_portal_visible_to(company_a))
            self.assertFalse(record.is_portal_visible_to(company_b))
            self.assertFalse(record.portal_release_current)
        self.assertEqual(status.portal_status_review, "customer_changed")
        status.action_release()
        document.action_release_to_customer()
        photo.action_release_to_customer()
        self.assertEqual(status.portal_status_review, "matches")
        for record in records:
            self.assertEqual(record.portal_release_partner_id, company_b)
            self.assertTrue(record.portal_release_current)
            self.assertTrue(record.is_portal_visible_to(company_b))
            self.assertFalse(record.is_portal_visible_to(company_a))

    def test_customer_release_audit_is_server_owned(self):
        records = (
            (self._released_status(self.project_a), "released", "released_at", "released_by_id", "action_release", "action_withdraw"),
            (self._released_document(self.project_a), "customer_visible", "customer_released_at", "customer_released_by_id", "action_release_to_customer", "action_withdraw_customer_release"),
            (self._released_photo(self.project_a), "customer_visible", "customer_released_at", "customer_released_by_id", "action_release_to_customer", "action_withdraw_customer_release"),
        )
        for record, flag, date, user, release, withdraw in records:
            original = (record[date], record[user], record.portal_release_partner_id)
            self.assertTrue(original[0])
            self.assertEqual(original[1], self.env.user)
            self.assertTrue(record.is_portal_visible_to(self.partner_a))
            for vals in ({date: False}, {user: False}, {flag: False, date: False}):
                with self.assertRaises(AccessError):
                    record.write(vals)
                self.assertEqual((record[date], record[user], record.portal_release_partner_id), original)
                self.assertTrue(record.is_portal_visible_to(self.partner_a))
            getattr(record, withdraw)()
            self.assertFalse(record.is_portal_visible_to(self.partner_a))
            self.assertEqual((record[date], record[user], record.portal_release_partner_id), original)
            with self.assertRaises(AccessError):
                record.write({user: False})
            # Even supplied metadata on an authorized release is replaced by the server.
            record.write({flag: True, date: "2000-01-01 00:00:00", user: False})
            self.assertTrue(record.is_portal_visible_to(self.partner_a))
            self.assertNotEqual(str(record[date]), "2000-01-01 00:00:00")
            self.assertEqual(record[user], self.env.user)
            getattr(record, release)()
            self.assertEqual(record.portal_release_partner_id, self.partner_a)

    def test_customer_release_batch_preflight_preserves_all_records(self):
        status = self._released_status(self.project_a)
        status.action_withdraw()
        project_without_customer = self.env["project.project"].create({"name": "SYN ohne Kunde"})
        bad_status = self.env["sab.customer.project.status"].create({"project_id": project_without_customer.id})
        document = self._released_document(self.project_a)
        document.action_withdraw_customer_release()
        bad_document = self.env["sab.project.document"].create({
            "name": "SYN nicht freigegeben", "project_id": self.project_b.id,
            "file_name": "draft.pdf", "file_data": base64.b64encode(b"draft"),
        })
        photo = self._released_photo(self.project_a)
        photo.action_withdraw_customer_release()
        bad_photo = self._released_photo(self.project_b)
        bad_photo.write({"state": "open"})
        for valid, invalid, flag, action, date, user in (
            (status, bad_status, "released", "action_release", "released_at", "released_by_id"),
            (document, bad_document, "customer_visible", "action_release_to_customer", "customer_released_at", "customer_released_by_id"),
            (photo, bad_photo, "customer_visible", "action_release_to_customer", "customer_released_at", "customer_released_by_id"),
        ):
            audit = (valid[date], valid[user], valid.portal_release_partner_id)
            # Deliberately catch the business exception without an outer savepoint:
            # no earlier member may have been published by a partially executed action.
            with self.assertRaises(ValidationError):
                getattr(valid | invalid, action)()
            self.assertFalse(valid[flag])
            self.assertFalse(invalid[flag])
            self.assertEqual((valid[date], valid[user], valid.portal_release_partner_id), audit)
            self.assertFalse(valid.is_portal_visible_to(self.partner_a))
