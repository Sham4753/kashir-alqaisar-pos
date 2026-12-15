import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'app' / 'index.html').read_text(encoding='utf-8')
SETTINGS = (ROOT / 'app' / 'settings.html').read_text(encoding='utf-8')
SCRIPT = (ROOT / 'app' / 'keyboard-shortcuts.js').read_text(encoding='utf-8')
CONTRACT = json.loads((ROOT / 'tests/feature_contracts/pr-j.json').read_text(encoding='utf-8'))


class KeyboardShortcutContractTests(unittest.TestCase):
    def test_contract_and_all_required_bindings_are_present(self):
        self.assertEqual(CONTRACT['base'], 'ce27015')
        self.assertNotIn('data-shortcuts-list', INDEX)
        self.assertNotIn('ops-shortcuts', INDEX)
        self.assertNotIn('ops-shortcuts', (ROOT / 'app' / 'pos-modern.css').read_text(encoding='utf-8'))
        self.assertIn('keyboard-shortcuts.js', INDEX)
        self.assertIn('button.textContent = `${key} — ${item.label}`', SCRIPT)
        for key, href in CONTRACT['shortcuts'].items():
            self.assertIn(key, SCRIPT)
            self.assertIn(href, SCRIPT)
        self.assertIn('F5', SCRIPT)  # explicit reserved-key safety documentation
        for key in ('F5', 'F11', 'F12'):
            self.assertNotRegex(SCRIPT, rf"\b{key}\b.*navigate|navigate.*\b{key}\b")

    def test_event_safety_does_not_consume_fields_or_reserved_keys(self):
        self.assertIn('event.preventDefault()', SCRIPT)
        self.assertIn('editable(event.target)', SCRIPT)
        self.assertIn("'F1', 'F2', 'F3', 'F4', 'F6', 'F7', 'F8', 'F9'", SCRIPT)
        self.assertIn('capture: true', SCRIPT)
        self.assertIn('locked()', SCRIPT)

    def test_permission_feedback_and_manager_configuration_ui(self):
        self.assertIn('لا تملك صلاحية هذا الاختصار', SCRIPT)
        self.assertIn('shortcut-settings', SETTINGS)
        self.assertIn('save-shortcuts', SETTINGS)
        self.assertIn("document.addEventListener('DOMContentLoaded',renderShortcutSettings)", SETTINGS)
        self.assertIn("config[key]={...config[key],href:select.value}", SETTINGS)
        self.assertIn('F5 وF11 وF12 غير مستخدمة', SETTINGS)
        self.assertIn('localStorage', SCRIPT)

    def test_required_quick_links_and_non_business_scope(self):
        for text in ('جرد الوردية', 'إدخال مواد', 'سلف عمال', 'طلبات معلقة', 'ديون الزبائن', 'شام كاش', 'تقرير آخر النهار'):
            self.assertIn(text, SCRIPT)
        self.assertNotIn('Vault', SCRIPT)
        self.assertNotIn('/api/orders', SCRIPT)
        self.assertNotIn('/api/checkout', SCRIPT)

    def test_shortcut_script_and_hash_targets_exist(self):
        for name in ('index.html', 'settings.html', 'employees.html', 'debts.html', 'shift.html', 'raw_materials.html'):
            self.assertIn('keyboard-shortcuts.js', (ROOT / 'app' / name).read_text(encoding='utf-8'))
        self.assertIn('id="worker-advances"', (ROOT / 'app/employees.html').read_text(encoding='utf-8'))
        self.assertIn('id="customers"', (ROOT / 'app/debts.html').read_text(encoding='utf-8'))
        shift = (ROOT / 'app/shift.html').read_text(encoding='utf-8')
        self.assertIn('id="cashier-inventory"', shift)
        self.assertIn('id="printDailyReportButton"', shift)
        self.assertTrue((ROOT / 'tests/pr_j_keyboard_shortcuts.dom.mjs').is_file())


if __name__ == '__main__':
    unittest.main()
