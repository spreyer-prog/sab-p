import base64
from zipfile import BadZipFile

from odoo import api, fields, http, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from .sab_original_excel import package, templates, protocol_matches_print_identity, package_cabinets
from .sab_production_dispatch import dispatch_quantity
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
        self.ensure_one()
        self.check_access('read')
        cabinet = self.cabinet_bom_id
        if not cabinet or cabinet.order_id != self.order_id or cabinet.bom_scope != 'cabinet':
            raise UserError('Materialliste: Verteiler und Kundenauftrag sind nicht eindeutig zugeordnet.')
        items = []
        seen = set()
        # Resolve the full cabinet-specific set, then enforce the caller's read rights.
        needs = self.env['sab.purchase.requirement'].sudo().search([
            ('order_id', '=', self.order_id.id),
            ('odoo_purchase_line_id.order_id.state', 'in', ['purchase', 'done']),
            '|', ('bom_id', '=', cabinet.id), ('source_cabinet_bom_id', '=', cabinet.id),
        ], order='sequence,id').with_env(self.env)
        needs.check_access('read')
        for need in needs:
            line = need.odoo_purchase_line_id
            line.check_access('read')
            line.order_id.check_access('read')
            if (not line.order_id.sab_is_suite_order or line.order_id.company_id != self.order_id.company_id
                    or line.display_type or need.odoo_product_id != line.product_id
                    or need not in line._sab_material_requirements()):
                raise UserError('Materialliste: Bestellposition und Verteilerbedarf sind nicht eindeutig zugeordnet.')
            if line.id in seen:
                continue
            seen.add(line.id)
            product = line.product_id
            # Never substitute a later supplier master number for the actual order reference.
            reference = line.sab_ordered_supplier_article_number or 'Nicht eindeutig – Bestellbeleg prüfen'
            items.append((product.default_code, reference,
                          line.name, line.order_id.partner_id.name, getattr(product, 'website_url', False)))
        return items

    def _sab_original_serial(self, docs):
        self.ensure_one()
        labels = docs.filtered(lambda d: d.document_type == 'nameplate')
        if len(labels) > 1:
            raise UserError('Fertigungsmappe: Typenschild nicht eindeutig zugeordnet.')
        if self.document_type == 'commissioning':
            # Commissioning sheets deliberately have no individual cabinet serial.
            if not labels and docs.filtered(lambda d: d.state == 'completed'):
                raise UserError('Fertigungsmappe: Typenschild für den abgeschlossenen Prüfstand fehlt.')
            return labels.sab_cabinet_serial if labels else False
        if labels and self.sab_cabinet_serial != labels.sab_cabinet_serial:
            raise UserError('Fertigungsmappe: Seriennummer und Typenschild stimmen nicht überein.')
        return self.sab_cabinet_serial

    def _sab_original_print_profiles(self):
        """Use the current user's own effective native printing profiles."""
        self.ensure_one()
        self.check_access('read')
        Profile = self.env['sab.production.print.profile']
        keys = ('paper_kind', 'orientation', 'width_mm', 'height_mm',
                'margin_top_mm', 'margin_bottom_mm', 'margin_left_mm', 'margin_right_mm',
                'scale_percent', 'copies')

        def snapshot(kind):
            profile = Profile.effective_profile(kind)
            if not profile:
                return None
            profile.check_access('read')
            return dict({key: profile[key] for key in keys},
                        printer_name=profile.resolved_printer_name())

        profiles = {title: snapshot(kind) for title, kind in (
            ('Versand', 'shipping_sheet'), ('Ordner', 'folder_label'),
            ('Typenschild', 'nameplate'), ('Beipack', 'add_pack'),
            ('Infoschild', 'info_sheet'), ('Kommissionierung', 'commissioning'))}
        production, final = snapshot('production_test'), snapshot('final_inspection')
        if production and final and production != final:
            profiles['Endprüfung'] = {'problem': 'Fertigungsprüfung und Endkontrolle haben unterschiedliche Druckprofile.'}
        else:
            profiles['Endprüfung'] = final or production
        return profiles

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
        docs = self.sudo().search([
            ('production_order_id', '=', self.production_order_id.id),
            ('cabinet_bom_id', '=', self.cabinet_bom_id.id),
            ('cabinet_instance_no', '=', self.cabinet_instance_no),
            ('document_type', 'in', ['production_test', 'final_inspection', 'nameplate']),
        ], order='sab_protocol_revision desc, id desc').with_env(self.env)
        docs.check_access('read')
        expected_serial = self._sab_original_serial(docs)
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
                                                           expected_serial)):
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
        return package(base64.b64decode(data), values, checks, plate, self._sab_original_material(),
                       profiles=self._sab_original_print_profiles())



