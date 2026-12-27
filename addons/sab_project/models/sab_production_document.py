import base64
import hashlib
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


PRODUCTION_DOCUMENT_TYPES = [
    ("conformity", "Konformitätserklärung"),
    ("production_test", "Prüfprotokoll Fertigung"),
    ("final_inspection", "Prüfprotokoll Endkontrolle"),
    ("run_card", "Laufkarte"),
    ("missing_parts", "Bestellung Fehlteile"),
    ("nameplate", "Typenschild"),
    ("info_sheet", "Infoschild / Prüfhinweis"),
    ("add_pack", "Beipackzettel"),
    ("commissioning", "Kommissionierung"),
]


PRODUCTION_TEST_CHECK_CODES = ("1_0", "1_1", "1_2", "1_3", "1_4", "1_5", "1_6", "1_7", "2_0", "2_1", "2_2", "2_3", "3_0", "3_1", "3_2", "3_3", "3_4", "4_0", "4_1", "4_2", "4_3", "5_0", "6_0", "6_1", "6_2",)
PRODUCTION_TEST_INPUT_FIELDS = tuple(
    "sab_test_%s_%s" % (code, suffix)
    for code in PRODUCTION_TEST_CHECK_CODES
    for suffix in ("result", "note")
)
PRODUCTION_TEST_RESULTS = [("iO", "iO – in Ordnung"), ("niO", "niO – nicht in Ordnung"), ("nr", "nr – nicht relevant")]


FINAL_INSPECTION_CHECK_CODES = ("1_0", "1_1", "1_2", "1_3", "1_4", "1_5", "1_6", "1_7", "1_8", "2_1", "2_2", "2_3", "3_0", "3_1", "3_2", "3_3", "3_4", "3_5", "3_6", "3_7",)
FINAL_INSPECTION_INPUT_FIELDS = tuple(
    "sab_final_%s_%s" % (code, suffix)
    for code in FINAL_INSPECTION_CHECK_CODES
    for suffix in ("result", "initials", "note")
)


PROTOCOL_TYPES = ("production_test", "final_inspection")
PROTOCOL_HEADER_FIELDS = (
    "project_reference", "project_name", "customer_name", "customer_street",
    "customer_zip", "customer_city", "responsible_name", "delivery_date", "cabinet_name",
)
PROTOCOL_EVIDENCE_FIELDS = frozenset(PROTOCOL_HEADER_FIELDS + PRODUCTION_TEST_INPUT_FIELDS
    + FINAL_INSPECTION_INPUT_FIELDS + (
        "production_order_id", "order_id", "project_id", "cabinet_bom_id", "cabinet_line_id",
        "cabinet_product_id", "cabinet_instance_no", "cabinet_instance_count",
        "cabinet_instance_label", "name", "document_type", "state", "cabinet_width_mm",
        "type_designation", "cabinet_type", "construction_year", "standard_family",
        "standard_part", "rated_voltage", "rated_current", "frequency", "busbar_current",
        "protection_class", "ip_rating", "test_voltage", "insulation_resistance",
        "protective_conductor_resistance", "inspector_name", "inspection_date",
        "next_maintenance_date", "note", "sab_test_measurement_status",
        "sab_test_device_reference", "sab_test_measurement_note",
    ))
CONFORMITY_TECHNICAL_FIELDS = (
    "cabinet_width_mm", "type_designation", "cabinet_type", "construction_year",
    "standard_family", "standard_part", "rated_voltage", "rated_current", "frequency",
    "busbar_current", "protection_class", "ip_rating",
)
PROTOCOL_SYSTEM_FIELDS = frozenset((
    "sab_conformity_review_history",
    "sab_protocol_revision", "sab_previous_protocol_id", "sab_protocol_header_snapshot",
    "sab_protocol_completed_at", "sab_protocol_completed_by_id", "sab_cabinet_serial",
    "sab_protocol_archive_pdf", "sab_protocol_archive_sha256", "sab_protocol_archive_filename",
    "sab_protocol_archived_at", "sab_protocol_archived_by_id",
))


def _sab_require_positive_protocol_checks(checks, codes):
    if set(checks) != set(codes):
        raise ValidationError(_("Der neueste Prüfstand ist nicht vollständig zugeordnet."))
    if any(checks[code]['result'] not in ('iO', 'nr') for code in codes):
        raise ValidationError(_("Nicht bestandene oder offene Prüfpositionen verhindern die interne Nachweisfreigabe."))
    if not any(checks[code]['result'] == 'iO' for code in codes):
        raise ValidationError(_("Ein ausschließlich als nicht relevant bewerteter Prüfstand genügt nicht."))
    if any(checks[code]['result'] == 'nr' and not (checks[code]['note'] or '').strip() for code in codes):
        raise ValidationError(_("Nicht relevante Prüfpositionen benötigen eine Begründung."))


