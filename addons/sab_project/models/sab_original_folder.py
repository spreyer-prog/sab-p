import base64
from zipfile import BadZipFile

from odoo import api, fields, http, models
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from .sab_original_excel import package, templates, protocol_matches_print_identity
from .sab_production_document import PRODUCTION_TEST_CHECK_CODES, FINAL_INSPECTION_CHECK_CODES


class Company(models.Model):
    _inherit = 'res.company'

    sab_original_folder = fields.Binary(
        string='Originalvorlagen Fertigungsmappe (ZIP)', groups='base.group_system',
        attachment=True, copy=False)

    @api.constrains('sab_original_folder')
    def _check_original_folder(self):
        for company in self:
            if company.sab_original_folder:
                try:
                    list(templates(base64.b64decode(company.sab_original_folder)))
                except (ValueError, BadZipFile, RuntimeError, OSError) as exc:
                    raise ValidationError('Bitte den unveränderten ZIP-Satz mit den fünf Originalvorlagen hochladen.') from exc


class ProductionDocument(models.Model):
    _inherit = 'sab.production.document'

    def action_sab_original_folder(self):
        self.ensure_one()
        return dict(type='ir.actions.act_url', target='download',
                    url='/sab/original-folder/%d' % self.id)

    def _sab_original_material(self):
        items = []
        seen = set()
        needs = self.env['sab.purchase.requirement'].search([
            ('order_id', '=', self.order_id.id),
            ('odoo_purchase_line_id.order_id.state', 'in', ['purchase', 'done']),
        ], order='sequence,id')
        for need in needs:
            if need.bom_id != self.cabinet_bom_id and need.source_cabinet_bom_id != self.cabinet_bom_id:
                continue
            line = need.odoo_purchase_line_id
            if line.id in seen:
                continue
            seen.add(line.id)
            product = line.product_id
            items.append((product.default_code, need.supplier_product_id.supplier_article_number,
                          line.name, line.order_id.partner_id.name, getattr(product, 'website_url', False)))
        return items

    def _sab_original_export(self):
        self.ensure_one()
        self.check_access('read')
        company = self.order_id.company_id
        if not self.env.user.has_group('base.group_user') or company not in self.env.companies:
            raise UserError('Keine Berechtigung für diese Fertigungsmappe.')
        # Only read the fixed, validated template set with elevated rights.
        data = company.sudo().with_context(bin_size=False, bin_size_sab_original_folder=False).sab_original_folder
        if not data:
            raise UserError('Zuerst die Originalvorlagen unter Einstellungen → Unternehmen hinterlegen.')
        docs = self.search([
            ('production_order_id', '=', self.production_order_id.id),
            ('cabinet_bom_id', '=', self.cabinet_bom_id.id),
            ('cabinet_instance_no', '=', self.cabinet_instance_no),
        ], order='sab_protocol_revision desc, id desc')
        identity = {name: self[name] for name in
                    ('project_reference', 'project_name', 'customer_name', 'cabinet_name')}
        checks = {}
        for kind, prefix, codes, rows, end in [
            ('production_test', 'sab_test', PRODUCTION_TEST_CHECK_CODES,
             [*range(11,19), *range(21,25), 27,28,29,31,32,35,36,37,40,44,47,48,49], 59),
            ('final_inspection', 'sab_final', FINAL_INSPECTION_CHECK_CODES,
             [*range(75,92,2), 95,97,99, *range(103,118,2)], 123),
        ]:
            doc = docs.filtered(lambda d: d.document_type == kind)[:1]
            if not doc or doc.state != 'completed':
                continue
            if (not doc.sab_protocol_completed_at or not doc.sab_protocol_completed_by_id
                    or not protocol_matches_print_identity(doc.sab_protocol_header_snapshot,
                                                           identity, doc.sab_cabinet_serial,
                                                           self.sab_cabinet_serial)):
                raise UserError('Der abgeschlossene Prüfstand gehört nicht eindeutig zum aktuellen Dokumentkopf. '
                                'Bitte Prüfstand und Schrankzuordnung prüfen; keine fremden Prüfergebnisse exportieren.')
            doc._sab_check_production_test_completion()
            doc._sab_check_final_inspection_completion()
            for code, row in zip(codes, rows):
                key = prefix+'_'+code
                result = doc[key+'_result']
                note = doc[key+'_note']
                if end == 123:
                    checks['R%d' % row] = doc[key+'_initials']
                    note = ' · '.join(filter(None, (result, note)))
                else:
                    checks['R%d' % row] = result
                checks['V%d' % row] = note
            checks['R%d' % end] = doc.inspector_name
            if doc.inspection_date:
                checks['A%d' % end] = 'Wermelskirchen/ '+doc.inspection_date.strftime('%d.%m.%Y')
            if end == 59 and doc.sab_test_measurement_status == 'recorded':
                checks.update(J52=doc.test_voltage, Y52=doc.insulation_resistance,
                              J55=doc.protective_conductor_resistance)
        label = docs.filtered(lambda d: d.document_type == 'nameplate')[:1]
        plate = dict(B5=label.type_designation or label.cabinet_type, B7=label.construction_year or False,
                     F7=(label.standard_family+' - ') if label.standard_family else False,
                     G7=label.standard_part, B8=label.rated_voltage or False,
                     F8=label.rated_current or False, B9=label.frequency or False,
                     F9=label.busbar_current or False, B10=label.protection_class, F10=label.ip_rating)
        if label.state != 'completed':
            # Never print default electrical ratings as confirmed cabinet data.
            plate = dict.fromkeys(plate, False)
        values = (self.project_reference, self.project_name, self.cabinet_instance_label or self.cabinet_name,
                  self.customer_name, self.responsible_name,
                  self.delivery_date.strftime('%d.%m.%Y') if self.delivery_date else False)
        return package(base64.b64decode(data), values, checks, plate, self._sab_original_material())


class OriginalDownload(http.Controller):
    @http.route('/sab/original-folder/<int:doc_id>', type='http', auth='user', methods=['GET'])
    def download(self, doc_id):
        document = request.env['sab.production.document'].browse(doc_id).exists()
        if not document:
            return request.not_found()
        return request.make_response(document._sab_original_export(), headers=[
            ('Content-Type', 'application/zip'), ('Cache-Control', 'private, no-store'),
            ('Content-Disposition', 'attachment; filename="Fertigungsmappe-%d.zip"' % doc_id)])
