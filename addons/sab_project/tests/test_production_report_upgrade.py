"""Reload production report data with the installed inheritance tree intact."""
from lxml import etree

from odoo import tools
from odoo.tests.common import TransactionCase


class TestSabProductionReportUpgrade(TransactionCase):
    def test_base_report_reload_preserves_installed_inheritance(self):
        root_xmlid = 'sab_project.report_sab_production_document'
        action_xmlid = 'sab_project.action_report_sab_production_documents'
        root = self.env.ref(root_xmlid).with_context(lang=None)
        action = self.env.ref(action_xmlid)
        master = self.env.ref('sab_project.report_sab_production_document_master_v2')
        self.assertTrue(master.active)
        self.assertEqual(master.inherit_id, root)
        root_id, action_id = root.id, action.id
        base_arch = etree.tostring(
            etree.fromstring(root.arch_db.encode()), method='c14n')
        combined_arch = etree.tostring(root._get_combined_arch(), method='c14n')
        report_name, report_file = action.report_name, action.report_file

        # Match the manifest order and the real loader's shared XML-ID map.
        # Existing extensions must remain valid after every individual write,
        # before later files get a chance to replace the base architecture.
        idref = {}
        for filename in (
            'report/sab_production_document_report.xml',
            'report/sab_production_document_filename.xml',
            'report/sab_production_document_report_exact.xml',
        ):
            tools.convert_file(
                self.env, 'sab_project', filename, idref,
                mode='update', noupdate=False,
            )
            reloaded = self.env.ref(root_xmlid).with_context(lang=None)
            reloaded_action = self.env.ref(action_xmlid)
            self.assertEqual(reloaded.id, root_id, filename)
            self.assertEqual(reloaded_action.id, action_id, filename)
            self.assertEqual(reloaded_action.report_name, report_name, filename)
            self.assertEqual(reloaded_action.report_file, report_file, filename)
            self.assertEqual(
                etree.tostring(etree.fromstring(reloaded.arch_db.encode()), method='c14n'),
                base_arch, filename,
            )
            self.assertEqual(
                etree.tostring(reloaded._get_combined_arch(), method='c14n'),
                combined_arch, filename,
            )