class ProductionOrderOriginalFolder(models.Model):
    _inherit = 'sab.production.order'

    def _sab_original_batch_documents(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('project.group_project_manager'):
            raise AccessError('Nur die Projektleitung darf die Originalmappen gesammelt herunterladen.')
        bom, order = self.bom_id, self.order_id
        for record in (bom, order, self.project_id):
            record.check_access('read')
        if (not bom or bom.bom_scope != 'cabinet' or bom.state != 'released'
                or not order or order.company_id != self.env.company
                or order.sab_project_id != self.project_id or bom.order_id != order
                or bom.project_id != self.project_id
                or not bom.cabinet_line_id or bom.cabinet_line_id.order_id != order
                or not dispatch_quantity(bom.cabinet_line_id.quantity)):
            raise UserError('Bitte einen eindeutigen freigegebenen Verteiler der aktiven Firma öffnen.')
        count = self._sab_physical_cabinet_count(bom)
        docs = self.env['sab.production.document'].sudo().search([
            ('production_order_id', '=', self.id), ('document_type', '=', 'nameplate'),
        ], order='cabinet_instance_no,id').with_env(self.env)
        docs.check_access('read')
        if (len(docs) != count or docs.mapped('cabinet_instance_no') != list(range(1, count + 1))
                or any(doc.cabinet_bom_id != bom or doc.order_id != order
                       or doc.project_id != self.project_id or doc.cabinet_instance_count != count
                       for doc in docs)):
            raise UserError('Originalmappen: Bitte zuerst die vollständigen Fertigungsdokumente für alle physischen Schränke vorbereiten. Abweichende Zuordnungen prüfen.')
        return docs

    def action_sab_original_batch(self):
        self._sab_original_batch_documents()
        return dict(type='ir.actions.act_url', target='download',
                    url='/sab/original-folder-batch/%d' % self.id)

    def _sab_original_batch_export(self):
        docs = self._sab_original_batch_documents()
        return package_cabinets(len(docs), (
            (doc.cabinet_instance_no, doc._sab_original_export()) for doc in docs))


class OriginalDownload(http.Controller):
    @http.route('/sab/original-folder/<int:doc_id>', type='http', auth='user', methods=['GET'])
    def download(self, doc_id):
        document = request.env['sab.production.document'].browse(doc_id).exists()
        if not document:
            return request.not_found()
        return request.make_response(document._sab_original_export(), headers=[
            ('Content-Type', 'application/zip'), ('Cache-Control', 'private, no-store'),
            ('Content-Disposition', 'attachment; filename="Fertigungsmappe-%d.zip"' % doc_id)])


    @http.route('/sab/original-folder-batch/<int:production_id>', type='http', auth='user', methods=['GET'])
    def download_batch(self, production_id):
        production = request.env['sab.production.order'].browse(production_id).exists()
        if not production:
            return request.not_found()
        return request.make_response(production._sab_original_batch_export(), headers=[
            ('Content-Type', 'application/zip'), ('Cache-Control', 'private, no-store'),
            ('Content-Disposition', 'attachment; filename="Fertigungsmappen-%d.zip"' % production_id)])
