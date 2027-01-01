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
        payload = {'materials': [
                {'id': 11, 'name': 'سكر عبوة', 'unit': 'كغ', 'quantity': 2, 'price': 100},
                {'id': 12, 'name': 'سكر', 'unit': 'كغ', 'quantity': 4, 'price': 200}],
            'suppliers': [], 'expenses': [], 'inventory': [
            {'id': 1, 'name': 'أرز', 'unit': 'كغ', 'stock': 2}, {'id': 2, 'name': 'غاز', 'unit': 'اسطوانة', 'stock': 0},
            {'id': 3, 'name': 'سكر', 'unit': 'كغ', 'stock': 4}], 'inventory_movements': [
                {'id': 1, 'material': 'سكر عبوة', 'quantity': 2, 'unit': 'كغ', 'timestamp': '2026-01-01T12:00:00'}],
            'inventory_counts': [{'id': 'count-1', 'date': self.day if hasattr(self, 'day') else '2026-01-01', 'rows': [{'name': 'سكر عبوة', 'old_stock': 0, 'actual_stock': 2}]}],
            'cash_movements': [], 'payment_movements': [], 'audit_log': [],
            'menu': {'حلويات': [{'id': 101, 'name': 'برغر سكر', 'recipe': [{'material': 'سكر عبوة', 'qty': 1}]}]},
            'orders': [{'id': 'ORD-OPEN-1', 'items': [{'product_id': 101, 'name': 'برغر سكر', 'quantity': 1, 'recipe_snapshot': [{'material': 'سكر عبوة', 'qty': 1}]}]}],
            'orders_archive': [{'id': 'ORD-OLD-1', 'items': [{'product_id': 101, 'name': 'برغر سكر', 'quantity': 1, 'recipe_snapshot': [{'material': 'سكر عبوة', 'qty': 1}]}]}],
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
        self.assertEqual(response.status_code, 201); data = server.load(); self.assertEqual(data['inventory'][0]['stock'], 5); self.assertEqual(len(data['cash_movements']), 1); self.assertTrue(data['expenses'][0]['inventory_matched']); self.assertEqual([m for m in data['inventory_movements'] if m.get('reference_type')=='quick_purchase'][0]['material'], 'أرز')
    def test_cashier_quick_purchase_unmatched_is_expense_without_stock_and_warns_near_match(self):
        self.role('cashier'); payload = {'name':'غاز','unit':'كغ','quantity':1,'amount':100,'payment':'من الصندوق','date':self.day}
        self.assertEqual(self.request('/api/purchases/quick', method='POST', json=payload).status_code, 409); payload['confirm_warning'] = True
        self.assertEqual(self.request('/api/purchases/quick', method='POST', json=payload).status_code, 201); data = server.load(); self.assertEqual(data['inventory'][1]['stock'], 0); self.assertFalse(data['expenses'][0]['inventory_matched'])
    def test_quick_purchase_is_cashier_only(self):
        response = self.request('/api/purchases/quick', method='POST', json={'name':'أرز','quantity':1,'amount':1}); self.assertIn(response.status_code, (401,403))
    def test_merge_preview_confirm_backup_and_rollback_restore_all_references(self):
        self.assertEqual(self.request('/api/materials/merge/preview', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر'}).status_code, 400)
        data = server.load(); data['inventory'].append({'id':5,'name':'سكر عبوة','unit':'كغ','stock':2}); server.save(data)
        preview = self.request('/api/materials/merge/preview', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر عبوة'})
        self.assertEqual(preview.status_code, 200); body = preview.get_json()
        self.assertFalse(body['unit_conflict']); self.assertTrue(body['merge_allowed'])
        self.assertEqual(body['canonical']['unit'], 'كغ'); self.assertEqual(body['duplicates'][0]['unit'], 'كغ')
        response = self.request('/api/materials/merge', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر عبوة','confirm':True})
        self.assertEqual(response.status_code, 200); merged = response.get_json()
        self.assertIn('backup_path', merged); self.assertTrue(Path(merged['backup_path']).exists())
        self.assertIn('backups', merged['backup_path'])
        after = server.load()
        self.assertEqual(len([x for x in after['inventory'] if x['name']=='سكر عبوة']), 0)
        sugar = next(x for x in after['inventory'] if x['name']=='سكر'); self.assertEqual(sugar['stock'], 6)
        # Real recipe structure: menu[category][product]['recipe'] with material/qty.
        recipe = after['menu']['حلويات'][0]['recipe'][0]; self.assertEqual(recipe['material'], 'سكر'); self.assertEqual(recipe['qty'], 1)
        # Open-order snapshot updated; archived historical snapshot untouched.
        self.assertEqual(after['orders'][0]['items'][0]['recipe_snapshot'][0]['material'], 'سكر')
        archived = server.load(run_maintenance=False).get('orders_archive', [])
        if archived:
            self.assertEqual(archived[0]['items'][0]['recipe_snapshot'][0]['material'], 'سكر عبوة')
        # History rows renamed consistently.
        self.assertEqual(after['materials'][0]['name'], 'سكر')
        self.assertEqual(after['inventory_movements'][0]['material'], 'سكر')
        self.assertEqual(after['inventory_counts'][0]['rows'][0]['name'], 'سكر')
        # Small delta rollback record only; no full snapshot stored in data.json.
        record = after['_material_merge_history'][-1]
        self.assertNotIn('snapshot', record); self.assertEqual(record['added_stock'], 2)
        self.assertEqual(len(record['removed_rows']), 1); self.assertEqual(record['removed_rows'][0]['name'], 'سكر عبوة')
        # Sale after merge consumes the unified material (5 burgers x qty 1 = 5).
        before_stock = next(x for x in server.load()['inventory'] if x['name']=='سكر')['stock']
        work = server.load()
        with server.app.test_request_context():
            server.consume_inventory_for_order(work, [{'product_id': 101, 'name': 'برغر سكر', 'quantity': 5}], 'ORD-TEST-1')
        server.save(work)
        self.assertEqual(next(x for x in server.load()['inventory'] if x['name']=='سكر')['stock'], before_stock - 5)
        # Rollback now conflicts (stock changed after merge) and must refuse without erasing later data.
        self.assertEqual(self.request('/api/materials/merge/rollback', method='POST').status_code, 409)
        self.assertEqual(next(x for x in server.load()['inventory'] if x['name']=='سكر')['stock'], before_stock - 5)
    def test_merge_rollback_preserves_invoice_created_after_merge(self):
        data = server.load(); data['inventory'].append({'id':5,'name':'سكر عبوة','unit':'كغ','stock':2}); server.save(data)
        self.assertEqual(self.request('/api/materials/merge', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر عبوة','confirm':True}).status_code, 200)
        data = server.load(); data.setdefault('orders', []).append({'id': 'ORD-AFTER-MERGE', 'items': []}); server.save(data)
        self.assertEqual(self.request('/api/materials/merge/rollback', method='POST').status_code, 200)
        after = server.load()
        self.assertIn('ORD-AFTER-MERGE', [o.get('id') for o in after.get('orders', [])])
        self.assertEqual(len([x for x in after['inventory'] if x['name']=='سكر عبوة']), 1)
        self.assertEqual(next(x for x in after['inventory'] if x['name']=='سكر')['stock'], 4)
        self.assertEqual(after['menu']['حلويات'][0]['recipe'][0]['material'], 'سكر عبوة')
        self.assertEqual(after['orders'][0]['items'][0]['recipe_snapshot'][0]['material'], 'سكر عبوة')
        self.assertEqual(after['materials'][0]['name'], 'سكر عبوة')
    def test_merge_unit_mismatch_is_blocked_in_preview_and_execute(self):
        data = server.load(); data['inventory'].append({'id':6,'name':'سكر غرام','unit':'غرام','stock':2000}); server.save(data)
        preview = self.request('/api/materials/merge/preview', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر غرام'})
        self.assertEqual(preview.status_code, 200); body = preview.get_json()
        self.assertTrue(body['unit_conflict']); self.assertFalse(body['merge_allowed']); self.assertIn('غرام', body['conflicting_units'])
        response = self.request('/api/materials/merge', method='POST', json={'canonical_name':'سكر','duplicate_name':'سكر غرام','confirm':True})
        self.assertEqual(response.status_code, 409)
        after = server.load(); self.assertEqual(next(x for x in after['inventory'] if x['name']=='سكر')['stock'], 4)
        self.assertEqual(len([x for x in after['inventory'] if x['name']=='سكر غرام']), 1)
    def test_merge_screen_contract_for_manager(self):
        source = (APP_DIR / 'raw_materials.html').read_text(encoding='utf-8')
        for marker in ('id="materialMergeSection"', 'دمج المواد المكررة', 'id="mergeCanonicalName"', 'id="mergeDuplicateName"',
                       'id="mergePreviewButton"', 'id="mergeExecuteButton"', 'id="mergeRollbackButton"', 'id="mergePreviewBox"',
                       'id="mergeBackupBox"', '/api/materials/merge/preview', '/api/materials/merge', '/api/materials/merge/rollback',
                       'backup_path', 'confirm: true', 'اختلاف الوحدة يمنع الدمج', 'التراجع يعمل فقط قبل أي حركة مخزون'):
            self.assertIn(marker, source)
    def test_single_material_purchase_hidden_from_manager_but_quick_purchase_kept_for_cashier(self):
        source = (APP_DIR / 'raw_materials.html').read_text(encoding='utf-8')
        self.assertIn('id="singleMaterialPurchase"', source)
        self.assertIn("document.getElementById('singleMaterialPurchase')?.classList.add('hidden')", source)
        # «شراء مادة مفردة» مخفي عن الكاشير أيضًا: الشراء اليومي السريع هو نظام
        # الكاشير الوحيد هنا، فلا يظهر له نظاما شراء صغيران معًا.
        self.assertNotIn("document.getElementById('singleMaterialPurchase')?.classList.remove('hidden')", source)
        self.assertGreaterEqual(source.count("document.getElementById('singleMaterialPurchase')?.classList.add('hidden')"), 2)
        self.assertIn('id="cashierQuickPurchase"', source)
        self.assertIn("document.getElementById('cashierQuickPurchase')?.classList.remove('hidden')", source)
        # PR-A fixes must survive: auto cash payment, Enter navigation, last price/supplier.
        for marker in ('cashPayment', 'currentRole !== \'cashier\'', "event.key !== 'Enter'", 'last_unit_price', 'last_supplier_id', 'data-cashier-payment="cash"'):
            self.assertIn(marker, source)
    def test_pending_receipt_alert_contract_for_manager(self):
        source = (APP_DIR / 'raw_materials.html').read_text(encoding='utf-8')
        for marker in ('id="pendingReceiptAlert"', 'مشتريات بانتظار الاستلام', 'id="pendingReceiptList"',
                       'renderPendingReceiptAlert', 'pending_receipt', 'received_at', '/receive', 'تم الاستلام'):
            self.assertIn(marker, source)
    def test_pending_receipt_purchase_does_not_enter_stock_until_received(self):
        response = self.request('/api/materials', method='POST', json={'name':'زيت مؤجل','unit':'لتر','quantity':5,'price':500,'paid_amount':500,'payment':'نقدي','pending_receipt':True,'purchase_date':self.day})
        self.assertEqual(response.status_code, 200); material_id = response.get_json()['id']
        data = server.load(); self.assertEqual([x for x in data['inventory'] if x['name']=='زيت مؤجل'], [])
        stored = next(x for x in data['materials'] if x['id']==material_id); self.assertTrue(stored['pending_receipt']); self.assertIsNone(stored['received_at'])
        self.assertEqual(self.request(f'/api/materials/{material_id}/receive', method='POST').status_code, 200)
        data = server.load(); self.assertEqual(next(x for x in data['inventory'] if x['name']=='زيت مؤجل')['stock'], 5)

if __name__ == '__main__': unittest.main()
