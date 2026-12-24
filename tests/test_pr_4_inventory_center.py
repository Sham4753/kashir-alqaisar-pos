import atexit
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP_DIR))
_VAULT = tempfile.TemporaryDirectory()
atexit.register(_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = _VAULT.name
import server


class InventoryCenterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        server.VAULT_DIR = str(root)
        server.DATA_FILE = str(root / 'data.json')
        server.DATABASE_FILE = str(root / 'caesar.sqlite3')
        server.FLASH_BACKUP = str(root / 'data_backup.json')
        server.BACKUP_DIR = str(root / 'backups')
        server.COLD_ARCHIVE_DIR = str(root / 'cold')
        Path(server.BACKUP_DIR).mkdir()
        Path(server.COLD_ARCHIVE_DIR).mkdir()
        self.today = date.today().isoformat()
        self.future = (date.today() + timedelta(days=1)).isoformat()
        inventory = [{'id': i, 'name': f'مادة {i}', 'unit': 'كغ', 'stock': float(i), 'low_stock_threshold': 0} for i in range(1, 21)]
        initial = {
            'materials': [{'id': i, 'name': f'مادة {i}', 'unit': 'كغ', 'quantity': float(i), 'category': 'خام'} for i in range(1, 21)],
            'inventory': inventory, 'inventory_movements': [], 'inventory_counts': [],
            'inventory_count_idempotency': [], 'audit_log': [], 'settings': {
                'users': [{'username': 'manager', 'role': 'manager'}, {'username': 'cashier', 'role': 'cashier'}],
                'commercial': {'setup_completed': True}, 'business_day_cutoff_hour': 0,
            },
        }
        Path(server.DATA_FILE).write_text(json.dumps(initial, ensure_ascii=False), encoding='utf-8')
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.role('manager')
        server.load()

    def tearDown(self):
        self.tmp.cleanup()

    def role(self, role):
        with self.client.session_transaction() as session:
            session['username'] = role
            session['role'] = role
            session['screen_locked'] = False

    def post_count(self, items, key='count-key'):
        with patch.object(server, 'installation_license_valid', return_value=True):
            return self.client.post('/api/inventory-center/count', json={
                'date': self.today, 'items': items, 'idempotency_key': key,
            })

    def test_twenty_material_count_updates_each_difference_and_audit(self):
        response = self.post_count([{'id': i, 'actual_quantity': i + 0.5, 'note': 'إغلاق اليوم'} for i in range(1, 21)])
        self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        self.assertEqual(len(response.get_json()['changes']), 20)
        self.assertEqual([row['stock'] for row in data['inventory']], [i + 0.5 for i in range(1, 21)])
        self.assertEqual(len([row for row in data['inventory_movements'] if row['type'] == 'inventory_count']), 20)
        self.assertEqual(len([row for row in data['audit_log'] if row['action'] == 'INVENTORY_COUNT']), 1)

    def test_invalid_one_material_is_atomic(self):
        before = [row['stock'] for row in server.load()['inventory']]
        response = self.post_count([{'id': 1, 'actual_quantity': 9}, {'id': 2, 'actual_quantity': 'ليس رقماً'}], key='bad-key')
        self.assertEqual(response.status_code, 400)
        self.assertEqual([row['stock'] for row in server.load()['inventory']], before)
        self.assertFalse(server.load().get('inventory_movements'))

    def test_idempotency_prevents_double_adjustment(self):
        body = [{'id': 1, 'actual_quantity': 10}]
        first = self.post_count(body, key='same-key')
        second = self.post_count(body, key='same-key')
        self.assertEqual(first.status_code, second.status_code)
        data = server.load()
        self.assertEqual(data['inventory'][0]['stock'], 10)
        self.assertEqual(len([x for x in data['inventory_movements'] if x['type'] == 'inventory_count']), 1)

    def test_future_date_is_rejected_without_write(self):
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.post('/api/inventory-center/count', json={'date': self.future, 'items': [{'id': 1, 'actual_quantity': 2}]})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(server.load()['inventory'][0]['stock'], 1)


    def test_count_snapshot_is_saved_without_differences_and_report_describes_it(self):
        response = self.post_count([{'id': 1, 'actual_quantity': 1}], key='no-diff-key')
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['counted_items'], 1)
        self.assertEqual(response.get_json()['changed_count'], 0)
        saved = server.load()['inventory_counts'][-1]
        self.assertEqual(saved['rows'], [])
        self.assertEqual(saved['counted_items'], 1)
        with patch.object(server, 'installation_license_valid', return_value=True):
            report = self.client.get('/api/inventory-center/report?date=' + self.today)
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.get_json()['counts'][-1]['rows'], [])

    def test_count_does_not_lose_concurrent_expense_update(self):
        writer_started = threading.Event()
        writer_done = threading.Event()
        original_movement = server.record_inventory_movement

        def movement_then_writer(*args, **kwargs):
            result = original_movement(*args, **kwargs)
            def writer():
                data = server.load()
                data.setdefault('expenses', []).append({'id': 'concurrent', 'date': self.today, 'amount': 7})
                server.save(data)
                writer_done.set()
            threading.Thread(target=writer, daemon=True).start()
            writer_started.set()
            return result

        with patch.object(server, 'record_inventory_movement', side_effect=movement_then_writer):
            response = self.post_count([{'id': 1, 'actual_quantity': 9}], key='lost-update-key')
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertTrue(writer_started.wait(2))
        self.assertTrue(writer_done.wait(2))
        saved = server.load()
        self.assertEqual(saved['inventory'][0]['stock'], 9)
        self.assertEqual(saved['expenses'][-1]['id'], 'concurrent')

    def test_cashier_gets_403_on_all_inventory_center_routes(self):
        self.role('cashier')
        with patch.object(server, 'installation_license_valid', return_value=True):
            for method, path in [('get', '/api/inventory-center'), ('get', '/api/inventory-center/movements'), ('get', '/api/inventory-center/report?date=' + self.today), ('post', '/api/inventory-center/count')]:
                response = getattr(self.client, method)(path, json={'date': self.today, 'items': []}) if method == 'post' else getattr(self.client, method)(path)
                self.assertEqual(response.status_code, 403, (method, path, response.get_json()))

    def test_report_requires_saved_date_and_movement_filter(self):
        self.post_count([{'id': 1, 'actual_quantity': 4}], key='report-key')
        with patch.object(server, 'installation_license_valid', return_value=True):
            report = self.client.get('/api/inventory-center/report?date=' + self.today)
            missing = self.client.get('/api/inventory-center/report?date=' + (date.today() - timedelta(days=2)).isoformat())
            movements = self.client.get('/api/inventory-center/movements?material=' + '%D9%85%D8%A7%D8%AF%D8%A9%201')
        self.assertEqual(report.status_code, 200)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(len(movements.get_json()['movements']), 1)


if __name__ == '__main__':
    unittest.main()
