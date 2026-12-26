"""Supplier details for the original Odoo contact, shared by every order path."""
import os
from urllib.parse import urlsplit

from odoo import api, fields, models, tools, _
from odoo.exceptions import AccessError, ValidationError


DEV_KEY = 'sab_project.development_order_recipient'
ADDRESS = {'street': 'Straße und Hausnummer', 'zip': 'PLZ', 'city': 'Ort', 'country_id': 'Land'}
CONTACT = ('email', 'phone', 'street', 'street2', 'zip', 'city', 'country_id', 'state_id')


def _development(env):
    # Never use a client-supplied context flag or request header for routing.
    stage = os.environ.get('ODOO_STAGE', '').lower()
    if stage in ('production', 'staging'):
        return False
    if stage in ('development', 'dev'):
        return True
    host = urlsplit(env['ir.config_parameter'].sudo().get_param('web.base.url', '')).hostname or ''
    prefix = 'spreyer-prog-sab-p-agent-leitfaden-gesamtstand-'
    return (env.cr.dbname.startswith(prefix) or
            (host.startswith(prefix) and host.endswith('.dev.odoo.com')))


def _email(value):
    addresses = tools.mail.email_normalize_all(value or '')
    return tools.email_normalize(value or '') if len(addresses) == 1 else False


def _recipient(env, partner):
    if _development(env):
        return _email(env['ir.config_parameter'].sudo().get_param(DEV_KEY))
    return _email(partner.email)


def _missing(partner):
    missing = []
    if not (partner.name or '').strip():
        missing.append('Name')
    for key, label in ADDRESS.items():
        value = partner[key]
        if not (value.strip() if isinstance(value, str) else value):
            missing.append(label)
    term = partner.commercial_partner_id.property_supplier_payment_term_id
    if not term or not term.active or (term.company_id and term.company_id != partner.env.company):
        missing.append('Zahlungsbedingung')
    if not _recipient(partner.env, partner):
        missing.append('Testadresse in den Einstellungen' if _development(partner.env) else 'eindeutige Bestell-E-Mail')
    return missing


def _buyer(env):
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('sab_project.group_sab_purchasing')):
        raise AccessError(_('Lieferantendaten darf nur der Einkauf bearbeiten.'))


class VendorMaster(models.Model):
    _inherit = 'sab.supplier'

    sab_vendor_email = fields.Char(related='partner_id.email', string='Bestell-E-Mail', compute_sudo=False)
    sab_vendor_phone = fields.Char(related='partner_id.phone', string='Telefon', compute_sudo=False)
    sab_vendor_street = fields.Char(related='partner_id.street', string='Straße', compute_sudo=False)
    sab_vendor_zip = fields.Char(related='partner_id.zip', string='PLZ', compute_sudo=False)
    sab_vendor_city = fields.Char(related='partner_id.city', string='Ort', compute_sudo=False)
    sab_vendor_country_id = fields.Many2one(related='partner_id.country_id', string='Land', compute_sudo=False)
    sab_vendor_terms = fields.Many2one(related='partner_id.commercial_partner_id.property_supplier_payment_term_id',
                                      string='Zahlungsbedingung', compute_sudo=False)

    def action_sab_vendor_contact(self):
        self.ensure_one()
        return self.env['sab.vendor.contact']._open(self)


class VendorOrder(models.Model):
    _inherit = 'purchase.order'

    sab_vendor_missing = fields.Char(string='Lieferantendaten fehlen', compute='_compute_sab_vendor_contact')
    sab_vendor_recipient = fields.Char(string='Bestell-E-Mail', compute='_compute_sab_vendor_contact',
                                      groups='sab_project.group_sab_purchasing,base.group_system')
    sab_vendor_test = fields.Boolean(compute='_compute_sab_vendor_contact')

    @api.depends_context('company')
    @api.depends('partner_id', 'company_id', 'partner_id.name', 'partner_id.street', 'partner_id.email',
                 'partner_id.country_id', 'partner_id.zip', 'partner_id.city', 'sab_is_suite_order',
                 'partner_id.commercial_partner_id.property_supplier_payment_term_id')
    def _compute_sab_vendor_contact(self):
        for order in self:
            partner = order.partner_id.with_company(order.company_id) if order.sab_is_suite_order and order.company_id else False
            order.sab_vendor_missing = ', '.join(_missing(partner)) if partner else False
            order.sab_vendor_recipient = _recipient(self.env, partner) if partner else False
            order.sab_vendor_test = bool(partner and _development(self.env))

    def action_sab_vendor_contact(self):
        self.ensure_one()
        self.check_access('read')
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.company_id != self.env.company:
            raise ValidationError(_('Bitte eine SAB-P-Bestellung der aktiven Firma auswählen.'))
        if self.sab_vendor_link_error and self.sab_can_choose_supplier:
            return self.action_sab_choose_supplier()
        self._sab_check_order_vendor()
        return self.env['sab.vendor.contact']._open(self.sab_supplier_id, self)


