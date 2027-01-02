import base64
import csv
import io
import logging
import os
import re
import zipfile

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


_logger = logging.getLogger(__name__)


class SabBatchImport(models.TransientModel):
    _name = "sab.batch.import"
    _description = "SAB-P Sammelimport"

    file_ids = fields.Many2many("ir.attachment", string="Importdateien")
    supplier_id = fields.Many2one("sab.supplier", string="Lieferant für DATANORM")
    update_existing = fields.Boolean(string="Bestehende Kunden und Lieferanten aktualisieren")
    result_text = fields.Text(string="Ergebnis", readonly=True)
    pending_name = fields.Char(readonly=True)
    pending_data = fields.Binary(attachment=False, readonly=True)

    allow_test_data = fields.Boolean(default=lambda self: self._can_load_test_data(), readonly=True)

    def _sab_is_test_database(self):
        return (
            os.environ.get("ODOO_STAGE") in ("development", "dev")
            and bool(re.fullmatch(
                r"spreyer-prog-sab-p-agent-leitfaden-gesamtstand-[0-9]+",
                self.env.cr.dbname,
            ))
        )

    def _can_load_test_data(self):
        return (
            self._sab_is_test_database()
            and self.env.user.has_group("base.group_system")
            and self.env.user.has_group("project.group_project_manager")
        )

    def _register_hook(self):
        # Odoo.sh may upgrade a temporary copy before starting the active DEV
        # registry. Recheck there, even when the version hasn't changed.
        result = super()._register_hook()
        if self.env.cr.dbname.startswith("spreyer-prog-sab-p-agent-leitfaden-gesamtstand-"):
            _logger.info("SAB-P DEV registration: stage=%s, eligible=%s",
                         os.environ.get("ODOO_STAGE"), self._sab_is_test_database())
            self._sab_load_build_data()
        return result

    @api.model
    def _sab_load_build_data(self):
        """Bootstrap this one development branch after its security and master data."""
        if not self.env.su or not self._sab_is_test_database():
            return False
        batch = self.with_user(self.env.ref("base.user_admin")).with_context(
            {}, tracking_disable=True, mail_create_nosubscribe=True, mail_notify_force_send=False,
        )
        if not batch._can_load_test_data():
            _logger.error("SAB-P DEV import skipped: administrator lacks import permission")
            return False

        params = self.env["ir.config_parameter"].sudo()
        key = "sab_project.dev.synthetic_bootstrap_v1"
        if params.get_param(key):
            return False  # Preserve manual edits, including renames and deletions.
        try:
            # Leave the Suite accessible if a fixture fails. Never commit partial data.
            with self.env.cr.savepoint():
                from .sab_synthetic_data import seed_development_database
                from .sab_dev_euro import euro_seed_context

                # Reserve the unique marker before importing. If any step fails,
                # this reservation rolls back together with all imported rows.
                marker = params.create({"key": key, "value": "initializing"})
                batch = euro_seed_context(batch)
                project, offers = seed_development_database(batch)
                if offers.currency_id.name != "EUR":
                    raise UserError("Das Testprojekt benötigt die EUR-Preisliste.")
                marker.value = "%s:%s" % (project.id, ",".join(map(str, offers.ids)))
                _logger.info("SAB-P DEV test data ready: project %s, offers %s",
                             project.sab_project_reference, offers.mapped("sab_offer_reference"))
        except Exception:
            _logger.exception("SAB-P DEV test data rolled back, will retry on next upgrade")
            return False
        return True

    def action_load_test_data(self):
        self.ensure_one()
        self.check_access("write")
        if not self._can_load_test_data():
            raise AccessError("Testdaten sind nur im freigegebenen Entwicklungsbuild zulässig.")
        if self.file_ids or self.result_text or self.supplier_id or self.pending_data:
            raise UserError("Bitte einen leeren Sammelimport öffnen.")
        from .sab_synthetic_data import build_payloads

        # No uploaded files, caller-supplied supplier or external connections.
        self = self.with_context({}, bin_size=False, tracking_disable=True,
                                 mail_create_nosubscribe=True, mail_notify_force_send=False)
        results = []
        for kind, filename, raw in build_payloads():
            values = {"file_data": base64.b64encode(raw)}
            values["filename" if kind == "calculation" else "file_name"] = filename
            if kind in ("supplier", "customer"):
                values.update(import_bank_data=False, update_existing=False)
            if kind == "datanorm":
                supplier = self.env["sab.supplier"].search([
                    ("supplier_number", "=", "SABP-SYN-L01"),
                ], limit=2)
                if len(supplier) != 1 or supplier.name != "SABP-SYN Testlieferant":
                    raise UserError("Der Testlieferant ist nicht eindeutig. Import abgebrochen.")
                values["supplier_id"] = supplier.id
            wizard = self.env["sab.%s.import" % kind].create(values)
            if kind == "calculation":
                wizard.action_check_file()
            if kind == "datanorm":
                wizard._prepare_import()
                wizard.action_process_chunk()
                if wizard.import_state != "done" or wizard.error_records or wizard.synced_odoo != 3:
                    raise UserError(wizard.last_error or "DATANORM-Testimport unvollständig.")
            else:
                wizard.action_import()
            results.append(wizard.workbook_info if kind == "calculation" else wizard.result_text)
        self.result_text = "\n\n".join(results)
        return self._reopen()

    @staticmethod
    def _kind(name, raw):
        suffix = name.lower().rsplit(".", 1)[-1]
        if suffix == "csv":
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")
            reader = csv.reader(io.StringIO(text), delimiter=";")
            header = next(reader, [])
            if header[:1] == ["EXTF"]:
                header = next(reader, [])
            if "Konto" in header and "Name (Adressattyp Unternehmen)" in header:
                return "supplier"
            if "Name/Firma" in header and "Kundennummer" in header:
                return "customer"
        if suffix in ("xls", "xlsx"):
            return "calculation"
        if suffix in ("zip", "001", "dat", "txt"):
            if suffix == "zip" and not zipfile.is_zipfile(io.BytesIO(raw)):
                raise UserError("Ungültiges ZIP-Archiv.")
            return "datanorm"
        raise UserError("Unbekanntes Importformat für %s" % name)

    def _reopen(self):
        return {"type": "ir.actions.act_window", "name": "Sammelimport",
                "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "new"}

    def action_import(self):
        self.ensure_one()
        self.check_access("write")
        self = self.with_context(bin_size=False)
        if self.result_text or not self.file_ids:
            raise UserError("Bitte einen neuen Sammelimport mit Dateien starten.")
        files = {}
        for attachment in self.file_ids:
            attachment.check_access("read")
            if attachment.type != "binary" or not attachment.raw:
                raise UserError("Eine Datei ist leer oder kein Upload.")
            kind = self._kind(attachment.name, attachment.raw)
            if kind in files:
                raise UserError("Je Importart ist nur eine Datei zulässig.")
            files[kind] = attachment

        results = []
        for kind in ("supplier", "customer", "calculation"):
            if kind not in files:
                continue
            upload = files[kind]
            values = {"file_data": base64.b64encode(upload.raw)}
            if kind == "calculation":
                values["filename"] = upload.name
            else:
                values.update(file_name=upload.name, import_bank_data=False,
                              update_existing=self.update_existing)
            wizard = self.env["sab.%s.import" % kind].create(values)
            if kind == "calculation":
                wizard.action_check_file()
            wizard.action_import()
            results.append(wizard.workbook_info if kind == "calculation" else wizard.result_text)

        upload = files.get("datanorm")
        if upload:
            self.write({"pending_data": base64.b64encode(upload.raw), "pending_name": upload.name})
            if not self.supplier_id:
                results.append("DATANORM wartet auf die Lieferantenauswahl.")
        self.result_text = "\n\n".join(results) or "DATANORM vorbereitet."
        if upload and self.supplier_id:
            return self.action_continue()
        return self._reopen()

    def action_continue(self):
        self.ensure_one()
        self.check_access("write")
        self = self.with_context(bin_size=False)
        if not self.pending_data or not self.supplier_id:
            raise UserError("DATANORM-Datei und Lieferant sind erforderlich.")
        wizard = self.env["sab.datanorm.import"].create({
            "file_data": self.pending_data, "file_name": self.pending_name,
            "supplier_id": self.supplier_id.id,
        })
        action = wizard.action_import()
        self.write({"pending_data": False, "pending_name": False})
        return action
