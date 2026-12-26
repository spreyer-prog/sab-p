"""Private optional source LV for a SAB-P quotation; never sent to the customer."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


_LV_FIELDS = frozenset(('sab_original_lv_file', 'sab_original_lv_filename'))


class SaleOrderOriginalLv(models.Model):
    _inherit = 'sale.order'

    # Keep the original in a protected field, rather than a mutable chatter
    # attachment. Native copy_data makes independent values for revisions.
    sab_original_lv_file = fields.Binary(
        string='Original-LV', attachment=False, copy=True, groups='base.group_user',
        help='Optionale interne Originaldatei; keine automatische Auswertung oder Versendung.',
    )
    sab_original_lv_filename = fields.Char(
        string='Dateiname Original-LV', copy=True, groups='base.group_user',
    )

    @api.constrains('sab_original_lv_file', 'sab_original_lv_filename',
                    'sab_calculation_source', 'sab_project_id')
    def _sab_check_original_lv(self):
        for order in self:
            if not order.sab_original_lv_file:
                continue
            if not order.sab_project_id or order.sab_calculation_source != 'lv':
                raise ValidationError(_('Das Original-LV gehört zu einem SAB-P LV-Angebot.'))
            if not (order.sab_original_lv_filename or '').strip():
                raise ValidationError(_('Bitte einen Dateinamen zum Original-LV angeben.'))

    def write(self, vals):
        if _LV_FIELDS.intersection(vals) and any(
            order.state not in ('draft', 'sent') or order.sab_offer_release_state == 'released'
            for order in self
        ):
            raise ValidationError(_('Das Original-LV eines festgeschriebenen Angebots ist gesperrt. Bitte eine Revision anlegen.'))
        return super().write(vals)


class IrBinaryOriginalLv(models.AbstractModel):
    _inherit = 'ir.binary'

    def _record_to_stream(self, record, field_name):
        if record._name == 'sale.order' and field_name == 'sab_original_lv_file':
            # A public quotation token must not grant access to this internal
            # file even if the native binary resolver returned a sudo record.
            if not self.env.user.has_group('base.group_user'):
                raise AccessError(_('Das Original-LV ist nur intern verfügbar.'))
            record.with_user(self.env.user).sudo(False).check_access('read')
        return super()._record_to_stream(record, field_name)
