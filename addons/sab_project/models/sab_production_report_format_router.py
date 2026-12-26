from odoo import _, models
from odoo.exceptions import ValidationError


class SabProductionDocumentFormatRouter(models.Model):
    _inherit = "sab.production.document"

    def _sab_individual_print_jobs(self):
        """Build one report action per physical sheet and configured copy."""
        documents = self.exists()
        Profile = self.env["sab.production.print.profile"]
        default_printer = self.env["ir.config_parameter"].sudo().get_param(
            "sab_project.default_pdf_printer", "PDF-Drucker"
        )
        sortable = []
        for document in documents:
            profile = Profile.effective_profile(document.document_type, self.env.user)
            sortable.append(
                (profile.sequence if profile else 999, document.id, document, profile)
            )

        jobs = []
        for _sequence, _document_id, document, profile in sorted(sortable):
            action = document._sab_production_report_action()
            copies = profile.copies if profile else 1
            printer_name = (
                profile.resolved_printer_name() if profile else default_printer
            )
            for copy_number in range(1, copies + 1):
                jobs.append(
                    {
                        "label": document.name,
                        "printer_name": printer_name,
                        "copy_number": copy_number,
                        "copies": copies,
                        "action": action,
                    }
                )
        return jobs

    def action_print_documents_separately(self):
        documents = self.exists()
        if not documents:
            raise ValidationError(_("Bitte mindestens ein Blatt zum Drucken auswählen."))

        jobs = documents._sab_individual_print_jobs()
        return {
            "type": "ir.actions.client",
            "tag": "sab_production_multi_print",
            "name": _("Fertigungsdruck"),
            "target": "main",
            "params": {
                "jobs": jobs,
                "menu_id": self.env.ref(
                    "sab_project.sab_production_document_menu"
                ).id,
            },
        }

    def _sab_production_report_action(self):
        documents = self.exists()
        if len(documents) != 1:
            # Ein gemischter Fertigungsordner bleibt eine gemeinsame PDF-Vorschau.
            # Unterschiedliche physische Papierformate/Drucker werden nur beim
            # Einzelblattdruck sicher angewendet.
            return super()._sab_production_report_action()

        document = documents[0]
        profile = self.env["sab.production.print.profile"].effective_profile(
            document.document_type,
            user=self.env.user,
        )
        if profile:
            return document._sab_production_report_action_for_profile(profile)

        # Rückfall für Datenbanken, in denen noch keine Druckprofile angelegt sind.
        report_xmlid = {
            "run_card": "sab_project.action_report_sab_run_card_studio",
            "production_test": "sab_project.action_report_sab_production_test_studio",
            "final_inspection": "sab_project.action_report_sab_final_inspection_studio",
            "missing_parts": "sab_project.action_report_sab_missing_parts_studio",
            "shipping_sheet": "sab_project.action_report_sab_shipping_sheet_studio",
            "add_pack": "sab_project.action_report_sab_add_pack_studio",
            "conformity": "sab_project.action_report_sab_conformity_studio",
            "commissioning": "sab_project.action_report_sab_commissioning_studio",
            "nameplate": "sab_project.action_report_sab_nameplate_studio",
            "info_sheet": "sab_project.action_report_sab_info_sheet_studio",
            "folder_label": "sab_project.action_report_sab_folder_label_studio",
        }.get(document.document_type)
        if not report_xmlid:
            return super()._sab_production_report_action()

        report = self.env.ref(report_xmlid, raise_if_not_found=False)
        if not report:
            return super()._sab_production_report_action()

        report_context = {
            **dict(self.env.context),
            "lang": "en_US",
            "active_model": self._name,
            "active_id": document.id,
            "active_ids": [document.id],
            "sab_multi_production_print": False,
            "sab_native_sheet_format": True,
        }
        filename = document.with_context(report_context)._sab_pdf_filename()
        action = report.read()[0]
        action.update(
            {
                "type": "ir.actions.report",
                "name": filename,
                "report_type": report.report_type,
                "report_name": report.report_name,
                "report_file": report.report_file,
                "context": report_context,
            }
        )
        return action


    def _sab_production_report_action_for_profile(self, profile):
        """Use the exact selected profile; never trust a client context override."""
        self.ensure_one()
        self.check_access("read")
        profile.ensure_one()
        profile.check_access("read")
        if profile.document_type != self.document_type:
            raise ValidationError(_("Druckprofil und Dokumentart stimmen nicht überein."))
        document = self
        report = profile._ensure_runtime_report_action()
        report_context = {
            **dict(self.env.context),
            "lang": "en_US",
            "active_model": self._name,
            "active_id": document.id,
            "active_ids": [document.id],
            "sab_multi_production_print": False,
            "sab_native_sheet_format": True,
            "sab_print_profile_id": profile.id,
            "sab_printer_name": profile.resolved_printer_name(),
            "sab_print_scale_percent": profile.scale_percent,
            "sab_print_width_mm": profile.width_mm,
            "sab_print_height_mm": profile.height_mm,
            "sab_print_orientation": profile.orientation,
        }
        filename = self.with_context(report_context)._sab_pdf_filename()
        action = report.read()[0]
        action.update(
            {
                "type": "ir.actions.report",
                "name": filename,
                "report_type": report.report_type,
                "report_name": report.report_name,
                "report_file": report.report_file,
                "context": report_context,
            }
        )
        return action



class SabProductionPdfLayout(models.Model):
    _inherit = "ir.actions.report"

    def _prepare_html(self, html, report_model=False):
        result = super()._prepare_html(html, report_model=report_model)
        if report_model != "sab.production.document" or not result:
            return result
        bodies, ids, header, footer, options = result
        # Without div.article Odoo 19 forwards only the children of main to
        # wkhtmltopdf. Restore the encoding and the CSS scope lost in that
        # step, leaving native article layouts and all other reports alone.
        if ids:
            return result
        prefix = (
            '<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"/>'
            '<meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>'
            '<style>html,body,#wrapwrap,main{margin:0;padding:0}'
            'body{font-family:Arial,Helvetica,sans-serif}'
            'td,th{box-sizing:border-box}'
            '.page + .page{page-break-before:always}</style></head>'
            '<body><div id="wrapwrap"><main>'
        )
        pages = [prefix + str(body) + '</main></div></body></html>' for body in bodies]
        return pages, ids, header, footer, options
