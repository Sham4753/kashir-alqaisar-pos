import atexit
import copy
import json
import os
import sys
import tempfile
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


class PurchaseInvoiceVoidTests(unittest.TestCase):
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
        self.today = date.today().isoformat()
        self.yesterday = (date.today() - timedelta(days=1)).isoformat()
        initial = {
            'materials': [], 'suppliers': [{'id': 1, 'name': 'مورد اختبار'}],
            'supplier_payments': [], 'expenses': [], 'inventory': [],
            'inventory_movements': [], 'cash_movements': [], 'payment_movements': [],
            'audit_log': [], 'purchase_invoices': [],
            'settings': {'users': [{'username': 'manager', 'role': 'manager'},
                                  {'username': 'cashier', 'role': 'cashier'},
                                  {'username': 'supervisor', 'role': 'supervisor'}],
                         'commercial': {'setup_completed': True}},
        }
        Path(server.DATA_FILE).write_text(json.dumps(initial, ensure_ascii=False), encoding='utf-8')
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.role('manager')
        server.load()

    def tearDown(self):
        self.tmp.cleanup()

    def role(self, value):
        with self.client.session_transaction() as session:
            session['username'] = value
            session['role'] = value
            session['screen_locked'] = False

    def post_invoice(self, *, day=None, paid=0, payment='من الصندوق', key=None, no=None, quantity=2, price=50):
        body = {
            'idempotency_key': key or f'key-{payment}-{day or self.today}-{no or id(self)}',
            'supplier_id': 1, 'invoice_no': no or f'INV-{id(self)}',
            'purchase_date': day or self.today, 'paid_date': day or self.today,
            'paid_amount': paid, 'payment_source': payment,
            'lines': [{'name': 'سكر', 'unit': 'كغ', 'quantity': quantity, 'unit_price': price}],
        }
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.post('/api/purchases/invoices', json=body)
        self.assertIn(response.status_code, (201, 409), response.get_json())
        if response.status_code == 409:
            body['override_duplicate'] = True
            with patch.object(server, 'installation_license_valid', return_value=True):
                response = self.client.post('/api/purchases/invoices', json=body)
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()['invoice']

    def void(self, invoice_id, **extra):
        payload = {'reason': 'إدخال خاطئ', 'confirm': True}
        payload.update(extra)
        with patch.object(server, 'installation_license_valid', return_value=True):
            return self.client.post(f'/api/purchases/invoices/{invoice_id}/void', json=payload)

    def test_same_day_cash_void_is_net_zero_and_reduces_stock_and_due(self):
        invoice = self.post_invoice(paid=100, quantity=2, price=50)
        before = server.closing_count_report(server.load(), self.today)
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        after = server.closing_count_report(data, self.today)
        self.assertEqual(after['expected_cash'], 0)
        self.assertEqual(after['expenses']['purchases_total'], 0)
        self.assertEqual(server.supplier_summary(data)[0]['due_total'], 0)
        self.assertEqual(data['inventory'][0]['stock'], 0)
        self.assertEqual(len(data['cash_movements']), 2)
        self.assertEqual([m['direction'] for m in data['cash_movements']], ['out', 'in'])
        self.assertEqual(data['purchase_invoices'][0]['voided'], True)
        self.assertEqual(len(server.supplier_due_invoices(data, 1)), 0)

    def test_past_cash_void_freezes_yesterday_and_corrects_today(self):
        invoice = self.post_invoice(day=self.yesterday, paid=100, quantity=2, price=50)
        before_yesterday = server.closing_count_report(server.load(), self.yesterday)
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 409)
        self.assertTrue(response.get_json()['past_day_confirmation_required'])
        response = self.void(invoice['id'], confirm_past_day=True)
        self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        yesterday = server.closing_count_report(data, self.yesterday)
        today = server.closing_count_report(data, self.today)
        self.assertEqual(yesterday['expected_cash'], before_yesterday['expected_cash'])
        self.assertEqual(yesterday['expenses']['purchases_total'], 100)
        self.assertEqual(today['expected_cash'], 100)
        self.assertEqual(today['expenses']['purchases_total'], 0)
        self.assertEqual(data['cash_movements'][-1]['direction'], 'in')
        self.assertEqual(data['cash_movements'][-1]['reference_type'], 'purchase_invoice_void')

    def test_owner_and_sham_cash_reverse_only_the_original_non_cash_channel(self):
        for index, source in enumerate(('من جيب المالك', 'شام كاش')):
            invoice = self.post_invoice(paid=40, payment=source, key=f'channel-{index}', no=f'CHANNEL-{index}')
            response = self.void(invoice['id'])
            self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        self.assertEqual(len(data['cash_movements']), 0)
        self.assertEqual([m['direction'] for m in data['payment_movements']], ['out', 'in'])

    def test_due_invoice_void_has_no_reversal_movement(self):
        invoice = self.post_invoice(paid=0, key='due', no='DUE')
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        self.assertEqual(data['cash_movements'], [])
        self.assertEqual(data['payment_movements'], [])
        self.assertEqual(server.supplier_summary(data)[0]['due_total'], 0)

    def test_general_supplier_payment_blocks_void_and_preserves_payment(self):
        invoice = self.post_invoice(paid=0, key='general-payment', no='GENERAL-PAYMENT')
        with patch.object(server, 'installation_license_valid', return_value=True):
            payment = self.client.post('/api/suppliers/1/payments', json={
                'amount': 40, 'payment': 'نقدي', 'payment_date': self.today,
                'reference_no': 'PAY-40'
            })
        self.assertEqual(payment.status_code, 201, payment.get_json())
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 409)
        self.assertIn('دفعات السداد للمورد (40)', response.get_json()['error'])
        data = server.load()
        self.assertFalse(data['purchase_invoices'][0].get('voided'))
        self.assertEqual(server.supplier_summary(data)[0]['due_total'], 60)
        with patch.object(server, 'installation_license_valid', return_value=True):
            statement = self.client.get('/api/suppliers/1/statement').get_json()
        self.assertEqual(statement['balance'], 60)
        self.assertEqual(len(data['supplier_payments']), 1)

    def test_general_supplier_payment_can_be_allocated_to_other_invoice(self):
        first = self.post_invoice(paid=0, key='invoice-a', no='A', quantity=2, price=50)
        self.post_invoice(paid=0, key='invoice-b', no='B', quantity=2, price=50)
        with patch.object(server, 'installation_license_valid', return_value=True):
            payment = self.client.post('/api/suppliers/1/payments', json={
                'amount': 40, 'payment': 'نقدي', 'payment_date': self.today,
                'reference_no': 'PAY-40-B'
            })
        self.assertEqual(payment.status_code, 201, payment.get_json())
        response = self.void(first['id'])
        self.assertEqual(response.status_code, 200, response.get_json())
        data = server.load()
        self.assertEqual(server.supplier_summary(data)[0]['due_total'], 60)
        due = server.supplier_due_invoices(data, 1)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]['invoice_no'], 'B')
        self.assertEqual(due[0]['due_amount'], 60)

    def test_void_correction_is_present_in_v1_v2_and_same_day_print_text(self):
        invoice = self.post_invoice(day=self.yesterday, paid=100, key='report-correction', no='REPORT-CORRECTION')
        self.assertEqual(self.void(invoice['id']).status_code, 409)
        self.assertEqual(self.void(invoice['id'], confirm_past_day=True).status_code, 200)
        data = server.load()
        report = server.closing_count_report(data, self.today)
        daily = server.daily_items_report(data, self.today)
        self.assertEqual(report['purchase_void_correction_total'], 100)
        self.assertEqual(report['purchase_void_corrections'][0]['label'], 'تصحيح: إلغاء فاتورة مشتريات سابقة')
        self.assertEqual(daily['purchase_void_correction_total'], 100)
        self.assertIn('تصحيح: إلغاء فاتورة مشتريات سابقة', server.thermal_closing_count_structured(data, report))
        self.assertIn('تصحيح: إلغاء فاتورة مشتريات سابقة', server.thermal_daily_items_structured(data, daily))
        enriched = server.enriched_report_view(data, self.today, 'closing-count')
        self.assertEqual(enriched['purchase_void_correction_total'], 100)

        same_day = self.post_invoice(paid=50, key='same-day-void-line', no='SAME-DAY-VOID-LINE', price=25)
        self.assertEqual(self.void(same_day['id']).status_code, 200)
        same_day_report = server.closing_count_report(server.load(), self.today)
        self.assertEqual(same_day_report['voided_purchases_today_total'], 150)
        same_day_text = server.thermal_closing_count_structured(server.load(), same_day_report)
        self.assertIn('فواتير ملغاة اليوم', same_day_text)
        self.assertIn('تصحيح: إلغاء فاتورة مشتريات سابقة', same_day_text)

    def test_consumed_stock_and_linked_supplier_payment_are_rejected_without_changes(self):
        invoice = self.post_invoice(paid=20, key='stock', no='STOCK')
        data = server.load()
        data['inventory'][0]['stock'] = 1
        server.save(data)
        before = copy.deepcopy(server.load())
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 409)
        self.assertIn('المتاح', response.get_json()['error'])
        self.assertEqual(server.load()['purchase_invoices'][0].get('voided'), False)
        data = server.load()
        data['inventory'][0]['stock'] = 2
        data['supplier_payments'].append({'id': 1, 'supplier_id': 1, 'amount': 1,
                                          'purchase_invoice_id': invoice['id'], 'payment': 'نقدي'})
        server.save(data)
        response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 409)
        self.assertIn('دفعة السداد', response.get_json()['error'])
        current = server.load()
        self.assertFalse(current['purchase_invoices'][0].get('voided'))
        self.assertEqual(len(current['cash_movements']), len(before['cash_movements']))

    def test_void_is_idempotent_and_cashier_supervisor_are_forbidden(self):
        invoice = self.post_invoice(paid=10, key='idem', no='IDEM')
        first = self.void(invoice['id'])
        second = self.void(invoice['id'])
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.get_json()['already_voided'])
        self.assertEqual(len(server.load()['cash_movements']), 2)
        for role in ('cashier', 'supervisor'):
            self.role(role)
            response = self.void(invoice['id'])
            self.assertEqual(response.status_code, 403)

    def test_atomicity_when_inventory_movement_fails(self):
        invoice = self.post_invoice(paid=50, key='atomic', no='ATOMIC')
        before = copy.deepcopy(server.load())
        with patch.object(server, 'record_inventory_movement', side_effect=RuntimeError('injected failure')):
            response = self.void(invoice['id'])
        self.assertEqual(response.status_code, 500)
        after = server.load()
        self.assertEqual(after, before)

    def test_exact_number_duplicate_is_overridable_and_reports_audit(self):
        self.post_invoice(paid=0, key='dup-one', no='DUP')
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.post('/api/purchases/invoices', json={
                'idempotency_key': 'dup-two', 'supplier_id': 1, 'invoice_no': 'DUP',
                'purchase_date': self.today, 'paid_amount': 0, 'payment_source': 'من الصندوق',
                'lines': [{'name': 'سكر', 'unit': 'كغ', 'quantity': 1, 'unit_price': 50}],
            })
        self.assertEqual(response.status_code, 409)
        self.assertTrue(response.get_json()['duplicate_warning'])
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.post('/api/purchases/invoices', json={
                'idempotency_key': 'dup-two', 'supplier_id': 1, 'invoice_no': 'DUP',
                'purchase_date': self.today, 'paid_amount': 0, 'payment_source': 'من الصندوق',
                'override_duplicate': True,
                'lines': [{'name': 'سكر', 'unit': 'كغ', 'quantity': 1, 'unit_price': 50}],
            })
        self.assertEqual(response.status_code, 201)
        self.role('manager')
        invoice = server.load()['purchase_invoices'][-1]
        self.assertEqual(self.void(invoice['id']).status_code, 200)
        self.assertTrue(any(row.get('action') == 'purchase_invoice_void' for row in server.load()['audit_log']))


if __name__ == '__main__':
    unittest.main()