class VendorContact(models.TransientModel):
    _name = 'sab.vendor.contact'
    _description = 'Lieferantendaten bearbeiten'

    supplier_id = fields.Many2one('sab.supplier', string='Lieferant', readonly=True)
    order_id = fields.Many2one('purchase.order', string='Bestellung', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Odoo-Kontakt', required=True, readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True)
    revision = fields.Char(readonly=True)
    email = fields.Char(string='Bestell-E-Mail')
    phone = fields.Char(string='Telefon')
    street = fields.Char(string='Straße und Hausnummer')
    street2 = fields.Char(string='Adresszusatz')
    zip = fields.Char(string='PLZ')
    city = fields.Char(string='Ort')
    state_id = fields.Many2one('res.country.state', string='Bundesland')
    country_id = fields.Many2one('res.country', string='Land')
    payment_term_id = fields.Many2one('account.payment.term', string='Zahlungsbedingung')
    use_for_draft = fields.Boolean(string='Zahlungsbedingung in diesen Bestellentwurf übernehmen')
    can_apply = fields.Boolean(readonly=True)
    development = fields.Boolean(readonly=True)
    test_recipient = fields.Char(string='Testempfänger', readonly=True)
    missing = fields.Char(string='Für die Bestellung fehlen', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Bitte die Lieferantendaten am Lieferanten oder an der Bestellung öffnen.'))

    def write(self, vals):
        _buyer(self.env)
        if set(vals) - set(CONTACT) - {'payment_term_id', 'use_for_draft'}:
            raise AccessError(_('Die Lieferantenzuordnung darf nicht verändert werden.'))
        return super().write(vals)

    @api.model
    def _partner(self, supplier, order):
        _buyer(self.env)
        if order:
            order.check_access('read')
            if not order.sab_is_suite_order or order.company_id != self.env.company or order.sab_supplier_id != supplier:
                raise ValidationError(_('Die Bestellzuordnung hat sich geändert. Bitte neu öffnen.'))
        if supplier:
            supplier.check_access('read')
            if not supplier.active or (order and supplier.partner_id != order.partner_id):
                raise ValidationError(_('Bitte die Verknüpfung des Lieferanten zum Odoo-Kontakt prüfen.'))
        partner = order.partner_id if order else supplier.partner_id
        if not partner or not partner.active or (partner.company_id and partner.company_id != self.env.company):
            raise ValidationError(_('Aktiver Lieferantenkontakt der aktuellen Firma erforderlich.'))
        partner.check_access('read')
        return partner

    @api.model
    def _open(self, supplier, order=None):
        partner = self._partner(supplier, order)
        term = partner.commercial_partner_id.property_supplier_payment_term_id
        values = {k: partner[k].id if k.endswith('_id') else partner[k] for k in CONTACT}
        can_apply = bool(order and order.state == 'draft' and not order.sab_order_dispatch_state)
        dev = _development(self.env)
        values.update(supplier_id=supplier.id, partner_id=partner.id, order_id=order.id if order else False,
                      company_id=self.env.company.id, revision=str(partner.write_date), payment_term_id=term.id,
                      development=dev, test_recipient=_recipient(self.env, partner) if dev else False,
                      can_apply=can_apply, use_for_draft=bool(can_apply and not order.payment_term_id),
                      missing=', '.join(_missing(partner)) or False)
        model = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        entry = super(VendorContact, model).create(values)
        return {'type': 'ir.actions.act_window', 'name': _('Lieferantendaten · %s') % partner.display_name,
                'res_model': self._name, 'view_mode': 'form', 'target': 'new', 'res_id': entry.id,
                'views': [(self.env.ref('sab_project.view_sab_vendor_contact').id, 'form')],
                'context': {'create': False, 'edit': True, 'form_view_initial_mode': 'edit'}}

    def action_save(self):
        self.ensure_one()
        self.check_access('write')
        with self.env.cr.savepoint():
            return self._apply_contact()

    def _apply_contact(self):
        if self.company_id != self.env.company:
            raise ValidationError(_('Die aktive Firma hat gewechselt. Bitte neu öffnen.'))
        doc = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        partner = doc._partner(doc.supplier_id, doc.order_id)
        self.env.cr.execute('SELECT id FROM res_partner WHERE id = %s FOR UPDATE', [partner.id])
        partner.invalidate_recordset()
        if partner != doc.partner_id or str(partner.write_date) != doc.revision:
            raise ValidationError(_('Der Kontakt wurde geändert. Bitte neu öffnen.'))
        if doc.email and not _email(doc.email) and (not doc.development or doc.email != partner.email):
            raise ValidationError(_('Bitte genau eine gültige Bestell-E-Mail angeben.'))
        if doc.state_id and doc.state_id.country_id != doc.country_id:
            raise ValidationError(_('Bundesland und Land stimmen nicht überein.'))
        term = doc.payment_term_id
        term.check_access('read')
        if term and (not term.active or (term.company_id and term.company_id != doc.company_id)):
            raise ValidationError(_('Ungültige Zahlungsbedingung für die aktuelle Firma.'))
        changes = {}
        for key in CONTACT:
            value = doc[key] if key.endswith('_id') else (doc[key] or '').strip() or False
            if value != partner[key]:
                changes[key] = value.id if key.endswith('_id') else value
        if term != partner.commercial_partner_id.property_supplier_payment_term_id:
            if partner != partner.commercial_partner_id:
                raise ValidationError(_('Zahlungsbedingungen bitte am Hauptkontakt der Firma bearbeiten.'))
            changes['property_supplier_payment_term_id'] = term.id
        if changes:
            target = partner
            if not partner.has_access('write'):
                # Purchase users have read-only access to the general address book.
                # Only allow these fields on dedicated, linked supplier contacts.
                vendor = partner.sudo().with_context(active_test=False)
                if (not doc.supplier_id or vendor.supplier_rank < 1 or vendor.customer_rank
                        or vendor.parent_id or vendor.user_ids or vendor.ref_company_ids
                        or vendor.child_ids.filtered(lambda p: p.user_ids or p.ref_company_ids
                                                    or (p.company_id and p.company_id != doc.company_id))):
                    raise AccessError(_('Dieser Kontakt ist auch anderweitig verknüpft. Bitte mit Kontaktrechten bearbeiten.'))
                doc.supplier_id.check_access('write')
                target = vendor.with_context(active_test=True)
            target.write(changes)
        if doc.use_for_draft:
            order = doc.order_id
            if not doc.can_apply or not order or order.state != 'draft' or order.sab_order_dispatch_state:
                raise ValidationError(_('Nur ein offener Entwurf darf die Zahlungsbedingung übernehmen.'))
            order.write({'payment_term_id': term.id})
        return {'type': 'ir.actions.act_window_close'}


class VendorTestAddress(models.TransientModel):
    _name = 'sab.vendor.test.address'
    _description = 'Testadresse für Bestellungen'

    email = fields.Char(string='Testadresse', required=True,
                        default=lambda self: self.env['ir.config_parameter'].get_param(DEV_KEY))

    def action_save(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system') or not _development(self.env):
            raise AccessError(_('Die Testadresse ist nur in der Entwicklungsumgebung einstellbar.'))
        email = _email(self.email)
        if not email:
            raise ValidationError(_('Bitte genau eine gültige Testadresse eingeben.'))
        self.env['ir.config_parameter'].set_param(DEV_KEY, email)
        return {'type': 'ir.actions.act_window_close'}
