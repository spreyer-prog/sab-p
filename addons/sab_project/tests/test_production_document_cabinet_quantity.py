from odoo.fields import Command
from odoo.tests.common import TransactionCase

from odoo.addons.sab_project.models.sab_production_document import (
    PRODUCTION_DOCUMENT_TYPES,
)
from odoo.addons.sab_project.models.sab_production_document_printing import (
    EXTRA_PRODUCTION_DOCUMENT_TYPES,
)


ALL_PRODUCTION_DOCUMENT_TYPES = (
    PRODUCTION_DOCUMENT_TYPES + EXTRA_PRODUCTION_DOCUMENT_TYPES
)


class TestSabProductionDocumentCabinetQuantity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create(
            {"name": "Kunde Schrankdokumente"}
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "Projekt Schrankdokumente",
                "partner_id": cls.customer.id,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "sab_project_id": cls.project.id,
                "sab_calculation_source": "schematic",
            }
        )
        cls.material = cls.env["sab.product"].create(
            {
                "name": "Material für Schrankdokumente",
                "manufacturer_article_number": "DOC-MAT-001",
            }
        )
        cls.cabinet_template = cls.env["product.template"].create(
            {
                "name": "Schrankgehäuse 800 mm",
                "sale_ok": True,
                "purchase_ok": True,
                "sab_is_cabinet_product": True,
                "sab_cabinet_width_mm": 800.0,
                "sab_nameplate_type_designation": "SAB-P UV 800",
                "sab_nameplate_cabinet_type": "TG(G)",
                "sab_nameplate_standard_family": "61439",
                "sab_nameplate_standard_part": "3",
                "sab_nameplate_rated_voltage": 400.0,
                "sab_nameplate_rated_current": 250.0,
                "sab_nameplate_frequency": 50.0,
                "sab_nameplate_busbar_current": 400.0,
                "sab_nameplate_protection_class": "2",
                "sab_nameplate_ip_rating": "IP54",
                "sab_nameplate_notes": "Snapshot aus Schrankprodukt",
            }
        )
        cls.cabinet_product = cls.cabinet_template.product_variant_id
        cls.cabinet_heading = cls.env["sab.offer.calculation.line"].create(
            {
                "order_id": cls.order.id,
                "line_type": "cabinet",
                "description": "UV Hauptverteilung",
                "sequence": 10,
                "quantity": 3.0,
                "odoo_product_id": cls.cabinet_product.id,
            }
        )
        line_values = {
            "sequence": 10,
            "product_id": cls.material.id,
            "odoo_product_id": cls.material.odoo_product_id.id,
            "quantity": 1.0,
            "unit": "pcs",
        }
        cls.cabinet_bom = cls.env["sab.project.bom"].create(
            {
                "name": "STL Schrankdokumente / UV Hauptverteilung",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "cabinet",
                "cabinet_line_id": cls.cabinet_heading.id,
                "line_ids": [Command.create(line_values)],
            }
        )
        cls.total_bom = cls.env["sab.project.bom"].create(
            {
                "name": "STL Schrankdokumente / GESAMT",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "total",
                "line_ids": [Command.create(line_values)],
            }
        )
        cls.total_bom.action_release()
        cls.production = cls.env["sab.production.order"].create(
            {
                "name": "FA Schrankdokumente",
                "bom_id": cls.total_bom.id,
            }
        )

    def test_quantity_three_creates_three_complete_document_sets(self):
        self.production.action_prepare_production_documents()
        documents = self.production.document_ids
        per_cabinet_types = len(ALL_PRODUCTION_DOCUMENT_TYPES)

        self.assertEqual(len(documents), 3 * per_cabinet_types)
        self.assertEqual(set(documents.mapped("cabinet_instance_no")), {1, 2, 3})
        self.assertEqual(set(documents.mapped("cabinet_instance_count")), {3})

        for instance_no in (1, 2, 3):
            instance_docs = documents.filtered(
                lambda document: document.cabinet_instance_no == instance_no
            )
            self.assertEqual(len(instance_docs), per_cabinet_types)
            self.assertEqual(
                set(instance_docs.mapped("document_type")),
                set(dict(ALL_PRODUCTION_DOCUMENT_TYPES)),
            )
            self.assertIn(f"{instance_no}/3", instance_docs[0].cabinet_instance_label)

    def test_nameplate_values_are_snapshotted_from_cabinet_product(self):
        self.production.action_prepare_production_documents()
        nameplates = self.production.document_ids.filtered(
            lambda document: document.document_type == "nameplate"
        )
        self.assertEqual(len(nameplates), 3)
        for nameplate in nameplates:
            self.assertEqual(nameplate.cabinet_product_id, self.cabinet_product)
            self.assertEqual(nameplate.cabinet_width_mm, 800.0)
            self.assertEqual(nameplate.type_designation, "SAB-P UV 800")
            self.assertEqual(nameplate.cabinet_type, "TG(G)")
            self.assertEqual(nameplate.rated_voltage, 400.0)
            self.assertEqual(nameplate.rated_current, 250.0)
            self.assertEqual(nameplate.busbar_current, 400.0)
            self.assertEqual(nameplate.ip_rating, "IP54")

        self.cabinet_template.write(
            {
                "sab_nameplate_type_designation": "SPÄTER GEÄNDERT",
                "sab_nameplate_rated_current": 630.0,
            }
        )
        nameplates.invalidate_recordset()
        for nameplate in nameplates:
            self.assertEqual(nameplate.type_designation, "SAB-P UV 800")
            self.assertEqual(nameplate.rated_current, 250.0)

    def test_explicit_cabinet_serial_assignment(self):
        from odoo.exceptions import ValidationError
        self.production.action_prepare_production_documents()
        docs = self.production.document_ids
        plates = docs.filtered(lambda d: d.document_type == "nameplate")
        first = plates.filtered(lambda d: d.cabinet_instance_no == 1)
        second = plates.filtered(lambda d: d.cabinet_instance_no == 2)
        third = plates.filtered(lambda d: d.cabinet_instance_no == 3)
        first.action_assign_cabinet_serial()
        second.action_assign_cabinet_serial()
        self.assertTrue(first.sab_cabinet_serial)
        self.assertNotEqual(first.sab_cabinet_serial, second.sab_cabinet_serial)
        self.assertFalse(third.sab_cabinet_serial)
        for plate in (first, second):
            group = docs.filtered(lambda d: d.cabinet_instance_no == plate.cabinet_instance_no)
            evidence = group.filtered(lambda d: d.document_type != "commissioning")
            self.assertEqual(set(evidence.mapped("sab_cabinet_serial")), {plate.sab_cabinet_serial})
            commission = group.filtered(lambda d: d.document_type == "commissioning")
            self.assertFalse(commission.sab_cabinet_serial)
            self.assertEqual(commission._sab_original_serial(group), plate.sab_cabinet_serial)
            self.assertEqual(plate._sab_original_serial(group), plate.sab_cabinet_serial)
        original = first.sab_cabinet_serial
        first.action_assign_cabinet_serial()
        self.assertEqual(first.sab_cabinet_serial, original)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({"sab_cabinet_serial": "FORGED"})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.unlink()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({"cabinet_instance_no": 3})
        third_test = docs.filtered(lambda d: d.document_type == "production_test" and d.cabinet_instance_no == 3)
        third_test.action_mark_printed()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            third.action_assign_cabinet_serial()
        self.assertFalse(third.sab_cabinet_serial)
        for report_id in ("action_report_sab_nameplate_studio", "action_report_sab_production_documents"):
            report = self.env.ref("sab_project." + report_id)
            html = self.env["ir.actions.report"]._render_qweb_html(report.report_name, first.ids)[0]
            from lxml import html as lxml_html
            self.assertIn(original, lxml_html.fromstring(html).text_content())

    def test_completed_protocol_pdf_archive_is_single_and_protected(self):
        import base64
        import hashlib
        from unittest.mock import patch
        from odoo import fields
        from odoo.exceptions import ValidationError
        from odoo.addons.sab_project.models.sab_production_document import (
            PRODUCTION_TEST_CHECK_CODES, FINAL_INSPECTION_CHECK_CODES,
        )

        self.production.action_prepare_production_documents()
        docs = self.production.document_ids.filtered(lambda d: d.cabinet_instance_no == 1)
        docs.filtered(lambda d: d.document_type == "nameplate").action_assign_cabinet_serial()
        test = docs.filtered(lambda d: d.document_type == "production_test")
        final = docs.filtered(lambda d: d.document_type == "final_inspection")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            test.action_archive_protocol_pdf()
        test.write({
            "inspector_name": "SYN-322", "inspection_date": fields.Date.today(),
            "sab_test_measurement_status": "recorded", "sab_test_device_reference": "SYN-322",
            "test_voltage": 500.0, "insulation_resistance": 100.0,
            "protective_conductor_resistance": 0.1,
            **{"sab_test_%s_result" % code: "iO" for code in PRODUCTION_TEST_CHECK_CODES},
        })
        final.write({
            "inspector_name": "SYN-322", "inspection_date": fields.Date.today(),
            **{"sab_final_%s_result" % code: "iO" for code in FINAL_INSPECTION_CHECK_CODES},
            **{"sab_final_%s_initials" % code: "SY" for code in FINAL_INSPECTION_CHECK_CODES},
        })
        pdf = b"%PDF-1.4\n%%EOF\n"  # synthetic renderer response, not a PDF rendering test
        for record in (test, final):
            record.action_mark_completed()
            with patch.object(type(record), "_sab_render_protocol_archive_pdf", return_value=(b"<html/>", "html")):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    record.action_archive_protocol_pdf()
            self.assertFalse(record.sab_protocol_archived_at)
            with patch.object(type(record), "_sab_render_protocol_archive_pdf", return_value=(pdf, "pdf")) as renderer:
                record.action_archive_protocol_pdf()
                record.action_archive_protocol_pdf()
                self.assertEqual(renderer.call_count, 1)
            self.assertEqual(base64.b64decode(record.sab_protocol_archive_pdf), pdf)
            self.assertEqual(record.sab_protocol_archive_sha256, hashlib.sha256(pdf).hexdigest())
            self.assertEqual(record.sab_protocol_archived_by_id, self.env.user)
            self.assertIn(record.sab_cabinet_serial, record.sab_protocol_archive_filename)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                record.write({"sab_protocol_archive_pdf": False})
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                record.write({"sab_protocol_archive_sha256": "forged"})
            successor = self.env[record._name].browse(record.action_start_reinspection()["res_id"])
            self.assertFalse(successor.sab_protocol_archive_pdf)
            self.assertEqual(base64.b64decode(record.sab_protocol_archive_pdf), pdf)
        self.assertNotEqual(test.sab_protocol_archive_filename, final.sab_protocol_archive_filename)

    def test_internal_conformity_review_tracks_current_archived_proofs(self):
        from unittest.mock import patch
        from odoo import fields
        from odoo.exceptions import AccessError, ValidationError
        from odoo.tests.common import new_test_user
        from odoo.addons.sab_project.models.sab_production_document import (
            PRODUCTION_TEST_CHECK_CODES, FINAL_INSPECTION_CHECK_CODES,
        )

        self.production.action_prepare_production_documents()
        docs = self.production.document_ids.filtered(lambda d: d.cabinet_instance_no == 1)
        docs.filtered(lambda d: d.document_type == "nameplate").action_assign_cabinet_serial()
        conformity = docs.filtered(lambda d: d.document_type == "conformity")
        test = docs.filtered(lambda d: d.document_type == "production_test")
        final = docs.filtered(lambda d: d.document_type == "final_inspection")
        groups = "base.group_user,project.group_project_manager,sales_team.group_sale_manager"
        manager = new_test_user(self.env, login="syn323_manager", groups=groups)
        reviewer = new_test_user(self.env, login="syn323_reviewer",
                                 groups=groups + ",sab_project.group_sab_conformity_review")
        review = conformity.with_user(reviewer)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            conformity.with_user(manager).action_sab_review_conformity_evidence()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_review_conformity_evidence()
        test_values = {
            "inspector_name": "SYN-323", "inspection_date": fields.Date.today(),
            "sab_test_measurement_status": "recorded", "sab_test_device_reference": "SYN-323",
            "test_voltage": 500.0, "insulation_resistance": 100.0,
            "protective_conductor_resistance": 0.1,
            **{"sab_test_%s_result" % code: "iO" for code in PRODUCTION_TEST_CHECK_CODES},
        }
        test.write(dict(test_values, sab_test_1_0_result="niO", sab_test_1_0_note="synthetic defect"))
        final.write({
            "inspector_name": "SYN-323", "inspection_date": fields.Date.today(),
            **{"sab_final_%s_result" % code: "iO" for code in FINAL_INSPECTION_CHECK_CODES},
            **{"sab_final_%s_initials" % code: "SY" for code in FINAL_INSPECTION_CHECK_CODES},
        })
        pdf = b"%PDF-1.4\n%%EOF\n"  # synthetic renderer response, not real PDF rendering
        def complete_and_archive(record):
            record.action_mark_completed()
            with patch.object(type(record), "_sab_render_protocol_archive_pdf", return_value=(pdf, "pdf")):
                record.action_archive_protocol_pdf()
        complete_and_archive(test)
        complete_and_archive(final)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_review_conformity_evidence()
        successor = self.env[test._name].browse(test.action_start_reinspection()["res_id"])
        successor.write(test_values)
        successor.action_mark_completed()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_review_conformity_evidence()
        with patch.object(type(successor), "_sab_render_protocol_archive_pdf", return_value=(pdf, "pdf")):
            successor.action_archive_protocol_pdf()
        review.action_sab_review_conformity_evidence()
        review.action_sab_review_conformity_evidence()
        conformity.invalidate_recordset()
        first = conformity.sab_conformity_review_history
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["reviewed_by_id"], reviewer.id)
        self.assertEqual(first[0]["basis"]["proofs"]["production_test"]["id"], successor.id)
        self.assertEqual(first[0]["basis"]["proofs"]["final_inspection"]["id"], final.id)
        self.assertEqual(conformity.state, "draft")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            conformity.write({"sab_conformity_review_history": []})
        next_test = self.env[test._name].browse(successor.action_start_reinspection()["res_id"])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_review_conformity_evidence()
        conformity.invalidate_recordset()
        self.assertEqual(conformity.sab_conformity_review_history, first)
        self.assertNotEqual(conformity._sab_conformity_protocol_evidence()["production_test"]["checks"],
                            {code: {"result": "iO", "note": ""} for code in PRODUCTION_TEST_CHECK_CODES})
        next_test.write(test_values)
        complete_and_archive(next_test)
        review.action_sab_review_conformity_evidence()
        conformity.invalidate_recordset()
        self.assertEqual(len(conformity.sab_conformity_review_history), 2)
        self.assertEqual(conformity.sab_conformity_review_history[0], first[0])

    def test_zebra_labels_have_native_portrait_geometry(self):
        from lxml import html as lxml_html

        self.production.action_prepare_production_documents()
        Profile = self.env["sab.production.print.profile"]
        legacy = Profile.create({
            "user_id": self.env.user.id, "document_type": "info_sheet",
            "paper_kind": "custom", "orientation": "landscape",
            "width_mm": 265.0, "height_mm": 176.0,
            "printer_name": "SYN-Zebra-Arbeitsplatz", "copies": 2,
        })
        Profile._sab_apply_original_standard_profiles()
        self.assertEqual((legacy.orientation, legacy.width_mm, legacy.height_mm),
                         ("portrait", 108.0, 150.0))
        self.assertEqual(legacy.printer_name, "SYN-Zebra-Arbeitsplatz")
        self.assertEqual(legacy.copies, 2)
        for kind, marker in (("nameplate", "Bemessungs-"), ("info_sheet", "Überspannungsschutz")):
            document = self.production.document_ids.filtered(
                lambda d: d.document_type == kind and d.cabinet_instance_no == 1
            )
            self.assertEqual(len(document), 1)
            profile = Profile.search([("user_id", "=", False), ("document_type", "=", kind)], limit=1)
            self.assertEqual((profile.orientation, profile.width_mm, profile.height_mm),
                             ("portrait", 108.0, 150.0))
            self.assertEqual(profile.printer_name, "Zebra CX430T")
            report = self.env.ref("sab_project.action_report_sab_%s_studio" % kind)
            paper = report.paperformat_id
            self.assertEqual((paper.orientation, paper.page_width, paper.page_height),
                             ("Portrait", 108.0, 150.0))
            action = document.action_print_document()
            self.assertEqual(action["context"]["sab_print_width_mm"], 108.0)
            self.assertEqual(action["context"]["sab_print_height_mm"], 150.0)
            self.assertEqual(action["context"]["sab_printer_name"],
                             "Zebra CX430T" if kind == "nameplate" else "SYN-Zebra-Arbeitsplatz")
            runtime = self.env["ir.actions.report"].browse(action["id"])
            self.assertEqual(runtime.paperformat_id.orientation, "Portrait")
            for target in (runtime, self.env.ref("sab_project.action_report_sab_production_documents")):
                html = target.with_context(lang="en_US")._render_qweb_html(target.report_name, document.ids)[0]
                root = lxml_html.fromstring(html)
                self.assertTrue(root.xpath("//*[contains(@style, 'width:108mm')]"))
                self.assertIn(marker, root.text_content())
                if kind == "nameplate":
                    self.assertIn("SAB-P UV 800", root.text_content())
                else:
                    self.assertIn("during insulation tests.", root.text_content())

    def test_commissioning_original_sheet_and_legacy_serial(self):
        from lxml import html as lxml_html

        self.production.action_prepare_production_documents()
        first = self.production.document_ids.filtered(lambda d: d.cabinet_instance_no == 1)
        plate = first.filtered(lambda d: d.document_type == "nameplate")
        first.filtered(lambda d: d.document_type == "commissioning").unlink()
        plate.action_assign_cabinet_serial()
        serial = plate.sab_cabinet_serial
        self.production.action_prepare_production_documents()
        document = self.production.document_ids.filtered(
            lambda d: d.document_type == "commissioning" and d.cabinet_instance_no == 1)
        self.assertEqual(len(document), 1)
        self.assertFalse(document.sab_cabinet_serial)
        plate.action_assign_cabinet_serial()
        self.assertEqual(plate.sab_cabinet_serial, serial)
        self.assertEqual(document._sab_pdf_filename(), "Kommissionierung")

        Profile = self.env["sab.production.print.profile"]
        profile = Profile.create({"user_id": self.env.user.id, "document_type": "commissioning",
                                  "printer_name": "SYN Drucker Kommissionierung",
                                  "width_mm": 210, "height_mm": 297, "copies": 2})
        Wizard = self.env["sab.production.print.wizard"].with_context(
            default_production_order_id=self.production.id)
        wizard = Wizard.create(Wizard.default_get(["production_order_id", "line_ids"]))
        wizard.action_clear_all()
        wizard.line_ids.filtered(lambda line: line.cabinet_instance_no == 1).print_commissioning = True
        self.assertEqual(wizard._selected_documents(), document)
        jobs = wizard.action_print_selected()["params"]["jobs"]
        self.assertEqual(len(jobs), 2)
        for job in jobs:
            self.assertEqual(job["printer_name"], "SYN Drucker Kommissionierung")
            self.assertEqual(job["action"]["report_name"],
                             "sab_project.report_sab_commissioning_studio__profile_%s" % profile.id)
            self.assertEqual(job["action"]["context"]["active_ids"], document.ids)
        paper = self.env["ir.actions.report"].browse(jobs[0]["action"]["id"]).paperformat_id
        self.assertEqual((paper.page_width, paper.page_height, paper.orientation), (210, 297, "Portrait"))
        for xmlid in ("action_report_sab_commissioning_studio", "action_report_sab_production_documents"):
            report = self.env.ref("sab_project." + xmlid)
            rendered = report._render_qweb_html(report.report_name, document.ids)[0]
            labels = lxml_html.fromstring(rendered).xpath("//*[@name='sab_commissioning_labels']")
            self.assertEqual(len(labels), 1)
            self.assertEqual(len(labels[0].xpath("./table")), 7)
            content = labels[0].text_content()
            self.assertEqual(content.count(document.cabinet_instance_label), 8)
            self.assertIn(document.project_name, content)
        # Missing profile must use the dedicated portrait report, not a generic mixed preview.
        profile.active = False
        Profile.search([("document_type", "=", "commissioning"), ("user_id", "=", False)]).write({"active": False})
        fallback = document._sab_production_report_action()
        self.assertEqual(fallback["report_name"], "sab_project.report_sab_commissioning_studio")
