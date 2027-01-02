"""Offline-only UBL XRechnung test for an already exported synthetic fixture.

Place the official, unmodified KoSIT release files in --tools. The test only
prints verdict, document hash and rule codes. No invoice or report is uploaded.
"""
from argparse import ArgumentParser
import base64
from hashlib import sha256
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile

JAR = 'validator-1.6.3-standalone.jar'
ZIP = 'xrechnung-3.0.2-validator-configuration-2026-08-31.zip'
SHA = {
    JAR: '799e64befca97d4080e03608c80b85dd5a5ecc5f4ae4f35d1116ec2855b9a7c9',
    ZIP: '2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8',
}
REP = '{http://www.xoev.de/de/validator/varl/1}'
SCEN = '{http://www.xoev.de/de/validator/framework/1/scenarios}'
CBC = '{urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2}'
PROFILE = 'urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0'


def accepted(path, document):
    root = ET.parse(path).getroot()
    digest = root.find(REP + 'documentIdentification/' + REP + 'documentHash')
    scenario = root.findtext(REP + 'scenarioMatched/' + SCEN + 'scenario/' + SCEN + 'name')
    steps = {step.get('id'): step.get('valid') for step in root.iter(REP + 'validationStepResult')}
    messages = [(m.get('level'), m.get('code')) for m in root.iter(REP + 'message')]
    print('KoSIT report', root.findtext(REP + 'engine/' + REP + 'name'), scenario,
          'steps', steps, 'rules', messages, 'input SHA-256', sha256(document).hexdigest())
    return (root.tag == REP + 'report' and root.get('valid') == 'true'
            and scenario == 'EN16931 XRechnung (UBL Invoice)'
            and root.find(REP + 'assessment/' + REP + 'accept') is not None
            and root.find(REP + 'assessment/' + REP + 'reject') is None
            and steps == dict.fromkeys(('val-xml', 'val-xsd', 'val-sch.1', 'val-sch.2'), 'true')
            and all(level in ('information', 'warning') for level, _ in messages)
            and digest is not None and digest.findtext(REP + 'hashAlgorithm') == 'SHA-256'
            and digest.findtext(REP + 'hashValue') == base64.b64encode(sha256(document).digest()).decode())


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path)
    parser.add_argument('--tools', type=Path, default=Path(__file__).parent)
    parser.add_argument('--expected-sha256', required=True, help='Digest logged by the Odoo seed test')
    args = parser.parse_args()
    tools = args.tools.resolve()
    for name, expected in SHA.items():
        if sha256((tools / name).read_bytes()).hexdigest() != expected:
            raise SystemExit('Unexpected KoSIT package: ' + name)
    if args.fixture.is_symlink() or not args.fixture.is_file():
        raise SystemExit('Missing synthetic XML')
    document = args.fixture.read_bytes()
    if sha256(document).hexdigest() != args.expected_sha256:
        raise SystemExit('XML differs from the native Odoo attachment')
    if not document.startswith(b'<') or b'<!DOCTYPE' in document.upper() or b'<!ENTITY' in document.upper():
        raise SystemExit('Expected plain UTF-8 test XML')
    invoice = ET.fromstring(document)
    if (invoice.tag != '{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice'
            or invoice.findtext(CBC + 'BuyerReference') != 'SYN-UV-PRUEFUNG'
            or invoice.findtext(CBC + 'DocumentCurrencyCode') != 'EUR'
            or invoice.findtext(CBC + 'CustomizationID') != PROFILE):
        raise SystemExit('Expected the synthetic EUR XRechnung fixture')
    with TemporaryDirectory(prefix='sab-kosit-') as name:
        work = Path(name)
        (work / 'fixture.xml').write_bytes(document)
        with ZipFile(tools / ZIP) as rules:
            rules.extractall(work / 'rules')
        result = run(['java', '-Xmx512m', '-Djava.awt.headless=true', '-jar', str(tools / JAR),
                      '-s', str(work / 'rules/scenarios.xml'), '-r', str(work / 'rules'),
                      '-o', str(work), str(work / 'fixture.xml')],
                     cwd=work, capture_output=True, timeout=180, check=False)
        report = work / 'fixture-report.xml'
        if not report.is_file() or not accepted(report, document) or result.returncode:
            raise SystemExit('KoSIT validation failed, exit code %s' % result.returncode)
    print('SAB_KOSIT_UBL_EUR_PASS')


if __name__ == '__main__':
    main()
