import atexit
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP_DIR))
_TEST_VAULT = tempfile.TemporaryDirectory()
atexit.register(_TEST_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = _TEST_VAULT.name
import server


class PurchaseInvoiceTests(unittest.TestCase):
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
        self.day = date.today().isoformat()
        initial = {
            'materials': [], 'suppliers': [{'id': 1, 'name': 'مورد تجريبي'}],
            'supplier_payments': [], 'expenses': [], 'inventory': [],
            'inventory_movements': [], 'cash_movements': [], 'payment_movements': [],
            'audit_log': [], 'purchase_invoices': [],
            '_maintenance': {'last_compaction': date.today().isoformat()},
            'settings': {'users': [{'username': 'manager', 'role': 'manager'},
                                  {'username': 'cashier', 'role': 'cashier'}],
                         'commercial': {'setup_completed': True}},
        }
        Path(server.DATA_FILE).write_text(json.dumps(initial, ensure_ascii=False), encoding='utf-8')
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

    def request(self, payload):
        with patch.object(server, 'installation_license_valid', return_value=True):
            return self.client.post('/api/purchases/invoices', json=payload)

    def payload(self, lines=None, **overrides):
        body = {
            'idempotency_key': 'test-request-001', 'supplier_id': 1,
            'invoice_no': 'INV-TEST-1', 'purchase_date': self.day,
            'paid_amount': 0, 'payment_source': 'من الصندوق',
            'lines': lines if lines is not None else [
                {'name': 'سكر', 'unit': 'كغ', 'quantity': 2, 'unit_price': 50}
            ],
        }
        body.update(overrides)
        return body

    def test_ten_lines_are_saved_once_with_correct_inventory_and_supplier_balance(self):
        lines = [{'name': f'مادة {i}', 'unit': 'كغ', 'quantity': i, 'unit_price': i * 10}
                 for i in range(1, 11)]
        payload = self.payload(lines, paid_amount=850, invoice_no='TEN-10')
        hooks = server.app.after_request_funcs[None]
        server.app.after_request_funcs[None] = [hook for hook in hooks if hook.__name__ != 'audit_successful_mutation']
        try:
            with patch.object(server, 'backup', return_value=None), patch.object(server, 'save', wraps=server.save) as save_spy:
                response = self.request(payload)
        finally:
            server.app.after_request_funcs[None] = hooks
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(save_spy.call_count, 1)
        data = server.load()
        self.assertEqual(len(data['materials']), 10)
        self.assertEqual(len(data['expenses']), 10)
        self.assertEqual(len(data['inventory_movements']), 10)
        self.assertEqual(len(data['purchase_invoices']), 1)
        self.assertEqual(len({row['purchase_invoice_id'] for row in data['materials']}), 1)
        self.assertEqual(sum(row['price'] for row in data['materials']), 3850)
        self.assertEqual(sum(row['paid_amount'] for row in data['materials']), 850)
        self.assertEqual([item['stock'] for item in data['inventory']], list(range(1, 11)))
        self.assertEqual(len(data['cash_movements']), 1)
        self.assertEqual(data['cash_movements'][0]['amount'], 850)
        summary = server.supplier_summary(data)[0]
        self.assertEqual(summary['purchase_total'], 3850)
        self.assertEqual(summary['paid_total'], 850)
        self.assertEqual(summary['due_total'], 3000)
        self.assertEqual(response.get_json()['invoice_no'], 'TEN-10')

    def test_invalid_line_leaves_every_collection_unchanged_and_does_not_save(self):
        payload = self.payload([
            {'name': 'صحيح', 'unit': 'كغ', 'quantity': 2, 'unit_price': 10},
            {'name': 'سطر فاشل', 'unit': '', 'quantity': 1, 'unit_price': 5},
        ])
        before = server.load()
        with patch.object(server, 'save', wraps=server.save) as save_spy:
            response = self.request(payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(save_spy.call_count, 0)
        after = server.load()
        for key in ('materials', 'expenses', 'inventory', 'inventory_movements',
                    'cash_movements', 'payment_movements', 'purchase_invoices'):
            self.assertEqual(after.get(key, []), before.get(key, []), key)
        self.assertFalse(after.get('purchase_invoice_requests'))

    def test_paid_due_and_all_three_payment_sources(self):
        sources = [('من الصندوق', 'cash'), ('من جيب المالك', 'owner'), ('شام كاش', 'sham')]
        for index, (source, kind) in enumerate(sources):
            payload = self.payload(
                [{'name': f'صنف {index}', 'unit': 'قطعة', 'quantity': 2, 'unit_price': 50}],
                idempotency_key=f'payment-{index}', invoice_no=f'PAY-{index}', paid_amount=25,
                payment_source=source,
            )
            response = self.request(payload)
            self.assertEqual(response.status_code, 201, response.get_json())
            self.assertEqual(response.get_json()['due_amount'], 75)
            data = server.load()
            invoice = data['purchase_invoices'][-1]
            self.assertEqual(invoice['payment'], 'نقدي' if kind == 'cash' else source)
            if kind == 'cash':
                movement = data['cash_movements'][-1]
                self.assertEqual(movement['amount'], 25)
                self.assertEqual(movement['channel'], 'cash')
            elif kind == 'owner':
                self.assertFalse(any(row.get('reference_id') == invoice['id'] for row in data['cash_movements']))
                self.assertFalse(any(row.get('reference_id') == invoice['id'] for row in data['payment_movements']))
            else:
                movement = data['payment_movements'][-1]
                self.assertEqual(movement['amount'], 25)
                self.assertEqual(movement['channel'], 'wallet/sham_cash')
                self.assertFalse(any(row.get('reference_id') == invoice['id'] for row in data['cash_movements']))
        data = server.load()
        self.assertEqual(server.supplier_summary(data)[0]['purchase_total'], 300)
        self.assertEqual(server.supplier_summary(data)[0]['paid_total'], 75)
        self.assertEqual(server.supplier_summary(data)[0]['due_total'], 225)

    def test_repeated_idempotency_key_returns_existing_invoice_without_effects(self):
        payload = self.payload(paid_amount=30)
        first = self.request(payload)
        second = self.request(payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.get_json()['already_processed'])
        data = server.load()
        self.assertEqual(len(data['materials']), 1)
        self.assertEqual(len(data['purchase_invoices']), 1)
        self.assertEqual(len(data['cash_movements']), 1)

    def test_future_date_bad_payment_and_cashier_are_rejected(self):
        from datetime import timedelta
        future = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(self.request(self.payload(purchase_date=future)).status_code, 400)
        self.assertEqual(self.request(self.payload(payment_source='بطاقة')).status_code, 400)
        self.set_role('cashier')
        self.assertIn(self.request(self.payload(idempotency_key='cashier')).status_code, (401, 403))
        self.assertEqual(server.load().get('materials', []), [])

    def test_page_exposes_multiline_invoice_controls_and_server_date_default(self):
        page = (Path(__file__).resolve().parents[1] / 'app' / 'raw_materials.html').read_text(encoding='utf-8')
        for required in ('invoiceSupplier', 'invoiceDate', 'invoiceNumber', 'purchaseInvoiceLines',
                         'invoiceTotal', 'invoicePaid', 'invoiceDue', 'invoicePaymentSource',
                         '/api/purchases/defaults', '/api/purchases/invoices', 'crypto.randomUUID'):
            self.assertIn(required, page)

    def test_purchase_default_date_uses_business_day_cutoff(self):
        data = server.load()
        data.setdefault('settings', {})['business_day_cutoff_hour'] = 2
        server.save(data)

        class FrozenDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 18, 1, 30, tzinfo=tz)

        with patch.object(server, 'datetime', FrozenDateTime), patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.get('/api/purchases/defaults')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['business_date'], '2026-12-17')

    def test_supervisor_can_read_purchase_date_but_cannot_create_invoice(self):
        self.set_role('supervisor')
        with patch.object(server, 'installation_license_valid', return_value=True):
            defaults = self.client.get('/api/purchases/defaults')
            invoice = self.client.post('/api/purchases/invoices', json=self.payload())
        self.assertEqual(defaults.status_code, 200)
        self.assertIn(invoice.status_code, (401, 403))


if __name__ == '__main__':
    unittest.main()
