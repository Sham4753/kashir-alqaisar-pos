import atexit, json, os, sys, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
APP_DIR = Path(__file__).resolve().parents[1] / 'app'; sys.path.insert(0, str(APP_DIR))
V = tempfile.TemporaryDirectory(); atexit.register(V.cleanup); os.environ['CAESAR_VAULT_DIR'] = V.name
import server

class PurchasesSafetyTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); root = Path(self.t.name)
        server.VAULT_DIR = str(root); server.DATA_FILE = str(root/'data.json'); server.DATABASE_FILE = str(root/'caesar.sqlite3')
        server.FLASH_BACKUP = str(root/'flash.json'); server.BACKUP_DIR = str(root/'backups'); server.COLD_ARCHIVE_DIR = str(root/'cold')
        Path(server.BACKUP_DIR).mkdir(); Path(server.COLD_ARCHIVE_DIR).mkdir()
        payload = {'materials': [], 'suppliers': [], 'expenses': [], 'inventory': [
            {'id': 1, 'name': 'أرز', 'unit': 'كغ', 'stock': 2}, {'id': 2, 'name': 'غاز', 'unit': 'اسطوانة', 'stock': 0},
            {'id': 3, 'name': 'سكر', 'unit': 'كغ', 'stock': 4}], 'inventory_movements': [], 'cash_movements': [],
            'payment_movements': [], 'audit_log': [], 'products': [{'id': 1, 'recipe': [{'name': 'سكر', 'quantity': 1}]}],
            'settings': {'users': [{'username': 'manager', 'role': 'manager'}, {'username': 'cashier', 'role': 'cashier'}], 'commercial': {'setup_completed': True}}}
        Path(server.DATA_FILE).write_text(json.dumps(payload, ensure_ascii=False), encoding='utf8')
        server.app.config['TESTING'] = True; self.client = server.app.test_client(); self.role('manager'); self.day = date.today().isoformat()
    def tearDown(self): self.t.cleanup()
    def role(self, role):
        with self.client.session_transaction() as session: session['username'] = role; session['role'] = role; session['screen_locked'] = False
    def request(self, *args, **kwargs):
        with patch.object(server, 'installation_license_valid', return_value=True): return self.client.open(*args, **kwargs)
    def test_suggestions_normalize_without_writing(self):
        before = json.dumps(server.load(), ensure_ascii=False, sort_keys=True); response = self.request('/api/materials/suggestions?name=إرز&unit=كغ')
        self.assertEqual(response.status_code, 200); self.assertEqual(response.get_json()['exact'][0]['name'], 'أرز'); self.assertEqual(before, json.dumps(server.load(), ensure_ascii=False, sort_keys=True))
    def test_cashier_quick_purchase_updates_matching_stock_and_cash_once(self):
        self.role('cashier'); response = self.request('/api/purchases/quick', method='POST', json={'name':'أرز','unit':'كغ','quantity':3,'amount':300,'payment':'من الصندوق','date':self.day})
        self.assertEqual(response.status_code, 201); data = server.load(); self.assertEqual(data['inventory'][0]['stock'], 5); self.assertEqual(len(data['cash_movements']), 1); self.assertTrue(data['expenses'][0]['inventory_matched']); self.assertEqual(data['inventory_movements'][0]['reference_type'], 'quick_purchase')
    def test_cashier_quick_purchase_unmatched_is_expense_without_stock_and_warns_near_match(self):
        self.role('cashier'); payload = {'name':'غاز','unit':'كغ','quantity':1,'amount':100,'payment':'من الصندوق','date':self.day}
        self.assertEqual(self.request('/api/purchases/quick', method='POST', json=payload).status_code, 409); payload['confirm_warning'] = True
        self.assertEqual(self.request('/api/purchases/quick', method='POST', json=payload).status_code, 201); data = server.load(); self.assertEqual(data['inventory'][1]['stock'], 0); self.assertFalse(data['expenses'][0]['inventory_matched'])
    def test_quick_purchase_is_cashier_only(self):
        response = self.request('/api/purchases/quick', method='POST', json={'name':'أرز','quantity':1,'amount':1}); self.assertIn(response.status_code, (401,403))
    def test_merge_preview_confirm_backup_and_rollback_restore_all_references(self):
        self.assertEqual(self.request('/api/materials/merge/preview', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر'}).status_code, 400)
        data = server.load(); data['inventory'].append({'id':5,'name':'سكر عبوة','unit':'كغ','stock':2}); server.save(data)
        self.assertEqual(self.request('/api/materials/merge/preview', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر عبوة'}).status_code, 200)
        response = self.request('/api/materials/merge', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر عبوة','confirm':True})
        self.assertEqual(response.status_code, 200); self.assertEqual(len([x for x in server.load()['inventory'] if x['name']=='سكر عبوة']), 0); self.assertEqual(server.load()['inventory'][2]['stock'], 6)
        self.assertEqual(self.request('/api/materials/merge/rollback', method='POST').status_code, 200); self.assertEqual(len([x for x in server.load()['inventory'] if x['name']=='سكر عبوة']), 1)

if __name__ == '__main__': unittest.main()
