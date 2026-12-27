import atexit
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP_DIR))
_TEST_VAULT = tempfile.TemporaryDirectory()
atexit.register(_TEST_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = _TEST_VAULT.name
import server


class MaterialPriceHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        vault = Path(self.tmp.name)
        server.VAULT_DIR = str(vault)
        server.DATA_FILE = str(vault / 'data.json')
        server.DATABASE_FILE = str(vault / 'caesar.sqlite3')
        server.FLASH_BACKUP = str(vault / 'data_backup.json')
        server.BACKUP_DIR = str(vault / 'backups')
        server.COLD_ARCHIVE_DIR = str(vault / 'cold')
        Path(server.BACKUP_DIR).mkdir()
        Path(server.COLD_ARCHIVE_DIR).mkdir()
        self.data = {
            'materials': [
                {'id': 1, 'name': ' زيت  ', 'unit': 'كغ', 'quantity': 10, 'price': 400,
                 'paid_amount': 400, 'purchase_date': '2026-12-01', 'supplier_id': 1,
                 'invoice_no': 'OIL-1', 'purchase_invoice_id': 'invoice-1'},
                {'id': 2, 'name': 'زيت', 'unit': 'كغ', 'quantity': 5, 'price': 220,
                 'paid_amount': 100, 'purchase_date': '2026-12-10', 'supplier_id': 1,
                 'invoice_no': 'OIL-2', 'purchase_invoice_id': 'invoice-2'},
                {'id': 3, 'name': 'زيت', 'unit': 'كغ', 'quantity': 20, 'price': 760,
                 'paid_amount': 0, 'purchase_date': '2026-12-20', 'supplier_id': 1,
                 'invoice_no': 'OIL-3', 'purchase_invoice_id': 'invoice-3'},
                {'id': 4, 'name': 'زيت', 'unit': 'لتر', 'quantity': 4, 'price': 200,
                 'paid_amount': 200, 'purchase_date': '2026-12-15', 'supplier_id': 1,
                 'invoice_no': 'OIL-L', 'purchase_invoice_id': 'invoice-4'},
                {'id': 5, 'name': 'زيت', 'unit': 'كغ', 'quantity': 99, 'price': 1,
                 'paid_amount': 1, 'purchase_date': '2026-12-22', 'supplier_id': 1,
                 'invoice_no': 'OIL-VOID', 'purchase_invoice_id': 'invoice-void', 'voided': True},
            ],
            'purchase_invoices': [
                {'id': 'invoice-1'}, {'id': 'invoice-2'}, {'id': 'invoice-3'}, {'id': 'invoice-4'},
                {'id': 'invoice-void', 'voided': True},
            ],
            'suppliers': [{'id': 1, 'name': 'مورد اختبار'}],
            'settings': {'users': [{'username': 'manager', 'role': 'manager'},
                                   {'username': 'cashier', 'role': 'cashier'}],
                         'commercial': {'setup_completed': True}},
        }
        Path(server.DATA_FILE).write_text(json.dumps(self.data, ensure_ascii=False), encoding='utf-8')
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.set_role('manager')
        server.load()

    def tearDown(self):
        self.tmp.cleanup()

    def set_role(self, role):
        with self.client.session_transaction() as session:
            session['username'] = role
            session['role'] = role
            session['screen_locked'] = False

    def get(self, path):
        with patch.object(server, 'installation_license_valid', return_value=True):
            return self.client.get(path)

    def test_summary_uses_decimal_weighted_average_and_excludes_voided_rows(self):
        response = self.get('/api/materials/price-history')
        self.assertEqual(response.status_code, 200, response.get_json())
        rows = response.get_json()['materials']
        kg = next(row for row in rows if row['name'] == 'زيت' and row['unit'] == 'كغ')
        liter = next(row for row in rows if row['unit'] == 'لتر')
        self.assertEqual(kg['purchase_count'], 3)
        self.assertEqual(kg['total_quantity'], 35.0)
        self.assertEqual(kg['total_amount'], 1380.0)
        self.assertEqual(kg['weighted_average_unit_price'], 39.43)
        self.assertEqual(kg['min_unit_price'], 38.0)
        self.assertEqual(kg['max_unit_price'], 44.0)
        self.assertEqual(kg['last_unit_price'], 38.0)
        self.assertEqual(liter['purchase_count'], 1)
        self.assertEqual(liter['total_quantity'], 4.0)

    def test_detail_has_purchase_rows_status_and_date_filter(self):
        response = self.get('/api/materials/price-history/%D8%B2%D9%8A%D8%AA?unit=%D9%83%D8%BA&from=2026-12-05&to=2026-12-20')
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body['summary']['purchase_count'], 2)
        self.assertEqual(body['summary']['total_quantity'], 25.0)
        self.assertEqual(body['summary']['total_amount'], 980.0)
        self.assertEqual(body['summary']['weighted_average_unit_price'], 39.2)
        self.assertEqual([row['payment_status'] for row in body['purchases']], ['partial', 'due'])
        self.assertEqual(body['purchases'][0]['unit_price'], 44.0)
        self.assertEqual(body['price_points'], [{'date': '2026-12-10', 'unit_price': 44.0},
                                                {'date': '2026-12-20', 'unit_price': 38.0}])

    def test_invalid_date_range_is_rejected(self):
        response = self.get('/api/materials/price-history/%D8%B2%D9%8A%D8%AA?from=2026-12-21&to=2026-12-01')
        self.assertEqual(response.status_code, 400)

    def test_cashier_cannot_read_price_history(self):
        self.set_role('cashier')
        self.assertEqual(self.get('/api/materials/price-history').status_code, 403)
        self.assertEqual(self.get('/api/materials/price-history/%D8%B2%D9%8A%D8%AA').status_code, 403)


if __name__ == '__main__':
    unittest.main()
