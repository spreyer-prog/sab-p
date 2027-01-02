import base64
import logging
from io import BytesIO

from odoo.fields import Command
from odoo.tests.common import TransactionCase
from odoo.tools.pdf import PdfReader

_logger = logging.getLogger(__name__)


PRINT_FIELDS = (
    "print_production_test",
    "print_final_inspection",
    "print_run_card",
    "print_missing_parts",
    "print_shipping_sheet",
    "print_add_pack",
    "print_nameplate",
    "print_info_sheet",
    "print_folder_label",
    "print_commissioning",
)


class TestSabProductionPrintSelection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Kunde Fertigungsdruck"})
        cls.project = cls.env["project.project"].create(
            {"name": "Projekt Fertigungsdruck", "partner_id": cls.customer.id}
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
                "name": "Material Fertigungsdruck",
                "manufacturer_article_number": "PRINT-001",
            }
        )
        cls.cabinet = cls.env["sab.offer.calculation.line"].create(
            {
                "order_id": cls.order.id,
                "line_type": "cabinet",
                "description": "UV PRINT",
                "quantity": 2.0,
                "sequence": 10,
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
                "name": "STL PRINT / UV PRINT",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "cabinet",
                "cabinet_line_id": cls.cabinet.id,
                "line_ids": [Command.create(line_values)],
            }
        )
        cls.total_bom = cls.env["sab.project.bom"].create(
            {
                "name": "STL PRINT / GESAMT",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "total",
                "line_ids": [Command.create(line_values)],
            }
        )
        cls.total_bom.action_release()
        cls.production = cls.env["sab.production.order"].create(
            {"name": "FA PRINT", "bom_id": cls.total_bom.id}
        )

    def _wizard(self):
        self.production.action_prepare_production_documents()
        Wizard = self.env["sab.production.print.wizard"].with_context(
            default_production_order_id=self.production.id,
            active_id=self.production.id,
        )
        values = Wizard.default_get(["production_order_id", "line_ids"])
        return Wizard.create(values)

    def test_print_wizard_has_one_row_per_physical_cabinet_and_selected_only(self):
        wizard = self._wizard()

        self.assertEqual(len(wizard.line_ids), 2)
        self.assertEqual(
            set(wizard.line_ids.mapped("cabinet_instance_no")),
            {1, 2},
        )

        first = wizard.line_ids.sorted("cabinet_instance_no")[0]
        first.write({"print_run_card": True, "print_nameplate": True})
        action = wizard.action_print_selected()

        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "sab_production_multi_print")
        self.assertEqual(len(action["params"]["jobs"]), 2)
        self.assertEqual(
            {job["action"]["context"]["active_id"] for job in action["params"]["jobs"]},
            set(wizard._selected_documents().ids),
        )
        self.assertFalse(wizard.line_ids.sorted("cabinet_instance_no")[1].print_run_card)

    def test_list_print_keeps_every_document_in_its_own_report_action(self):
        self.production.action_prepare_production_documents()
        documents = self.production.document_ids.filtered(
            lambda document: document.document_type in ("run_card", "nameplate")
            and document.cabinet_instance_no == 1
        )

        action = documents.action_print_documents_separately()

        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "sab_production_multi_print")
        self.assertEqual(
            action["params"]["menu_id"],
            self.env.ref("sab_project.sab_production_document_menu").id,
        )
        jobs = action["params"]["jobs"]
        self.assertEqual(len(jobs), 2)
        self.assertTrue(
            all(len(job["action"]["context"]["active_ids"]) == 1 for job in jobs)
        )
        self.assertEqual(
            {job["action"]["context"]["active_id"] for job in jobs},
            set(documents.ids),
        )
        self.assertEqual(
            {job["action"]["report_name"].split("__profile_")[0] for job in jobs},
            {
                "sab_project.report_sab_run_card_studio",
                "sab_project.report_sab_nameplate_studio",
            },
        )

    def test_generic_combined_report_is_not_bound_to_the_print_menu(self):
        report = self.env.ref("sab_project.action_report_sab_production_documents")
        self.assertFalse(report.binding_model_id)

    def test_document_list_exposes_only_the_separate_print_button(self):
        source = self.env.ref(
            "sab_project.view_sab_production_document_list"
        ).arch_db
        self.assertIn("action_print_documents_separately", source)
        self.assertIn("Ausgewählte Blätter einzeln drucken / speichern", source)

    def test_compact_protocol_groups_keep_distinct_cabinets_and_selected_sheets(self):
        from ast import literal_eval
        from lxml import etree

        action = self.env.ref("sab_project.action_sab_production_documents")
        self.assertEqual(literal_eval(action.context)["search_default_group_cabinet"], 1)
        search = etree.fromstring(action.search_view_id.arch_db.encode())
        grouping = search.xpath("//filter[@name='group_cabinet']/@context")[0]
        self.assertEqual(literal_eval(grouping)["group_by"], "cabinet_bom_id")
        self.assertEqual(etree.fromstring(action.view_id.arch_db.encode()).get("expand"), "0")
        # Two different physical BOMs with matching visible names must never
        # share a print selection just because the cabinet labels are equal.
        other = self.env["sab.offer.calculation.line"].create({
            "order_id": self.order.id, "line_type": "cabinet",
            "description": self.cabinet.description, "quantity": 1, "sequence": 100})
        second = self.cabinet_bom.copy({"cabinet_line_id": other.id, "name": self.cabinet_bom.name})
        result = self.production.action_prepare_production_documents()["params"]["action"]
        self.assertEqual(result["context"]["search_default_group_cabinet"], 1)
        Document = self.env["sab.production.document"]
        counts = Document._read_group(result["domain"], ["cabinet_bom_id"], ["__count"])
        self.assertEqual({row.id: size for row, size in counts}, {self.cabinet_bom.id: 22, second.id: 11})
        selected = self.production.document_ids.filtered(
            lambda doc: doc.cabinet_bom_id == second and doc.document_type in ("production_test", "final_inspection"))
        self.assertEqual(len(selected), 2)
        jobs = selected.action_print_documents_separately()["params"]["jobs"]
        self.assertEqual({job["action"]["context"]["active_id"] for job in jobs}, set(selected.ids))
        self.assertTrue(all(doc.state == "draft" for doc in self.production.document_ids))

    def test_document_navigation_returns_to_the_sab_p_suite(self):
        action = self.production.action_view_production_documents()

        self.assertEqual(action["type"], "ir.actions.client")
        self.assertEqual(action["tag"], "sab_open_suite_action")
        self.assertEqual(action["target"], "main")
        self.assertEqual(
            action["params"]["menu_id"],
            self.env.ref("sab_project.sab_production_document_menu").id,
        )
        document_action = action["params"]["action"]
        self.assertEqual(document_action["res_model"], "sab.production.document")
        self.assertEqual(document_action["target"], "main")
        self.assertEqual(
            document_action["domain"],
            [("production_order_id", "=", self.production.id)],
        )

    def test_select_all_marks_every_sheet_and_renders_complete_folder(self):
        wizard = self._wizard()

        reopen = wizard.action_select_all()
        self.assertEqual(reopen["res_id"], wizard.id)
        for line in wizard.line_ids:
            for field_name in PRINT_FIELDS:
                self.assertTrue(
                    line[field_name],
                    "%s wurde durch 'Alle Blätter markieren' nicht gesetzt" % field_name,
                )
            self.assertFalse(
                line.print_conformity,
                "Die Konformitätserklärung darf nicht zum Fertigungsdruck gehören",
            )

        selected = wizard._selected_documents()
        expected_count = len(wizard.line_ids) * len(PRINT_FIELDS)
        self.assertEqual(len(selected), expected_count)

        action = wizard.action_print_selected()
        self.assertEqual(action["type"], "ir.actions.client")
        jobs = action["params"]["jobs"]
        self.assertEqual(len(jobs), expected_count)
        self.assertEqual(
            {job["action"]["context"]["active_id"] for job in jobs},
            set(selected.ids),
        )
        self.assertTrue(
            all(len(job["action"]["context"]["active_ids"]) == 1 for job in jobs)
        )

        first_job = jobs[0]["action"]
        runtime_report = self.env["ir.actions.report"].browse(first_job["id"])
        html, _report_type = runtime_report.with_context(
            first_job["context"]
        )._render_qweb_html(runtime_report.report_name, first_job["context"]["active_ids"])
        self.assertTrue(html)

    def test_approved_original_formats_are_the_company_defaults(self):
        profiles = self.env["sab.production.print.profile"]
        profiles._sab_apply_original_standard_profiles()
        expected = {
            "conformity": ("portrait", 210.0, 297.0),
            "run_card": ("portrait", 210.0, 297.0),
            "production_test": ("portrait", 210.0, 297.0),
            "final_inspection": ("portrait", 210.0, 297.0),
            "missing_parts": ("landscape", 297.0, 210.0),
            "shipping_sheet": ("landscape", 297.0, 210.0),
            "add_pack": ("landscape", 297.0, 210.0),
            "nameplate": ("portrait", 108.0, 150.0),
            "info_sheet": ("portrait", 108.0, 150.0),
            "folder_label": ("portrait", 38.0, 190.0),
            "commissioning": ("portrait", 210.0, 297.0),
        }
        for document_type, geometry in expected.items():
            profile = profiles.search(
                [("user_id", "=", False), ("document_type", "=", document_type)],
                limit=1,
            )
            self.assertEqual(
                (profile.orientation, profile.width_mm, profile.height_mm),
                geometry,
            )

    def test_single_document_has_direct_print_action_and_specific_filename(self):
        self.production.action_prepare_production_documents()
        document = self.production.document_ids.filtered(
            lambda item: item.document_type == "run_card"
        )[0]
        action = document.action_print_document()
        self.assertEqual(action["type"], "ir.actions.report")
        self.assertEqual(
            action["report_name"],
            "sab_project.report_sab_run_card_studio__profile_%s" % action["context"]["sab_print_profile_id"],
        )
        self.assertEqual(action["name"], "Laufkarte")
        self.assertNotIn("Fertigungsblätter", action["name"])
        self.assertNotIn("/", action["name"])
        self.assertEqual(action["context"]["lang"], "en_US")

        report = self.env.ref("sab_project.action_report_sab_production_documents")
        self.assertEqual(report.print_report_name, "object._sab_pdf_filename()")

    def test_each_single_pdf_filename_is_exactly_its_document_type(self):
        self.production.action_prepare_production_documents()
        expected = {
            "conformity": "Konformitätserklärung",
            "production_test": "Prüfprotokoll Fertigung",
            "final_inspection": "Prüfprotokoll Endkontrolle",
            "run_card": "Laufkarte",
            "missing_parts": "Bestellung Fehlteile",
            "shipping_sheet": "Versandblatt",
            "add_pack": "Beipackzettel",
            "nameplate": "Typenschild",
            "info_sheet": "Infoschild",
            "folder_label": "Ordneretikett",
            "commissioning": "Kommissionierung",
        }
        for document_type, filename in expected.items():
            document = self.production.document_ids.filtered(
                lambda item: item.document_type == document_type
            )[0]
            self.assertEqual(document._sab_pdf_filename(), filename)

    def test_print_action_bypasses_corrupted_legacy_qweb_translations(self):
        self.production.action_prepare_production_documents()
        document = self.production.document_ids.filtered(
            lambda item: item.document_type == "production_test"
        )[0]

        action = document.with_context(lang="de_DE").action_print_document()

        self.assertEqual(action["context"]["lang"], "en_US")
        source = self.env.ref(
            "sab_project.report_sab_production_test_studio_page"
        ).with_context(lang=None).arch_db
        self.assertIn("Prüfprotokoll", source)
        self.assertNotIn("PrÃ¼fprotokoll", source)

    def test_personal_print_profile_controls_paperformat_and_printer_context(self):
        self.production.action_prepare_production_documents()
        document = self.production.document_ids.filtered(
            lambda item: item.document_type == "run_card"
        )[0]
        profile = self.env["sab.production.print.profile"].create(
            {
                "user_id": self.env.user.id,
                "document_type": "run_card",
                "paper_kind": "custom",
                "orientation": "landscape",
                "width_mm": 281.0,
                "height_mm": 205.0,
                "margin_top_mm": 3.0,
                "margin_bottom_mm": 4.0,
                "margin_left_mm": 5.0,
                "margin_right_mm": 6.0,
                "printer_name": "TEST-QUERDRUCKER",
                "scale_percent": 97.0,
            }
        )

        action = document.action_print_document()
        self.assertEqual(action["context"]["sab_print_profile_id"], profile.id)
        self.assertEqual(action["context"]["sab_printer_name"], "TEST-QUERDRUCKER")
        self.assertEqual(action["context"]["sab_print_scale_percent"], 97.0)
        self.assertEqual(action["context"]["sab_print_width_mm"], 281.0)
        self.assertEqual(action["context"]["sab_print_height_mm"], 205.0)

        runtime_report = self.env["ir.actions.report"].browse(action["id"])
        self.assertEqual(
            runtime_report.report_name,
            "sab_project.report_sab_run_card_studio__profile_%s" % profile.id,
        )
        self.assertEqual(
            runtime_report.print_report_name,
            "object._sab_pdf_filename()",
        )
        paper = runtime_report.paperformat_id
        self.assertTrue(paper)
        self.assertEqual(paper.format, "custom")
        self.assertEqual(paper.orientation, "Landscape")
        self.assertEqual(paper.page_width, 205.0)
        self.assertEqual(paper.page_height, 281.0)
        self.assertEqual(paper.margin_top, 3.0)
        self.assertEqual(paper.margin_bottom, 4.0)
        self.assertEqual(paper.margin_left, 5.0)
        self.assertEqual(paper.margin_right, 6.0)

    def test_each_document_type_routes_to_its_studio_report(self):
        self.production.action_prepare_production_documents()
        expected = {
            "conformity": "sab_project.report_sab_conformity_studio",
            "run_card": "sab_project.report_sab_run_card_studio",
            "production_test": "sab_project.report_sab_production_test_studio",
            "final_inspection": "sab_project.report_sab_final_inspection_studio",
            "missing_parts": "sab_project.report_sab_missing_parts_studio",
            "shipping_sheet": "sab_project.report_sab_shipping_sheet_studio",
            "add_pack": "sab_project.report_sab_add_pack_studio",
            "nameplate": "sab_project.report_sab_nameplate_studio",
            "info_sheet": "sab_project.report_sab_info_sheet_studio",
            "folder_label": "sab_project.report_sab_folder_label_studio",
            "commissioning": "sab_project.report_sab_commissioning_studio",
        }
        documents = self.production.document_ids
        self.assertTrue(set(expected).issubset(set(documents.mapped("document_type"))))
        for document_type, report_name in expected.items():
            document = documents.filtered(
                lambda item, kind=document_type: item.document_type == kind
            )[:1]
            action = document.action_print_document()
            self.assertEqual(action["report_name"],
                             "%s__profile_%s" % (report_name, action["context"]["sab_print_profile_id"]))

    def test_pdf_logo_is_embedded_and_does_not_require_an_http_request(self):
        self.production.action_prepare_production_documents()
        document = self.production.document_ids[:1]
        source = document._sab_report_logo_src()
        self.assertTrue(source.startswith("data:image/jpeg;base64,"))
        image_data = base64.b64decode(source.split(",", 1)[1])
        self.assertTrue(image_data.startswith(b"\xff\xd8"))
        self.assertTrue(image_data.endswith(b"\xff\xd9"))

    def test_studio_templates_keep_german_source_text_untranslated(self):
        page_views = (
            "sab_project.report_sab_conformity_studio_page",
            "sab_project.report_sab_run_card_studio_page",
            "sab_project.report_sab_production_test_studio_page",
            "sab_project.report_sab_final_inspection_studio_page",
            "sab_project.report_sab_missing_parts_studio_page",
            "sab_project.report_sab_shipping_sheet_studio_page",
            "sab_project.report_sab_add_pack_studio_page",
            "sab_project.report_sab_nameplate_studio_page",
            "sab_project.report_sab_info_sheet_studio_page",
            "sab_project.report_sab_folder_label_studio_page",
        )
        for xmlid in page_views:
            source = self.env.ref(xmlid).with_context(lang=None).arch_db
            self.assertIn(
                't-translation="off"',
                source,
                "%s lässt feste deutsche Texte erneut übersetzen" % xmlid,
            )

        reset = self.env.ref("sab_project.report_sab_studio_pdf_reset").arch_db
        self.assertIn("main.container", reset)
        self.assertIn("max-width: none", reset)
        self.assertIn("print-color-adjust: exact", reset)

        utf8_head = self.env.ref("sab_project.report_sab_utf8_head").arch_db
        self.assertIn("Content-Type", utf8_head)
        self.assertIn("charset=utf-8", utf8_head)

        report_views = (
            "sab_project.report_sab_conformity_studio",
            "sab_project.report_sab_run_card_studio",
            "sab_project.report_sab_production_test_studio",
            "sab_project.report_sab_final_inspection_studio",
            "sab_project.report_sab_missing_parts_studio",
            "sab_project.report_sab_shipping_sheet_studio",
            "sab_project.report_sab_add_pack_studio",
            "sab_project.report_sab_nameplate_studio",
            "sab_project.report_sab_info_sheet_studio",
            "sab_project.report_sab_folder_label_studio",
        )
        for xmlid in report_views:
            source = self.env.ref(xmlid).with_context(lang=None).arch_db
            self.assertIn("report_sab_studio_pdf_reset", source)

    def test_exact_layout_reports_use_calibrated_render_dpi(self):
        corrected = (
            "paperformat_sab_run_card_studio",
            "paperformat_sab_production_test_studio",
            "paperformat_sab_final_inspection_studio",
            "paperformat_sab_missing_parts_studio",
            "paperformat_sab_shipping_sheet_studio",
            "paperformat_sab_add_pack_studio",
            "paperformat_sab_nameplate_studio",
            "paperformat_sab_info_sheet_studio",
        )
        for xmlid in corrected:
            self.assertEqual(self.env.ref("sab_project.%s" % xmlid).dpi, 77)
        for xmlid in (
            "paperformat_sab_conformity_studio",
            "paperformat_sab_folder_label_studio",
        ):
            self.assertEqual(self.env.ref("sab_project.%s" % xmlid).dpi, 90)

    def test_inspection_and_missing_parts_grids_have_stable_css_hooks(self):
        expectations = {
            "sab_project.report_sab_production_test_studio_page": "sab-production-test-grid",
            "sab_project.report_sab_final_inspection_studio_page": "sab-final-inspection-grid",
            "sab_project.report_sab_missing_parts_studio_page": "sab-missing-parts-grid",
        }
        for xmlid, css_class in expectations.items():
            source = self.env.ref(xmlid).with_context(lang=None).arch_db
            self.assertIn(css_class, source)


    def test_selected_profile_resolves_exact_web_report_and_preview(self):
        self.production.action_prepare_production_documents()
        document = self.production.document_ids.filtered(
            lambda item: item.document_type == "run_card"
        )[0]
        Profile = self.env["sab.production.print.profile"]
        standard = Profile.search([("user_id", "=", False),
                                   ("document_type", "=", "run_card")], limit=1)
        standard.copies = 3
        personal = Profile.create({
            "user_id": self.env.user.id, "document_type": "run_card",
            "paper_kind": "custom", "orientation": "landscape",
            "width_mm": 280, "height_mm": 200, "copies": 2,
        })
        action = document.action_print_document()
        preview = standard.action_test_preview()
        self.assertNotEqual(action["report_name"], preview["report_name"])
        self.assertEqual(preview["context"]["sab_print_profile_id"], standard.id)
        Report = self.env["ir.actions.report"]
        for selected, profile in ((action, personal), (preview, standard)):
            resolved = Report._get_report(selected["report_name"])
            self.assertEqual(resolved.id, selected["id"])
            self.assertEqual(Report._get_report_from_name(selected["report_name"]).id, selected["id"])
            self.assertEqual(resolved.paperformat_id.page_width, min(profile.width_mm, profile.height_mm))
            self.assertEqual(resolved.paperformat_id.page_height, max(profile.width_mm, profile.height_mm))
            html, _kind = Report.with_context(selected["context"])._render_qweb_html(
                selected["report_name"], selected["context"]["active_ids"])
            self.assertTrue(html)
        self.assertEqual(document.action_print_document()["id"], action["id"])
        # Upgrade must migrate legacy names without losing configured copies.
        legacy = Report.browse(action["id"])
        legacy.write({"report_name": "sab_project.report_sab_run_card_studio",
                      "report_file": "sab_project.report_sab_run_card_studio"})
        Profile._sab_apply_original_standard_profiles()
        self.assertEqual(standard.copies, 3)
        self.assertEqual(personal.copies, 2)
        self.assertEqual(legacy.report_name, action["report_name"])


    def test_standard_print_profile_settings_survive_module_sync(self):
        Profile = self.env["sab.production.print.profile"].with_context(active_test=False)
        active = Profile.search([("user_id", "=", False), ("document_type", "=", "run_card")], limit=1)
        inactive = Profile.search([("user_id", "=", False), ("document_type", "=", "folder_label")], limit=1)
        active.write({"width_mm": 205, "height_mm": 290, "paper_kind": "custom",
                      "margin_top_mm": 4, "scale_percent": 92, "copies": 3,
                      "sequence": 77, "printer_name": "SYNTH-DRUCKER"})
        inactive.write({"active": False, "copies": 2})
        watched = ["width_mm", "height_mm", "paper_kind", "orientation", "margin_top_mm",
                   "margin_bottom_mm", "margin_left_mm", "margin_right_mm", "scale_percent",
                   "copies", "sequence", "printer_name", "active"]
        before = (active.read(watched), inactive.read(watched))
        domain = [("user_id", "=", False), ("document_type", "=", "folder_label")]
        count = Profile.search_count(domain)
        legacy = Profile.create({"document_type": "nameplate", "user_id": self.env.user.id,
                                 "paper_kind": "custom", "width_mm": 265, "height_mm": 176,
                                 "orientation": "landscape", "printer_name": "SYNTH-ZEBRA",
                                 "copies": 3, "active": False})
        Profile._sab_apply_original_standard_profiles()
        self.assertEqual((active.read(watched), inactive.read(watched)), before)
        self.assertEqual(Profile.search_count(domain), count)
        self.assertEqual((legacy.width_mm, legacy.height_mm, legacy.orientation), (108, 150, "portrait"))
        self.assertEqual((legacy.printer_name, legacy.copies, legacy.active), ("SYNTH-ZEBRA", 3, False))

    def test_original_single_sheet_pdf_geometry(self):
        """Use actual wkhtmltopdf bytes, not the normal test-mode HTML shortcut."""
        self.production.action_prepare_production_documents()
        Report = self.env["ir.actions.report"]
        self.assertNotIn(Report.get_wkhtmltopdf_state(), ("install", "broken"),
                         "Native PDF evidence requires a working wkhtmltopdf binary")
        expected = {
            "production_test": (210, 297), "final_inspection": (210, 297),
            "shipping_sheet": (297, 210), "add_pack": (297, 210),
            "folder_label": (38, 190), "nameplate": (108, 150),
            "info_sheet": (108, 150), "commissioning": (210, 297),
        }
        for kind, (width, height) in expected.items():
            with self.subTest(document_type=kind):
                document = self.production.document_ids.filtered(
                    lambda item: item.document_type == kind and item.cabinet_instance_no == 1)
                self.assertEqual(len(document), 1)
                action = document.action_print_document()
                pdf, result_type = Report.with_context(action["context"], force_report_rendering=True)._render_qweb_pdf(
                    action["report_name"], res_ids=document.ids)
                self.assertEqual(result_type, "pdf")
                self.assertTrue(pdf.startswith(b"%PDF-"))
                reader = PdfReader(BytesIO(pdf), strict=False)
                self.assertEqual(len(reader.pages), 1, "%s contains extra or missing pages" % kind)
                page = reader.pages[0]
                box = page["/MediaBox"]
                w, h = ((float(box[2]) - float(box[0])) * 25.4 / 72,
                        (float(box[3]) - float(box[1])) * 25.4 / 72)
                if int(page.get("/Rotate", 0)) % 180:
                    w, h = h, w
                self.assertAlmostEqual(w, width, delta=1.5)
                self.assertAlmostEqual(h, height, delta=1.5)
                _logger.info("SAB_NATIVE_PDF_PASS: %s 1 page %.2f x %.2f mm (%s bytes)", kind, w, h, len(pdf))


    def test_original_excel_uses_current_user_print_profiles(self):
        from ..models.sab_original_excel import original_print_profile, original_print_instructions
        self.production.action_prepare_production_documents()
        document = self.production.document_ids[:1]
        Profile = self.env['sab.production.print.profile']

        def personal(kind, values):
            profile = Profile.with_context(active_test=False).search([
                ('user_id', '=', self.env.user.id), ('document_type', '=', kind)], limit=1)
            if profile:
                profile.write(dict(values, active=True))
            else:
                profile = Profile.create(dict(values, active=True, user_id=self.env.user.id,
                                              document_type=kind))
            return profile

        personal('folder_label', dict(paper_kind='custom', orientation='portrait',
            width_mm=38, height_mm=190, printer_name='SYN eigener Ordnerdrucker',
            copies=3, scale_percent=90, margin_top_mm=2, margin_bottom_mm=0,
            margin_left_mm=0, margin_right_mm=0))
        personal('production_test', dict(printer_name='SYN Fertigungsprüfung'))
        personal('final_inspection', dict(printer_name='SYN Endkontrolle'))
        profiles = document._sab_original_print_profiles()
        profile = original_print_profile(profiles['Ordner'])
        self.assertEqual(profile['printer_name'], 'SYN eigener Ordnerdrucker')
        self.assertEqual((profile['width_mm'], profile['height_mm'], profile['copies'],
                          profile['scale_percent']), (38, 190, 3, 90))
        self.assertIn('problem', profiles['Endprüfung'])
        self.assertIn('SYN eigener Ordnerdrucker', original_print_instructions(profiles, 0))
        self.assertIsNone(original_print_profile(profiles['Endprüfung']))