def _sab_protocol_archive_payload(pdf, output_type):
    if (output_type != "pdf" or not isinstance(pdf, bytes)
            or not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF")):
        raise ValidationError(_("Kein vollständiges PDF erzeugt. Das Archiv bleibt unverändert."))
    return base64.b64encode(pdf), hashlib.sha256(pdf).hexdigest()


def _sab_cabinet_serial_for_set(nameplate_id, documents):
    # Kommissionieretiketten sind Arbeitsblätter, keine Seriennummernnachweise.
    # Neue Blätter dürfen bereits nummerierte Dokumentensätze nicht entwerten.
    expected = ({kind for kind, _label in PRODUCTION_DOCUMENT_TYPES} | {'shipping_sheet', 'folder_label'}) - {'commissioning'}
    documents = [doc for doc in documents if doc.document_type != 'commissioning']
    serial = 'SAB-P-%09d' % nameplate_id
    existing = [doc.sab_cabinet_serial for doc in documents]
    if existing and all(value == serial for value in existing):
        return serial, False
    if any(existing):
        raise ValidationError(_('Widersprüchliche Seriennummern – bitte Zuordnung prüfen.'))
    if len(documents) != len(expected) or {doc.document_type for doc in documents} != expected:
        raise ValidationError(_('Bitte zuerst den vollständigen Dokumentensatz dieses Schranks vorbereiten.'))
    if any(doc.state != 'draft' or doc.sab_print_marked_at or doc.sab_previous_protocol_id for doc in documents):
        raise ValidationError(_('Seriennummern können nur vor Abschluss oder Druckkennzeichnung vergeben werden. Historische Dokumente bleiben unverändert.'))
    return serial, True


class SabProductionDocument(models.Model):
    _name = "sab.production.document"
    _description = "SAB-P Fertigungsdokument"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "project_id, cabinet_bom_id, cabinet_instance_no, document_type, id"

    name = fields.Char(string="Dokument", compute="_compute_name", store=True)
    production_order_id = fields.Many2one(
        "sab.production.order",
        string="Fertigungsauftrag",
        required=True,
        ondelete="cascade",
        index=True,
    )
    order_id = fields.Many2one(
        related="production_order_id.order_id",
        string="Auftrag",
        store=True,
        readonly=True,
    )
    project_id = fields.Many2one(
        related="production_order_id.project_id",
        string="Projekt",
        store=True,
        readonly=True,
    )
    cabinet_bom_id = fields.Many2one(
        "sab.project.bom",
        string="Verteiler",
        required=True,
        ondelete="restrict",
        domain="[('order_id', '=', order_id), ('bom_scope', '=', 'cabinet')]",
        index=True,
    )
    cabinet_line_id = fields.Many2one(
        related="cabinet_bom_id.cabinet_line_id",
        string="Schaltschrankposition",
        store=True,
        readonly=True,
    )
    cabinet_product_id = fields.Many2one(
        "product.product",
        string="Schrankprodukt (Snapshot)",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index=True,
        help="Produkt, aus dessen Schrank-/Typenschild-Stammdaten dieses Dokument vorbereitet wurde.",
    )
    cabinet_instance_no = fields.Integer(
        string="Schrank-Nr.",
        required=True,
        default=1,
        readonly=True,
        index=True,
        help="Laufende Nummer des physischen Schranks innerhalb derselben Schrankposition.",
    )
    cabinet_instance_count = fields.Integer(
        string="Schrankanzahl",
        required=True,
        default=1,
        readonly=True,
    )
    cabinet_instance_label = fields.Char(
        string="Physischer Schrank",
        compute="_compute_cabinet_instance_label",
        store=True,
    )
    document_type = fields.Selection(
        PRODUCTION_DOCUMENT_TYPES,
        string="Dokumentart",
        required=True,
        index=True,
    )
    state = fields.Selection(
        [("draft", "Vorbereitet"), ("completed", "Ausgefüllt"), ("printed", "Gedruckt")],
        string="Status",
        required=True,
        default="draft",
        tracking=True,
        index=True,
    )

    project_reference = fields.Char(string="Auftragsnummer", compute="_compute_prefill", store=True)
    project_name = fields.Char(string="Projektname", compute="_compute_prefill", store=True)
    customer_name = fields.Char(string="Kunde", compute="_compute_prefill", store=True)
    customer_street = fields.Char(string="Straße", compute="_compute_prefill", store=True)
    customer_zip = fields.Char(string="PLZ", compute="_compute_prefill", store=True)
    customer_city = fields.Char(string="Ort", compute="_compute_prefill", store=True)
    responsible_name = fields.Char(string="Bearbeiter", compute="_compute_prefill", store=True)
    delivery_date = fields.Date(string="Liefertermin", compute="_compute_prefill", store=True)
    cabinet_name = fields.Char(string="Verteilung", compute="_compute_prefill", store=True)

    cabinet_width_mm = fields.Float(string="Schrankbreite (mm)", digits=(16, 1))
    type_designation = fields.Char(string="Typenbezeichnung")
    cabinet_type = fields.Char(string="Schranktyp")
    construction_year = fields.Integer(string="Baujahr", default=lambda self: fields.Date.today().year)
    standard_family = fields.Char(string="DIN EN", default="61439")
    standard_part = fields.Char(string="Teil", default="3")
    rated_voltage = fields.Float(string="Bemessungsspannung (V)", default=400.0)
    rated_current = fields.Float(string="Bemessungsstrom (A)", default=100.0)
    frequency = fields.Float(string="Frequenz (Hz)", default=50.0)
    busbar_current = fields.Float(string="Sammelschiene (A)")
    protection_class = fields.Char(string="Schutzklasse", default="2")
    ip_rating = fields.Char(string="IP-Schutzart")

    test_voltage = fields.Float(string="Prüfspannung Vtest (V)")
    insulation_resistance = fields.Float(string="Ergebnis Riso (MOhm)")
    protective_conductor_resistance = fields.Float(string="Ergebnis Rpe (Ohm)")
    inspector_name = fields.Char(string="Prüfer / Kennung")
    inspection_date = fields.Date(string="Prüfdatum")
    next_maintenance_date = fields.Date(string="Nächster vorgeschlagener Wartungstermin")
    note = fields.Text(string="Bemerkung")

    sab_print_marked_at = fields.Datetime(
        string="Zuletzt als gedruckt markiert", readonly=True, copy=False, tracking=True,
        help="Manuelle Druckkennzeichnung, kein Nachweis einer tatsächlichen Druckerausgabe.",
    )

    sab_test_measurement_status = fields.Selection(
        [("recorded", "Messwerte ausdrücklich erfasst"), ("not_applicable", "Nicht anwendbar")],
        string="Messwertstatus", copy=False, tracking=True,
    )
    sab_test_device_reference = fields.Char(string="Prüfgerät / Inventar- oder Seriennummer", copy=False)
    sab_test_measurement_note = fields.Char(string="Begründung Messwerte", copy=False)
    sab_test_1_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.0 Schranktyp bzw. mechanische Schäden", copy=False)
    sab_test_1_0_note = fields.Char(string="Bemerkung 1.0", copy=False)
    sab_test_1_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.1 Verschlusssystem", copy=False)
    sab_test_1_1_note = fields.Char(string="Bemerkung 1.1", copy=False)
    sab_test_1_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.2 Beflanschung bzw. M-Verschraubungen", copy=False)
    sab_test_1_2_note = fields.Char(string="Bemerkung 1.2", copy=False)
    sab_test_1_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.3 Gerätebeschriftungen / Bezeichnungsschilder", copy=False)
    sab_test_1_3_note = fields.Char(string="Bemerkung 1.3", copy=False)
    sab_test_1_4_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.4 Leitungsfarben Hauptstromkreise", copy=False)
    sab_test_1_4_note = fields.Char(string="Bemerkung 1.4", copy=False)
    sab_test_1_5_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.5 Leitungsfarben Steuerstromkreise", copy=False)
    sab_test_1_5_note = fields.Char(string="Bemerkung 1.5", copy=False)
    sab_test_1_6_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.6 PE-Leiter, Leitungsfarben, Führung", copy=False)
    sab_test_1_6_note = fields.Char(string="Bemerkung 1.6", copy=False)
    sab_test_1_7_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.7 Gerätebestückung entspr. Zeichnung / Stückliste", copy=False)
    sab_test_1_7_note = fields.Char(string="Bemerkung 1.7", copy=False)
    sab_test_2_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.0 Betätigungselemente", copy=False)
    sab_test_2_0_note = fields.Char(string="Bemerkung 2.0", copy=False)
    sab_test_2_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.1 Türkupplungen", copy=False)
    sab_test_2_1_note = fields.Char(string="Bemerkung 2.1", copy=False)
    sab_test_2_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.2 Schraubverbindungen/Geräteeinbau (Stichproben)", copy=False)
    sab_test_2_2_note = fields.Char(string="Bemerkung 2.2", copy=False)
    sab_test_2_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.3 Leitungsführung / Befestigung (nicht über Kanten)", copy=False)
    sab_test_2_3_note = fields.Char(string="Bemerkung 2.3", copy=False)
    sab_test_3_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.0 Hauptstromkreise entspr. Stromlaufplan", copy=False)
    sab_test_3_0_note = fields.Char(string="Bemerkung 3.0", copy=False)
    sab_test_3_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.1 Steuerstromkreise entspr. Stromlaufplan", copy=False)
    sab_test_3_1_note = fields.Char(string="Bemerkung 3.1", copy=False)
    sab_test_3_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.2 Ein-/Ausgänge mit PG überprüft (bei SPS-Steuerung)", copy=False)
    sab_test_3_2_note = fields.Char(string="Bemerkung 3.2", copy=False)
    sab_test_3_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.3 Leuchtmelder", copy=False)
    sab_test_3_3_note = fields.Char(string="Bemerkung 3.3", copy=False)
    sab_test_3_4_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.4 Einhaltung der Isolationswiderstände (>200MΩ)", copy=False)
    sab_test_3_4_note = fields.Char(string="Bemerkung 3.4", copy=False)
    sab_test_4_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="4.0 Anordnung der Betätigungselemente", copy=False)
    sab_test_4_0_note = fields.Char(string="Bemerkung 4.0", copy=False)
    sab_test_4_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="4.1 Überprüfung der Gehäuse, Abdeckungen", copy=False)
    sab_test_4_1_note = fields.Char(string="Bemerkung 4.1", copy=False)
    sab_test_4_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="4.2 Überprüfung der Schutzleiterbahnen und deren Verbindungen, insbesondere an leitenden Konstruktionsteilen, Bedienteilen etc.", copy=False)
    sab_test_4_2_note = fields.Char(string="Bemerkung 4.2", copy=False)
    sab_test_4_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="4.3 Überprüfung der Schutzisolierung auf mechanische Beanspruchung", copy=False)
    sab_test_4_3_note = fields.Char(string="Bemerkung 4.3", copy=False)
    sab_test_5_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="5.0 Kabeleinführungen/Dichtungen/Verschlüsse etc.", copy=False)
    sab_test_5_0_note = fields.Char(string="Bemerkung 5.0", copy=False)
    sab_test_6_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="6.0 Anlage gereinigt", copy=False)
    sab_test_6_0_note = fields.Char(string="Bemerkung 6.0", copy=False)
    sab_test_6_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="6.1 Schaltpläne, Bedienungsanleitungen beigefügt", copy=False)
    sab_test_6_1_note = fields.Char(string="Bemerkung 6.1", copy=False)
    sab_test_6_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="6.2 Versandbereitschaft", copy=False)
    sab_test_6_2_note = fields.Char(string="Bemerkung 6.2", copy=False)

    sab_final_1_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.0 Anziehmomente der Schraubverbindungen (Stichproben)", copy=False)
    sab_final_1_0_initials = fields.Char(string="Prüferkürzel 1.0", copy=False)
    sab_final_1_0_note = fields.Char(string="Endprüfung – Bemerkung 1.0", copy=False)
    sab_final_1_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.1 Hochstrom-Verbindungen gekennzeichnet", copy=False)
    sab_final_1_1_initials = fields.Char(string="Prüferkürzel 1.1", copy=False)
    sab_final_1_1_note = fields.Char(string="Endprüfung – Bemerkung 1.1", copy=False)
    sab_final_1_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.2 Sicherungseinsätze eingebaut", copy=False)
    sab_final_1_2_initials = fields.Char(string="Prüferkürzel 1.2", copy=False)
    sab_final_1_2_note = fields.Char(string="Endprüfung – Bemerkung 1.2", copy=False)
    sab_final_1_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.3 Schaltplantasche eingebaut", copy=False)
    sab_final_1_3_initials = fields.Char(string="Prüferkürzel 1.3", copy=False)
    sab_final_1_3_note = fields.Char(string="Endprüfung – Bemerkung 1.3", copy=False)
    sab_final_1_4_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.4 Abdeckungen komplett eingebaut", copy=False)
    sab_final_1_4_initials = fields.Char(string="Prüferkürzel 1.4", copy=False)
    sab_final_1_4_note = fields.Char(string="Endprüfung – Bemerkung 1.4", copy=False)
    sab_final_1_5_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.5 Kennzeichnung aller Geräte", copy=False)
    sab_final_1_5_initials = fields.Char(string="Prüferkürzel 1.5", copy=False)
    sab_final_1_5_note = fields.Char(string="Endprüfung – Bemerkung 1.5", copy=False)
    sab_final_1_6_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.6 Transporttrennung nach Vorgabe", copy=False)
    sab_final_1_6_initials = fields.Char(string="Prüferkürzel 1.6", copy=False)
    sab_final_1_6_note = fields.Char(string="Endprüfung – Bemerkung 1.6", copy=False)
    sab_final_1_7_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.7 Schutzklasse SK I/II nach Vorgabe", copy=False)
    sab_final_1_7_initials = fields.Char(string="Prüferkürzel 1.7", copy=False)
    sab_final_1_7_note = fields.Char(string="Endprüfung – Bemerkung 1.7", copy=False)
    sab_final_1_8_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="1.8 Schutzart IPxx nach Vorgabe", copy=False)
    sab_final_1_8_initials = fields.Char(string="Prüferkürzel 1.8", copy=False)
    sab_final_1_8_note = fields.Char(string="Endprüfung – Bemerkung 1.8", copy=False)
    sab_final_2_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.1 Türerden eingebaut", copy=False)
    sab_final_2_1_initials = fields.Char(string="Prüferkürzel 2.1", copy=False)
    sab_final_2_1_note = fields.Char(string="Endprüfung – Bemerkung 2.1", copy=False)
    sab_final_2_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.2 Grundparametrierung der Messgeräte", copy=False)
    sab_final_2_2_initials = fields.Char(string="Prüferkürzel 2.2", copy=False)
    sab_final_2_2_note = fields.Char(string="Endprüfung – Bemerkung 2.2", copy=False)
    sab_final_2_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="2.3 Anlage geprüft (siehe Prüfprotokoll)", copy=False)
    sab_final_2_3_initials = fields.Char(string="Prüferkürzel 2.3", copy=False)
    sab_final_2_3_note = fields.Char(string="Endprüfung – Bemerkung 2.3", copy=False)
    sab_final_3_0_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.0 Schrankbeschriftung", copy=False)
    sab_final_3_0_initials = fields.Char(string="Prüferkürzel 3.0", copy=False)
    sab_final_3_0_note = fields.Char(string="Endprüfung – Bemerkung 3.0", copy=False)
    sab_final_3_1_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.1 Prüfaufkleber angebracht", copy=False)
    sab_final_3_1_initials = fields.Char(string="Prüferkürzel 3.1", copy=False)
    sab_final_3_1_note = fields.Char(string="Endprüfung – Bemerkung 3.1", copy=False)
    sab_final_3_2_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.2 Schaltschrank fotografiert", copy=False)
    sab_final_3_2_initials = fields.Char(string="Prüferkürzel 3.2", copy=False)
    sab_final_3_2_note = fields.Char(string="Endprüfung – Bemerkung 3.2", copy=False)
    sab_final_3_3_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.3 Änderungen im Schaltplan eingetragen", copy=False)
    sab_final_3_3_initials = fields.Char(string="Prüferkürzel 3.3", copy=False)
    sab_final_3_3_note = fields.Char(string="Endprüfung – Bemerkung 3.3", copy=False)
    sab_final_3_4_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.4 Schaltplan zur Revision ins technische Büro gegeben", copy=False)
    sab_final_3_4_initials = fields.Char(string="Prüferkürzel 3.4", copy=False)
    sab_final_3_4_note = fields.Char(string="Endprüfung – Bemerkung 3.4", copy=False)
    sab_final_3_5_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.5 Fehlende Komponenten gemeldet bzw. nachbestellt", copy=False)
    sab_final_3_5_initials = fields.Char(string="Prüferkürzel 3.5", copy=False)
    sab_final_3_5_note = fields.Char(string="Endprüfung – Bemerkung 3.5", copy=False)
    sab_final_3_6_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.6 Dokumentation vollständig beigefügt", copy=False)
    sab_final_3_6_initials = fields.Char(string="Prüferkürzel 3.6", copy=False)
    sab_final_3_6_note = fields.Char(string="Endprüfung – Bemerkung 3.6", copy=False)
    sab_final_3_7_result = fields.Selection(PRODUCTION_TEST_RESULTS, string="3.7 Beipack vollständig zusammengestellt und im Schrank deponiert", copy=False)
    sab_final_3_7_initials = fields.Char(string="Prüferkürzel 3.7", copy=False)
    sab_final_3_7_note = fields.Char(string="Endprüfung – Bemerkung 3.7", copy=False)

    sab_cabinet_serial = fields.Char(
        string="Seriennummer des physischen Schranks", readonly=True, copy=False, index=True,
        help="Einmalige Nummer aus dem Typenschild-Datensatz; keine automatische Vergabe für historische Unterlagen.",
    )

    sab_protocol_revision = fields.Integer(string="Prüfstand", default=1, required=True, readonly=True, copy=False)
    sab_previous_protocol_id = fields.Many2one(
        "sab.production.document", string="Vorheriges Prüfprotokoll", readonly=True,
        copy=False, ondelete="restrict", index=True,
    )
    sab_protocol_header_snapshot = fields.Json(readonly=True, copy=False)
    sab_protocol_completed_at = fields.Datetime(string="Abgeschlossen am", readonly=True, copy=False)
    sab_protocol_completed_by_id = fields.Many2one(
        "res.users", string="Abgeschlossen durch", readonly=True, copy=False, ondelete="restrict",
    )

    sab_protocol_archive_pdf = fields.Binary(
        string="Archiviertes Prüfprotokoll (PDF)", readonly=True, copy=False, attachment=False,
    )
    sab_protocol_archive_filename = fields.Char(readonly=True, copy=False)
    sab_protocol_archive_sha256 = fields.Char(string="SHA-256", readonly=True, copy=False)
    sab_protocol_archived_at = fields.Datetime(string="Archiviert am", readonly=True, copy=False)
    sab_protocol_archived_by_id = fields.Many2one(
        "res.users", string="Archiviert durch", readonly=True, copy=False, ondelete="restrict",
    )

    sab_conformity_review_history = fields.Json(readonly=True, copy=False, default=list)
    sab_conformity_review_status = fields.Char(
        string="Interne Nachweisfreigabe", compute="_compute_sab_conformity_review",
    )
    sab_conformity_review_summary = fields.Text(
        string="Freigabehistorie (Fertigung / Endkontrolle)", compute="_compute_sab_conformity_review",
    )
    sab_conformity_review_production_id = fields.Many2one(
        "sab.production.document", string="Zuletzt bestätigte Fertigungsprüfung", compute="_compute_sab_conformity_review",
    )
    sab_conformity_review_final_id = fields.Many2one(
        "sab.production.document", string="Zuletzt bestätigte Endkontrolle", compute="_compute_sab_conformity_review",
    )

    _document_per_cabinet = models.Constraint(
        "UNIQUE(production_order_id, cabinet_bom_id, cabinet_instance_no, document_type, sab_protocol_revision)",
        "Diese Dokumentart existiert für diesen physischen Schrank bereits.",
    )

    @api.depends("cabinet_name", "cabinet_instance_no", "cabinet_instance_count")
    def _compute_cabinet_instance_label(self):
        for record in self:
            base = record.cabinet_name or record.cabinet_bom_id.name or _("Schrank")
            if (record.cabinet_instance_count or 1) > 1:
                record.cabinet_instance_label = "%s – %s/%s" % (
                    base,
                    record.cabinet_instance_no,
                    record.cabinet_instance_count,
                )
            else:
                record.cabinet_instance_label = base

    @api.depends(
        "document_type",
        "sab_protocol_revision",
        "project_reference",
        "cabinet_name",
        "cabinet_instance_no",
        "cabinet_instance_count",
    )
    def _compute_name(self):
        labels = dict(PRODUCTION_DOCUMENT_TYPES)
        for record in self:
            parts = [labels.get(record.document_type, _("Fertigungsdokument"))]
            if record.project_reference:
                parts.append(record.project_reference)
            if record.cabinet_name:
                cabinet_label = record.cabinet_name
                if (record.cabinet_instance_count or 1) > 1:
                    cabinet_label = "%s %s/%s" % (
                        cabinet_label,
                        record.cabinet_instance_no,
                        record.cabinet_instance_count,
                    )
                parts.append(cabinet_label)
            if record.document_type in PROTOCOL_TYPES:
                parts.append(_("Prüfstand %s") % record.sab_protocol_revision)
            record.name = " – ".join(parts)

    @api.depends(
        "sab_protocol_header_snapshot",
        "production_order_id.order_id",
        "production_order_id.project_id",
        "production_order_id.responsible_user_id",
        "production_order_id.responsible_user_id.name",
        "production_order_id.delivery_date",
        "production_order_id.order_id.sab_offer_reference",
        "production_order_id.order_id.name",
        "production_order_id.order_id.partner_id.name",
        "production_order_id.order_id.partner_id.street",
        "production_order_id.order_id.partner_id.zip",
        "production_order_id.order_id.partner_id.city",
        "production_order_id.project_id.sab_project_reference",
        "production_order_id.project_id.name",
        "cabinet_bom_id.name",
        "cabinet_bom_id.cabinet_line_id.description",
    )
    def _compute_prefill(self):
        for record in self:
            if record.sab_protocol_header_snapshot:
                for field_name in PROTOCOL_HEADER_FIELDS:
                    record[field_name] = record.sab_protocol_header_snapshot.get(field_name) or False
                continue
            order = record.order_id
            project = record.project_id
            customer = order.partner_id if order else False
            reference = (
                (order.sab_offer_reference if order else False)
                or (project.sab_project_reference if project else False)
                or (order.name if order else False)
            )
            record.project_reference = reference or False
            record.project_name = project.name if project else False
            record.customer_name = customer.name if customer else False
            record.customer_street = customer.street if customer else False
            record.customer_zip = customer.zip if customer else False
            record.customer_city = customer.city if customer else False
            record.responsible_name = (
                record.production_order_id.responsible_user_id.name
                if record.production_order_id.responsible_user_id
                else False
            )
            record.delivery_date = record.production_order_id.delivery_date
            record.cabinet_name = (
                record.cabinet_bom_id.cabinet_line_id.description
                if record.cabinet_bom_id.cabinet_line_id
                else record.cabinet_bom_id.name
            )

    @api.constrains("cabinet_bom_id", "production_order_id")
    def _check_same_order(self):
        for record in self:
            production = record.production_order_id
            if (record.cabinet_bom_id.order_id != production.order_id
                    or (production.bom_id.bom_scope == "cabinet"
                        and record.cabinet_bom_id != production.bom_id)):
                raise ValidationError(
                    _("Der ausgewählte Verteiler gehört nicht zum Fertigungsauftrag.")
                )

    @api.constrains("cabinet_instance_no", "cabinet_instance_count")
    def _check_cabinet_instance(self):
        for record in self:
            if record.cabinet_instance_count < 1:
                raise ValidationError(_("Die Schrankanzahl muss mindestens 1 sein."))
            if not 1 <= record.cabinet_instance_no <= record.cabinet_instance_count:
                raise ValidationError(
                    _("Die laufende Schranknummer muss zwischen 1 und der Schrankanzahl liegen.")
                )

    @api.constrains(
        "state", "document_type", "inspector_name", "inspection_date",
        "sab_test_measurement_status", "sab_test_device_reference", "sab_test_measurement_note",
        "test_voltage", "insulation_resistance", "protective_conductor_resistance",
        *PRODUCTION_TEST_INPUT_FIELDS,
    )
    def _sab_check_production_test_completion(self):
        for record in self:
            if record.document_type != "production_test" or record.state != "completed":
                continue
            if not (record.inspector_name or "").strip() or not record.inspection_date:
                raise ValidationError(_("Prüfer und Prüfdatum müssen angegeben werden."))
            if record.inspection_date > fields.Date.context_today(record):
                raise ValidationError(_("Das Prüfdatum darf nicht in der Zukunft liegen."))
            for code in PRODUCTION_TEST_CHECK_CODES:
                result = getattr(record, "sab_test_%s_result" % code)
                note = (getattr(record, "sab_test_%s_note" % code) or "").strip()
                if result not in ("iO", "niO", "nr"):
                    raise ValidationError(_("Prüfposition %s ist noch nicht bewertet.") % code.replace("_", "."))
                if result in ("niO", "nr") and not note:
                    raise ValidationError(_("Prüfposition %s benötigt eine Begründung.") % code.replace("_", "."))
            if record.sab_test_measurement_status == "recorded":
                if not (record.sab_test_device_reference or "").strip():
                    raise ValidationError(_("Das verwendete Prüfgerät muss angegeben werden."))
                if (not all(math.isfinite(value) for value in (record.test_voltage, record.insulation_resistance, record.protective_conductor_resistance))
                        or record.test_voltage <= 0 or record.insulation_resistance < 0 or record.protective_conductor_resistance < 0):
                    raise ValidationError(_("Die erfassten Messwerte sind ungültig."))
            elif record.sab_test_measurement_status == "not_applicable":
                if not (record.sab_test_measurement_note or "").strip():
                    raise ValidationError(_("Bitte begründen, warum die Messwerte nicht anwendbar sind."))
            else:
                raise ValidationError(_("Messwerte ausdrücklich bestätigen oder Nichtanwendbarkeit begründen."))

    @api.constrains("state", "document_type", "inspector_name", "inspection_date", *FINAL_INSPECTION_INPUT_FIELDS)
    def _sab_check_final_inspection_completion(self):
        for record in self:
            if record.document_type != "final_inspection" or record.state != "completed":
                continue
            if not (record.inspector_name or "").strip() or not record.inspection_date:
                raise ValidationError(_("Prüfer und Prüfdatum müssen angegeben werden."))
            if record.inspection_date > fields.Date.context_today(record):
                raise ValidationError(_("Das Prüfdatum darf nicht in der Zukunft liegen."))
            for code in FINAL_INSPECTION_CHECK_CODES:
                result = getattr(record, "sab_final_%s_result" % code)
                initials = (getattr(record, "sab_final_%s_initials" % code) or "").strip()
                note = (getattr(record, "sab_final_%s_note" % code) or "").strip()
                label = code.replace("_", ".")
                if result not in ("iO", "niO", "nr"):
                    raise ValidationError(_("Endkontrolle %s ist noch nicht bewertet.") % label)
                if not initials:
                    raise ValidationError(_("Endkontrolle %s benötigt ein Prüferkürzel.") % label)
                if result in ("niO", "nr") and not note:
                    raise ValidationError(_("Endkontrolle %s benötigt eine Begründung.") % label)

    def _sab_conformity_protocol_evidence(self):
        """Read only the newest visible proof for this exact physical cabinet.

        A completed protocol is evidence of recorded results, not a declaration
        of conformity. Never fall back to an older passing revision.
        """
        self.ensure_one()
        self.check_access("read")
        if self.document_type != "conformity":
            raise ValidationError(_("Prüfnachweise gehören zur Konformitätsvorlage."))
        evidence = {}
        for kind, prefix, codes in (
            ("production_test", "sab_test", PRODUCTION_TEST_CHECK_CODES),
            ("final_inspection", "sab_final", FINAL_INSPECTION_CHECK_CODES),
        ):
            item = {"summary": _("Kein sichtbarer Prüfstand"), "checks": {},
                    "inspector": "", "date": ""}
            evidence[kind] = item
            records = self.search([
                ("production_order_id", "=", self.production_order_id.id),
                ("cabinet_bom_id", "=", self.cabinet_bom_id.id),
                ("cabinet_instance_no", "=", self.cabinet_instance_no),
                ("document_type", "=", kind),
            ], order="sab_protocol_revision desc, id desc", limit=2)
            if not records:
                continue
            record = records[0]
            record.check_access("read")
            label = _("Prüfstand %s") % record.sab_protocol_revision
            if len(records) > 1 and records[1].sab_protocol_revision == record.sab_protocol_revision:
                item["summary"] = label + ": " + _("mehrdeutige Zuordnung")
                continue
            if record.state != "completed":
                item["summary"] = label + ": " + _("nicht abgeschlossen")
                continue
            if record.sab_cabinet_serial != self.sab_cabinet_serial:
                item["summary"] = label + ": " + _("Seriennummer abweichend – prüfen")
                continue
            snapshot = record.sab_protocol_header_snapshot
            if not snapshot or not record.sab_protocol_completed_at:
                item["summary"] = label + ": " + _("historisch, ohne Abschlussnachweis")
                continue
            identity_fields = ("project_reference", "project_name", "customer_name", "cabinet_name")
            if any(name not in snapshot or (snapshot[name] or False) != (self[name] or False)
                   for name in identity_fields):
                item["summary"] = label + ": " + _("Dokumentkopf abweichend – prüfen")
                continue
            checks = {
                code: {"result": record["%s_%s_result" % (prefix, code)] or "",
                       "note": record["%s_%s_note" % (prefix, code)] or ""}
                for code in codes
            }
            item.update(checks=checks, record_id=record.id, inspector=record.inspector_name or "",
                        date=fields.Date.to_string(record.inspection_date) if record.inspection_date else "")
            item["summary"] = label + ": " + (_("abgeschlossen, niO vorhanden")
                if any(check["result"] == "niO" for check in checks.values())
                else _("abgeschlossen – Ergebnisse siehe Prüfprotokoll"))
        return evidence

    def _sab_conformity_review_basis(self):
        self.ensure_one()
        self.check_access("read")
        if self.document_type != "conformity" or not self.sab_cabinet_serial:
            raise ValidationError(_("Konformitätsvorlage und vergebene Seriennummer erforderlich."))
        production = self.production_order_id
        production.check_access("read")
        if (self.cabinet_bom_id not in production._sab_document_cabinets()
                or not 1 <= self.cabinet_instance_no <= production._sab_physical_cabinet_count(self.cabinet_bom_id)):
            raise ValidationError(_("Der physische Schrank gehört nicht zum aktuellen Fertigungsumfang."))
        evidence = self._sab_conformity_protocol_evidence()
        header = {name: self[name] or False for name in ("project_reference", "project_name", "customer_name", "cabinet_name")}
        technical = {name: self[name] or False for name in CONFORMITY_TECHNICAL_FIELDS}
        technical["cabinet_product_id"] = self.cabinet_product_id.id or False
        proofs = {}
        for kind, codes in (("production_test", PRODUCTION_TEST_CHECK_CODES),
                            ("final_inspection", FINAL_INSPECTION_CHECK_CODES)):
            item = evidence[kind]
            _sab_require_positive_protocol_checks(item["checks"], codes)
            record = self.browse(item["record_id"])
            record.check_access("read")
            record._sab_check_production_test_completion()
            record._sab_check_final_inspection_completion()
            if not (record.sab_protocol_completed_by_id and record.sab_protocol_archive_sha256
                    and record.sab_protocol_archived_at and record.sab_protocol_archived_by_id
                    and record.sab_protocol_archive_filename):
                raise ValidationError(_("Beide aktuellen Prüfprotokolle müssen zuerst als Abschluss-PDF archiviert werden."))
            if (record.cabinet_product_id.id or False) != technical["cabinet_product_id"] or any(
                    (record[name] or False) != technical[name] for name in CONFORMITY_TECHNICAL_FIELDS):
                raise ValidationError(_("Technische Schrankdaten der Prüfprotokolle und Konformitätsvorlage stimmen nicht überein."))
            proofs[kind] = {"id": record.id, "revision": record.sab_protocol_revision,
                            "sha256": record.sab_protocol_archive_sha256}
        return {"serial": self.sab_cabinet_serial, "production_id": production.id,
                "cabinet_bom_id": self.cabinet_bom_id.id, "instance": self.cabinet_instance_no,
                "header": header, "technical": technical, "proofs": proofs}

    @api.depends("sab_conformity_review_history", "sab_cabinet_serial", "document_type",
                 "project_reference", "project_name", "customer_name", "cabinet_name", "cabinet_product_id",
                 "production_order_id.document_ids", "production_order_id.document_ids.state",
                 "production_order_id.document_ids.sab_protocol_revision",
                 "production_order_id.document_ids.sab_protocol_archive_sha256",
                 "production_order_id.document_ids.sab_protocol_archived_at", *CONFORMITY_TECHNICAL_FIELDS)
    def _compute_sab_conformity_review(self):
        for record in self:
            record.sab_conformity_review_status = False
            record.sab_conformity_review_summary = False
            record.sab_conformity_review_production_id = False
            record.sab_conformity_review_final_id = False
            if record.document_type != "conformity":
                continue
            history = record.sab_conformity_review_history or []
            if not history:
                record.sab_conformity_review_status = _("Noch nicht intern freigegeben")
                continue
            last = history[-1]
            record.sab_conformity_review_status = _("Historische Freigabe – erneut prüfen")
            try:
                basis = record._sab_conformity_review_basis()
                if basis == last["basis"]:
                    record.sab_conformity_review_status = _("Aktuelle Prüfnachweise intern freigegeben")
            except (ValidationError, AccessError):
                pass
            record.sab_conformity_review_summary = "\n".join(
                "%s – %s – R%s / R%s" % (entry["reviewed_at"], entry["reviewed_by"],
                    entry["basis"]["proofs"]["production_test"]["revision"],
                    entry["basis"]["proofs"]["final_inspection"]["revision"])
                for entry in reversed(history))
            for field, kind in (("sab_conformity_review_production_id", "production_test"),
                                ("sab_conformity_review_final_id", "final_inspection")):
                proof = record.browse(last["basis"]["proofs"][kind]["id"]).exists()
                if proof and proof.has_access("read"):
                    record[field] = proof

    def action_sab_review_conformity_evidence(self):
        """Explicit internal review, not a signed declaration or delivery release."""
        self.ensure_one()
        if not self.env.user.has_group("sab_project.group_sab_conformity_review"):
            raise AccessError(_("Für die interne Nachweisfreigabe fehlt die besondere Berechtigung."))
        self.check_access("write")
        if self.document_type != "conformity":
            raise ValidationError(_("Nur die Konformitätsvorlage kann intern geprüft werden."))
        domain = [("production_order_id", "=", self.production_order_id.id),
                  ("cabinet_bom_id", "=", self.cabinet_bom_id.id),
                  ("cabinet_instance_no", "=", self.cabinet_instance_no),
                  ("document_type", "in", ("conformity",) + PROTOCOL_TYPES)]
        documents = self.search(domain)
        documents._sab_lock_protocol_rows()
        if self not in documents or set(self.search(domain).ids) != set(documents.ids):
            raise ValidationError(_("Prüfstandzuordnung geändert. Bitte erneut öffnen."))
        basis = self._sab_conformity_review_basis()
        for proof in basis["proofs"].values():
            record = self.browse(proof["id"]).with_context(bin_size=False, bin_size_sab_protocol_archive_pdf=False)
            if not record.sab_protocol_archive_pdf:
                raise ValidationError(_("Archivdatei fehlt. Keine Nachweisfreigabe möglich."))
            record.action_archive_protocol_pdf()  # existing archive verification, no rendering
        history = self.sab_conformity_review_history or []
        if not history or history[-1]["basis"] != basis:
            entry = {"basis": basis, "reviewed_at": fields.Datetime.to_string(fields.Datetime.now()),
                     "reviewed_by_id": self.env.user.id, "reviewed_by": self.env.user.display_name}
            super(SabProductionDocument, self).write({"sab_conformity_review_history": history + [entry]})
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_assign_cabinet_serial(self):
        """Assign only an explicitly selected, complete and still unprinted physical set."""
        self.ensure_one()
        self.check_access("write")
        if self.document_type != "nameplate":
            raise ValidationError(_("Seriennummern werden am Typenschild vergeben."))
        domain = [
            ("production_order_id", "=", self.production_order_id.id),
            ("cabinet_bom_id", "=", self.cabinet_bom_id.id),
            ("cabinet_instance_no", "=", self.cabinet_instance_no),
            ("document_type", "!=", "commissioning"),
        ]
        documents = self.search(domain)
        documents._sab_lock_protocol_rows()
        if self not in documents or set(self.search(domain).ids) != set(documents.ids) or self.document_type != "nameplate":
            raise ValidationError(_("Dokumentenzuordnung wurde geändert. Bitte neu öffnen."))
        production = self.production_order_id
        production.check_access("read")
        if (self.cabinet_bom_id not in production._sab_document_cabinets()
                or not 1 <= self.cabinet_instance_no <= production._sab_physical_cabinet_count(self.cabinet_bom_id)):
            raise ValidationError(_("Der physische Schrank gehört nicht zum aktuellen Fertigungsumfang."))
        if any(doc.production_order_id != production or doc.cabinet_bom_id != self.cabinet_bom_id
               or doc.cabinet_instance_no != self.cabinet_instance_no for doc in documents):
            raise ValidationError(_("Dokumentenzuordnung wurde geändert. Bitte neu öffnen."))
        serial, assign = _sab_cabinet_serial_for_set(self.id, documents)
        if assign:
            super(SabProductionDocument, documents).write({"sab_cabinet_serial": serial})
        return True

    def _sab_render_protocol_archive_pdf(self):
        self.ensure_one()
        report_id = {
            "production_test": "action_report_sab_production_test_studio",
            "final_inspection": "action_report_sab_final_inspection_studio",
        }[self.document_type]
        report = self.env.ref("sab_project." + report_id).with_context(
            lang="en_US", active_model=self._name, active_id=self.id,
            active_ids=self.ids, sab_multi_production_print=False,
            force_report_rendering=True,
        )
        return report._render_qweb_pdf(report.report_name, res_ids=self.ids)

    def action_archive_protocol_pdf(self):
        """Store the actual rendered bytes once; never silently replace a PDF."""
        self.ensure_one()
        self._sab_lock_protocol_rows()
        if (self.document_type not in PROTOCOL_TYPES or self.state != "completed"
                or not self.sab_protocol_header_snapshot or not self.sab_protocol_completed_at
                or not self.sab_protocol_completed_by_id):
            raise ValidationError(_("Nur abgeschlossene Prüfstände mit Abschlussnachweis können archiviert werden."))
        archive = self.with_context(bin_size=False, bin_size_sab_protocol_archive_pdf=False)
        if archive.sab_protocol_archive_pdf or self.sab_protocol_archive_sha256 or self.sab_protocol_archived_at:
            if not (archive.sab_protocol_archive_pdf and self.sab_protocol_archive_sha256
                    and self.sab_protocol_archived_at and self.sab_protocol_archived_by_id
                    and self.sab_protocol_archive_filename):
                raise ValidationError(_("Unvollständiges PDF-Archiv. Bitte die Zuordnung prüfen."))
            pdf = base64.b64decode(archive.sab_protocol_archive_pdf, validate=True)
            _encoded, digest = _sab_protocol_archive_payload(pdf, "pdf")
            if digest != self.sab_protocol_archive_sha256:
                raise ValidationError(_("Die archivierte PDF-Datei stimmt nicht mit ihrer Prüfsumme überein."))
            return True
        self._sab_check_production_test_completion()
        self._sab_check_final_inspection_completion()
        pdf, output_type = self._sab_render_protocol_archive_pdf()
        encoded, digest = _sab_protocol_archive_payload(pdf, output_type)
        filename = "%s_%s_%s_R%s.pdf" % (
            self.document_type, self.sab_cabinet_serial or "Dokument", self.id,
            self.sab_protocol_revision,
        )
        super(SabProductionDocument, self).write({
            "sab_protocol_archive_pdf": encoded,
            "sab_protocol_archive_sha256": digest,
            "sab_protocol_archive_filename": filename,
            "sab_protocol_archived_at": fields.Datetime.now(),
            "sab_protocol_archived_by_id": self.env.user.id,
        })
        return True

    def action_mark_completed(self):
        self.write({"state": "completed"})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        clean = []
        for vals in vals_list:
            if PROTOCOL_SYSTEM_FIELDS.intersection(vals):
                raise ValidationError(_("Prüfstand und Abschlussdaten werden ausschließlich vom System vergeben."))
            clean.append(dict(vals, sab_protocol_revision=1, sab_previous_protocol_id=False,
                              sab_protocol_header_snapshot=False, sab_protocol_completed_at=False,
                              sab_protocol_completed_by_id=False, sab_cabinet_serial=False,
                              sab_protocol_archive_pdf=False, sab_protocol_archive_sha256=False,
                              sab_protocol_archive_filename=False, sab_protocol_archived_at=False,
                              sab_protocol_archived_by_id=False, sab_conformity_review_history=[]))
        records = super().create(clean)
        records.filtered(lambda d: d.document_type in PROTOCOL_TYPES and d.state == "completed")._sab_capture_protocol_header()
        return records

    def _sab_lock_protocol_rows(self):
        if not self:
            return
        self.check_access("write")
        self.flush_recordset()
        self.env.cr.execute(
            "SELECT id FROM sab_production_document WHERE id IN %s ORDER BY id FOR UPDATE",
            [tuple(self.ids)],
        )
        self.invalidate_recordset()

    def _sab_capture_protocol_header(self):
        for record in self:
            if record.sab_protocol_header_snapshot:
                continue
            record._sab_check_production_test_completion()
            record._sab_check_final_inspection_completion()
            snapshot = {name: record[name] or False for name in PROTOCOL_HEADER_FIELDS}
            if snapshot["delivery_date"]:
                snapshot["delivery_date"] = fields.Date.to_string(snapshot["delivery_date"])
            super(SabProductionDocument, record).write({
                "sab_protocol_header_snapshot": snapshot,
                "sab_protocol_completed_at": fields.Datetime.now(),
                "sab_protocol_completed_by_id": self.env.user.id,
            })

    def write(self, vals):
        if PROTOCOL_SYSTEM_FIELDS.intersection(vals):
            raise ValidationError(_("Prüfstand und Abschlussdaten dürfen nicht direkt geändert werden."))
        if PROTOCOL_EVIDENCE_FIELDS.intersection(vals):
            self._sab_lock_protocol_rows()
            identity = {"production_order_id", "cabinet_bom_id", "cabinet_instance_no",
                        "cabinet_instance_count", "document_type"}
            if identity.intersection(vals) and self.filtered(lambda d: d.sab_previous_protocol_id or d.sab_cabinet_serial):
                raise ValidationError(_("Die Schrankzuordnung einer Wiederholungsprüfung oder eines nummerierten Dokuments ist unveränderlich."))
            completed = self.filtered(lambda d: d.document_type in PROTOCOL_TYPES and d.state == "completed")
            if completed:
                raise ValidationError(_("Ausgefüllte Prüfprotokolle sind gesperrt. Bitte eine Wiederholungsprüfung anlegen."))
            result = super().write(vals)
            self.filtered(lambda d: d.document_type in PROTOCOL_TYPES and d.state == "completed")._sab_capture_protocol_header()
            return result
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _sab_prevent_completed_protocol_deletion(self):
        self._sab_lock_protocol_rows()
        if self.filtered(lambda d: d.sab_cabinet_serial or d.sab_previous_protocol_id or (d.document_type in PROTOCOL_TYPES and d.state == "completed")):
            raise ValidationError(_("Nummerierte Dokumente, Wiederholungsprüfungen und ausgefüllte Prüfprotokolle dürfen nicht gelöscht werden."))

    def action_start_reinspection(self):
        self.ensure_one()
        self._sab_lock_protocol_rows()
        if self.document_type not in PROTOCOL_TYPES or self.state != "completed":
            raise ValidationError(_("Nur ein ausgefülltes Prüfprotokoll kann erneut geprüft werden."))
        successor = self.search([("sab_previous_protocol_id", "=", self.id)], limit=2)
        if len(successor) > 1:
            raise ValidationError(_("Mehrdeutige Prüfstandkette. Bitte Zuordnung prüfen."))
        if not successor:
            production = self.production_order_id
            production.check_access("read")
            if (self.cabinet_bom_id not in production._sab_document_cabinets()
                    or self.cabinet_instance_no > production._sab_physical_cabinet_count(self.cabinet_bom_id)):
                raise ValidationError(_("Der physische Schrank gehört nicht mehr zum aktuellen Fertigungsumfang."))
            vals = {
                **production._sab_cabinet_product_snapshot_values(self.cabinet_bom_id),
                "production_order_id": production.id,
                "cabinet_bom_id": self.cabinet_bom_id.id,
                "cabinet_instance_no": self.cabinet_instance_no,
                "cabinet_instance_count": production._sab_physical_cabinet_count(self.cabinet_bom_id),
                "document_type": self.document_type,
                "state": "draft",
                "sab_protocol_revision": self.sab_protocol_revision + 1,
                "sab_previous_protocol_id": self.id,
                "sab_cabinet_serial": self.sab_cabinet_serial or False,
                "sab_protocol_header_snapshot": False,
                "sab_protocol_completed_at": False,
                "sab_protocol_completed_by_id": False,
                "inspector_name": False,
                "inspection_date": False,
                "sab_test_measurement_status": False,
                "sab_test_device_reference": False,
                "sab_test_measurement_note": False,
                "test_voltage": 0.0,
                "insulation_resistance": 0.0,
                "protective_conductor_resistance": 0.0,
                "sab_print_marked_at": False,
                **{name: False for name in PRODUCTION_TEST_INPUT_FIELDS + FINAL_INSPECTION_INPUT_FIELDS},
            }
            context = {key: value for key, value in self.env.context.items() if not key.startswith("default_")}
            successor = super(SabProductionDocument, self.with_context(context)).create([vals])
        successor.check_access("read")
        return {
            "type": "ir.actions.act_window", "name": _("Wiederholungsprüfung"),
            "res_model": self._name, "res_id": successor.id,
            "view_mode": "form", "target": "current",
        }

    def action_mark_printed(self):
        protocols = self.filtered(lambda d: d.document_type in ('production_test', 'final_inspection'))
        if protocols:
            protocols.write({'sab_print_marked_at': fields.Datetime.now()})
        other = self - protocols
        if other:
            other.write({'state': 'printed'})
        return True


