from odoo import models, _
from odoo.exceptions import ValidationError

from .sab_production_print_wizard import DOCUMENT_FIELD_MAP


class SabProductionPrintWizardRepair(models.TransientModel):
    _inherit = "sab.production.print.wizard"

    def _sab_ensure_print_lines(self):
        self.ensure_one()
        return self._sab_refresh_print_rows()

    def action_select_all(self):
        self.ensure_one()
        valid_lines = self._sab_ensure_print_lines()
        if not valid_lines:
            raise ValidationError(
                _(
                    "Für diesen Fertigungsauftrag konnten auch nach erneuter "
                    "Dokumentvorbereitung keine druckbaren Schränke ermittelt werden."
                )
            )
        valid_lines.write(
            {field_name: True for field_name in DOCUMENT_FIELD_MAP.values()}
        )
        return self._reopen()

    def _selected_documents(self):
        self.ensure_one()
        if not self.line_ids:
            self._sab_ensure_print_lines()
        return super()._selected_documents()
