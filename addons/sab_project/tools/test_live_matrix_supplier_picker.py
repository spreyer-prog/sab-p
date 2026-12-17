"""Synthetic Chromium DOM regression for the nested dialog test driver.

No Odoo server, supplier master or business data is used here.
"""
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

from check_live_matrix_gui import exercise_supplier_picker

CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')

HTML = '''<div class="modal o_inactive_modal" id="assignment">
<div class="o_field_widget" name="line_ids"><table><tbody><tr class="o_data_row">
<td>SAB GUI material A</td><td name="supplier_id"></td></tr></tbody></table></div>
<button name="action_start_assignment" onclick="openPicker()">Weiteren Lieferanten auswählen</button>
<button special="cancel" onclick="this.parentElement.remove()">Abbrechen</button></div>
<script>
function closePicker() {
  document.querySelector('#picker').remove();
  document.querySelector('#assignment').classList.remove('o_inactive_modal');
}
function openPicker() {
  document.querySelector('#assignment').classList.add('o_inactive_modal');
  const el=document.createElement('div'); el.id='picker'; el.className='modal';
  el.innerHTML=`<div class="o_select_create_dialog_content"><h4 class="modal-title">Lieferant auswählen: SAB GUI material A</h4>
  <table><tbody><tr class="o_data_row"><td onclick="document.querySelector('[name=supplier_id]').textContent=this.textContent;closePicker()">SAB GUI synthetic supplier</td></tr></tbody></table>
  <button class="o_form_button_cancel" onclick="closePicker()">Close</button></div>`;
  document.body.append(el);
}
openPicker();
</script>'''


@unittest.skipUnless(CHROMIUM and importlib.util.find_spec('playwright'), 'Chromium and Playwright required')
class TestLiveMatrixSupplierPicker(unittest.TestCase):
    def test_nested_picker_is_closed_reopened_selected_and_parent_cancelled(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as pw, tempfile.TemporaryDirectory() as output:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=['--no-sandbox'])
            try:
                page = browser.new_page()
                page.set_content(HTML)
                # Reproduce the old locator's ambiguity: top dialog has no Abbrechen.
                self.assertEqual(page.locator('.modal:visible').last.get_by_role(
                    'button', name='Abbrechen', exact=True).count(), 0)
                exercise_supplier_picker(page, expect, Path(output))
                self.assertEqual(page.locator('.modal').count(), 0)
                self.assertTrue((Path(output) / 'matrix-gui-buyer-supplier-picker.png').is_file())
                self.assertTrue((Path(output) / 'matrix-gui-buyer-supplier.png').is_file())
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