class SabProductionOrderDocuments(models.Model):
    _inherit = "sab.production.order"

    document_ids = fields.One2many(
        "sab.production.document",
        "production_order_id",
        string="Protokolle & Fertigungsdokumente",
        copy=False,
    )
    document_count = fields.Integer(
        string="Dokumente",
        compute="_compute_document_count",
    )

    @api.ondelete(at_uninstall=False)
    def _sab_prevent_protocol_cascade(self):
        documents = self.mapped("document_ids")
        if documents.filtered(lambda d: d.sab_cabinet_serial or d.sab_previous_protocol_id or (d.document_type in PROTOCOL_TYPES and d.state == "completed")):
            raise ValidationError(_("Fertigungsaufträge mit nummerierten Dokumenten oder Prüfstandhistorie dürfen nicht gelöscht werden."))

    @api.depends("document_ids")
    def _compute_document_count(self):
        for record in self:
            record.document_count = len(record.document_ids)

    def _sab_physical_cabinet_count(self, cabinet_bom):
        quantity = (
            cabinet_bom.cabinet_line_id.quantity
            if cabinet_bom.cabinet_line_id
            else 1.0
        ) or 1.0
        rounded = round(quantity)
        if quantity <= 0 or abs(quantity - rounded) > 1e-9:
            raise ValidationError(
                _(
                    "Die Schrankmenge von '%s' muss für Fertigungsdokumente eine positive ganze Zahl sein."
                )
                % (cabinet_bom.name,)
            )
        return int(rounded)

    def _sab_cabinet_product_snapshot_values(self, cabinet_bom):
        cabinet_line = cabinet_bom.cabinet_line_id
        product = cabinet_line.odoo_product_id if cabinet_line else False
        if not product:
            return {}
        template = product.product_tmpl_id
        if not template.sab_is_cabinet_product:
            raise ValidationError(
                _(
                    "Das an '%s' ausgewählte Produkt '%s' ist nicht als Schrank / Gehäuse gekennzeichnet."
                )
                % (cabinet_bom.name, product.display_name)
            )
        return {
            "cabinet_product_id": product.id,
            "cabinet_width_mm": template.sab_cabinet_width_mm or 0.0,
            "type_designation": template.sab_nameplate_type_designation or False,
            "cabinet_type": template.sab_nameplate_cabinet_type or False,
            "standard_family": template.sab_nameplate_standard_family or "61439",
            "standard_part": template.sab_nameplate_standard_part or "3",
            "rated_voltage": template.sab_nameplate_rated_voltage or 0.0,
            "rated_current": template.sab_nameplate_rated_current or 0.0,
            "frequency": template.sab_nameplate_frequency or 0.0,
            "busbar_current": template.sab_nameplate_busbar_current or 0.0,
            "protection_class": template.sab_nameplate_protection_class or False,
            "ip_rating": template.sab_nameplate_ip_rating or False,
            "note": template.sab_nameplate_notes or False,
        }

    def _sab_document_cabinets(self):
        """Cabinet-first production owns only its own cabinet; legacy total orders keep their scope."""
        self.ensure_one()
        bom = self.bom_id
        if bom.bom_scope == "cabinet":
            bom.check_access("read")
            return bom
        return self.env["sab.project.bom"].search(
            [("order_id", "=", self.order_id.id), ("bom_scope", "=", "cabinet")],
            order="id",
        )

    def action_prepare_production_documents(self):
        Document = self.env["sab.production.document"]
        for production in self:
            cabinet_boms = production._sab_document_cabinets()
            if not cabinet_boms:
                raise ValidationError(
                    _("Für den Auftrag sind keine Verteilerstücklisten vorhanden.")
                )
            existing = {
                (
                    document.cabinet_bom_id.id,
                    document.cabinet_instance_no,
                    document.document_type,
                )
                for document in production.document_ids
            }
            for cabinet_bom in cabinet_boms:
                cabinet_count = production._sab_physical_cabinet_count(cabinet_bom)
                snapshot_values = production._sab_cabinet_product_snapshot_values(cabinet_bom)
                for cabinet_instance_no in range(1, cabinet_count + 1):
                    for document_type, _label in PRODUCTION_DOCUMENT_TYPES:
                        key = (
                            cabinet_bom.id,
                            cabinet_instance_no,
                            document_type,
                        )
                        if key in existing:
                            continue
                        Document.create(
                            {
                                "production_order_id": production.id,
                                "cabinet_bom_id": cabinet_bom.id,
                                "cabinet_instance_no": cabinet_instance_no,
                                "cabinet_instance_count": cabinet_count,
                                "document_type": document_type,
                                **snapshot_values,
                            }
                        )
                        existing.add(key)
        return self.action_view_production_documents()

    def action_view_production_documents(self):
        self.ensure_one()
        action = self.env.ref("sab_project.action_sab_production_documents").read()[0]
        domain = [("production_order_id", "=", self.id)]
        if self.bom_id.bom_scope == "cabinet":
            domain.append(("cabinet_bom_id", "=", self.bom_id.id))
        action.update(
            {
                "name": _("Protokolle & Fertigungsdokumente"),
                "domain": domain,
                "context": {"default_production_order_id": self.id, "create": False,
                            "search_default_group_cabinet": 1},
                "target": "main",
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "sab_open_suite_action",
            "name": _("Protokolle & Fertigungsdokumente"),
            "target": "main",
            "params": {
                "menu_id": self.env.ref(
                    "sab_project.sab_production_document_menu"
                ).id,
                "action": action,
            },
        }
