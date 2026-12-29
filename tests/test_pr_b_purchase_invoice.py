import atexit
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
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

    def test_future_date_bad_payment_and_cashier_purchase_are_rejected(self):
        future = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(self.request(self.payload(purchase_date=future)).status_code, 400)
        self.assertEqual(self.request(self.payload(payment_source='بطاقة')).status_code, 400)
        self.set_role('cashier')
        response = self.request(self.payload(idempotency_key='cashier-future', purchase_date=future))
        self.assertEqual(response.status_code, 403)
        self.assertIn('تاريخ الشراء', response.get_json()['error'])
        self.assertEqual(server.load().get('materials', []), [])


    def test_cashier_purchase_dates_are_today_or_yesterday_only_in_both_routes(self):
        today = self.day
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        older = (date.today() - timedelta(days=2)).isoformat()
        future = (date.today() + timedelta(days=1)).isoformat()
        self.set_role('cashier')
        self.assertTrue(server._cashier_purchase_date_allowed(today))
        self.assertTrue(server._cashier_purchase_date_allowed(yesterday))
        self.assertFalse(server._cashier_purchase_date_allowed(older))
        self.assertFalse(server._cashier_purchase_date_allowed(future))
        for index, day in enumerate((today, yesterday)):
            response = self.request(self.payload(idempotency_key=f'cashier-date-ok-{index}',
                                                 invoice_no=f'CASHIER-OK-{index}', purchase_date=day,
                                                 paid_date=day))
            self.assertEqual(response.status_code, 201, response.get_json())
        for index, day in enumerate((older, future)):
            response = self.request(self.payload(idempotency_key=f'cashier-date-bad-{index}',
                                                 invoice_no=f'CASHIER-BAD-{index}', purchase_date=day))
            self.assertEqual(response.status_code, 403, response.get_json())
            self.assertIn('تاريخ الشراء', response.get_json()['error'])
            response = self.request(self.payload(idempotency_key=f'cashier-paid-date-bad-{index}',
                                                 invoice_no=f'CASHIER-PAID-BAD-{index}', paid_date=day))
            self.assertEqual(response.status_code, 403, response.get_json())
            self.assertIn('تاريخ الدفع', response.get_json()['error'])

    def test_cashier_can_buy_single_material_only_from_cash_or_as_due(self):
        self.set_role('cashier')
        hooks = server.app.after_request_funcs[None]
        server.app.after_request_funcs[None] = [hook for hook in hooks if hook.__name__ != 'audit_successful_mutation']
        try:
            with patch.object(server, 'installation_license_valid', return_value=True), patch.object(server, 'backup', return_value=None):
                cash = self.client.post('/api/materials', json={
                    'name': 'شراء كاشير نقدي', 'unit': 'قطعة', 'quantity': 1, 'price': 40,
                    'paid_amount': 40, 'payment': 'من الصندوق', 'purchase_date': self.day,
                    'supplier_id': 1})
                due = self.client.post('/api/materials', json={
                    'name': 'شراء كاشير آجل', 'unit': 'قطعة', 'quantity': 1, 'price': 60,
                    'paid_amount': 0, 'payment': 'من الصندوق', 'purchase_date': self.day,
                    'supplier_id': 1})
        finally:
            server.app.after_request_funcs[None] = hooks
        self.assertEqual(cash.status_code, 200, cash.get_json())
        self.assertEqual(due.status_code, 200, due.get_json())
        data = server.load()
        self.assertEqual(data['materials'][-2]['created_by'], 'cashier')
        self.assertEqual(data['materials'][-2]['created_by_role'], 'cashier')
        self.assertEqual(data['materials'][-1]['created_by_role'], 'cashier')
        self.assertEqual(data['expenses'][-2]['created_by_role'], 'cashier')
        self.assertEqual(data['expenses'][-1]['created_by_role'], 'cashier')
        self.assertEqual(len(data['cash_movements']), 1)
        self.assertEqual(data['cash_movements'][0]['amount'], 40)
        self.assertEqual(data['materials'][-1]['paid_amount'], 0)

    def test_cashier_single_purchase_rejects_old_or_future_purchase_and_paid_dates(self):
        today = server.business_date(data=server.load())
        older = (date.fromisoformat(today) - timedelta(days=2)).isoformat()
        future = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
        self.set_role('cashier')
        with patch.object(server, 'installation_license_valid', return_value=True), patch.object(server, 'backup', return_value=None):
            for field, error_label in (('purchase_date', 'تاريخ الشراء'), ('paid_date', 'تاريخ الدفع')):
                for invalid_day in (older, future):
                    payload = {
                        'name': 'شراء بتأريخ ممنوع', 'unit': 'قطعة', 'quantity': 1, 'price': 10,
                        'paid_amount': 10, 'payment': 'من الصندوق',
                        'purchase_date': today, 'paid_date': today,
                    }
                    payload[field] = invalid_day
                    response = self.client.post('/api/materials', json=payload)
                    self.assertEqual(response.status_code, 403, response.get_json())
                    self.assertIn(error_label, response.get_json()['error'])
        self.assertEqual(server.load().get('materials', []), [])

    def test_cashier_owner_and_sham_cash_are_blocked_for_single_and_multi_line_purchase(self):
        self.set_role('cashier')
        for index, source in enumerate(('من جيب المالك', 'شام كاش')):
            with patch.object(server, 'installation_license_valid', return_value=True):
                single = self.client.post('/api/materials', json={
                'name': f'محظور {index}', 'unit': 'قطعة', 'quantity': 1, 'price': 10,
                'paid_amount': 0, 'payment': source, 'purchase_date': self.day})
            invoice = self.request(self.payload(idempotency_key=f'blocked-source-{index}',
                                                invoice_no=f'BLOCKED-{index}', payment_source=source,
                                                paid_amount=0))
            for response in (single, invoice):
                self.assertEqual(response.status_code, 403, response.get_json())
                self.assertIn('الكاشير', response.get_json()['error'])
        data = server.load()
        self.assertEqual(data.get('materials', []), [])
        self.assertEqual(data.get('purchase_invoices', []), [])

    def test_cashier_may_use_cash_or_due_but_never_finance_owner_or_sham(self):
        self.set_role('cashier')
        with patch.object(server, 'backup', return_value=None):
            cash = self.request(self.payload(idempotency_key='cashier-cash', invoice_no='CASHIER-CASH',
                                             paid_amount=25, payment_source='من الصندوق'))
            debt = self.request(self.payload(idempotency_key='cashier-debt', invoice_no='CASHIER-DEBT',
                                             paid_amount=0, payment_source='من الصندوق'))
        self.assertEqual(cash.status_code, 201, cash.get_json())
        self.assertEqual(debt.status_code, 201, debt.get_json())
        data = server.load()
        invoices = data['purchase_invoices']
        self.assertEqual(invoices[0]['created_by'], 'cashier')
        self.assertEqual(invoices[0]['created_by_role'], 'cashier')
        self.assertEqual(invoices[1]['created_by_role'], 'cashier')
        self.assertEqual(len(data['cash_movements']), 1)
        self.assertEqual(data['cash_movements'][0]['amount'], 25)
        self.assertEqual(data['cash_movements'][0]['direction'], 'out')
        self.assertEqual(invoices[0]['paid_amount'], 25)
        self.assertEqual(invoices[1]['paid_amount'], 0)
        self.assertEqual(invoices[1]['due_amount'], 100)
        self.assertEqual(server.closing_count_report(data, self.day)['expected_cash'], -25)

    def test_cashier_explicitly_forbidden_on_all_other_supplier_and_inventory_routes(self):
        self.set_role('cashier')
        requests = [
            ('get', '/api/materials'),
            ('get', '/api/suppliers/1/payments'),
            ('get', '/api/suppliers/due-invoices'),
            ('get', '/api/suppliers/1/statement'),
            ('post', '/api/suppliers/1/payments', {'amount': 1}),
            ('post', '/api/suppliers', {'name': 'مورد ممنوع'}),
            ('put', '/api/suppliers/1', {'name': 'تعديل ممنوع'}),
            ('delete', '/api/suppliers/1'),
            ('put', '/api/materials/1', {'name': 'تعديل ممنوع'}),
            ('delete', '/api/materials/1'),
            ('post', '/api/materials/1/receive'),
            ('post', '/api/purchases/invoices/1/void', {'reason': 'إلغاء ممنوع'}),
            ('get', '/api/settings/business-day-cutoff'),
            ('post', '/api/settings/business-day-cutoff', {'business_day_cutoff_hour': 2}),
        ]
        for item in requests:
            method, path, *body = item
            kwargs = {'json': body[0]} if body else {}
            with patch.object(server, 'installation_license_valid', return_value=True):
                response = getattr(self.client, method)(path, **kwargs)
            self.assertEqual(response.status_code, 403, f'{method.upper()} {path}: {response.get_json()}')
        # Explicitly allowed reads/writes still work for the cashier.
        with patch.object(server, 'installation_license_valid', return_value=True):
            self.assertEqual(self.client.get('/api/purchases/defaults').status_code, 200)
        with patch.object(server, 'installation_license_valid', return_value=True):
            self.assertEqual(self.client.get('/api/suppliers').status_code, 200)

    def test_cashier_options_return_only_name_unit_and_last_unit_price(self):
        self.request(self.payload(invoice_no='OPTIONS-1', idempotency_key='options-1',
                                  lines=[{'name': 'سكر', 'unit': 'كغ', 'quantity': 2, 'unit_price': 50}],
                                  paid_amount=0))
        self.request(self.payload(invoice_no='OPTIONS-2', idempotency_key='options-2',
                                  lines=[{'name': 'سكر', 'unit': 'كغ', 'quantity': 2, 'unit_price': 70}],
                                  paid_amount=0))
        self.set_role('cashier')
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.get('/api/materials/cashier-options')
        self.assertEqual(response.status_code, 200)
        rows = response.get_json()['materials']
        self.assertEqual(rows, [{'name': 'سكر', 'unit': 'كغ', 'last_unit_price': 70.0, 'last_supplier_id': 1}])
        self.assertEqual(set(rows[0]), {'name', 'unit', 'last_unit_price', 'last_supplier_id'})
        with patch.object(server, 'installation_license_valid', return_value=True):
            self.assertEqual(self.client.get('/api/materials/price-history').status_code, 403)

    def test_cashier_direct_page_access_matches_hidden_navigation(self):
        self.set_role('cashier')
        self.assertEqual(self.client.get('/raw_materials.html').status_code, 200)
        for page in ('qr_menu.html', 'analytics.html', 'inventory_center.html',
                     'manager_ops.html', 'settings.html'):
            response = self.client.get('/' + page)
            self.assertEqual(response.status_code, 302, page)
            self.assertIn('/login.html', response.location, page)


    def test_cashier_mobile_pwa_entrypoint_is_allowed_but_not_navigation_link(self):
        self.set_role('cashier')
        response = self.client.get('/mobile.html')
        self.assertEqual(response.status_code, 200)
        navigation = (Path(__file__).resolve().parents[1] / 'app' / 'navigation.js').read_text(encoding='utf-8')
        self.assertIn("{ href: 'mobile.html', label: 'بوابة الجوال', roles: ['supervisor', 'manager'] }", navigation)

    def test_quick_invoice_matches_manual_material_for_cash_inventory_and_reports(self):
        payload = self.payload(invoice_no='PARITY-INVOICE', idempotency_key='parity-invoice',
                               paid_amount=40,
                               lines=[{'name': 'زيت', 'unit': 'لتر', 'quantity': 2, 'unit_price': 20}])
        self.assertEqual(self.request(payload).status_code, 201)
        quick = server.load()
        quick_snapshot = {
            key: [{field: row.get(field) for field in ('name', 'unit', 'quantity', 'price', 'amount', 'direction')}
                  for row in quick.get(key, [])]
            for key in ('materials', 'inventory', 'inventory_movements', 'cash_movements', 'expenses', 'purchase_invoices')
        }
        quick_report = server.closing_count_report(quick, self.day)

        self.tearDown()
        self.setUp()
        with patch.object(server, 'installation_license_valid', return_value=True):
            manual = self.client.post('/api/materials', json={
                'name': 'زيت', 'unit': 'لتر', 'quantity': 2, 'price': 40,
                'paid_amount': 40, 'payment': 'من الصندوق', 'purchase_date': self.day,
                'supplier_id': 1, 'invoice_no': 'PARITY-MANUAL'})
        self.assertIn(manual.status_code, (200, 201), manual.get_json())
        manual_data = server.load()
        manual_snapshot = {
            key: [{field: row.get(field) for field in ('name', 'unit', 'quantity', 'price', 'amount', 'direction')}
                  for row in manual_data.get(key, [])]
            for key in ('materials', 'inventory', 'inventory_movements', 'cash_movements', 'expenses', 'purchase_invoices')
        }
        manual_report = server.closing_count_report(manual_data, self.day)
        for key in ('materials', 'inventory', 'inventory_movements', 'cash_movements'):
            self.assertEqual(quick_snapshot[key], manual_snapshot[key], key)
        self.assertEqual(quick_report['expected_cash'], manual_report['expected_cash'])
        self.assertEqual(server.supplier_summary(quick)[0]['purchase_total'],
                         server.supplier_summary(manual_data)[0]['purchase_total'])

    def test_manager_can_record_owner_and_sham_sources_without_cashier_restrictions(self):
        self.set_role('manager')
        for index, source in enumerate(('من جيب المالك', 'شام كاش')):
            with patch.object(server, 'backup', return_value=None):
                response = self.request(self.payload(idempotency_key=f'manager-source-{index}',
                                                     invoice_no=f'MANAGER-{index}', payment_source=source,
                                                     paid_amount=10))
            self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(len(server.load()['purchase_invoices']), 2)

    def test_manager_material_log_displays_purchase_actor_and_role(self):
        page = (Path(__file__).resolve().parents[1] / 'app' / 'raw_materials.html').read_text(encoding='utf-8')
        self.assertIn('m.created_by', page)
        self.assertIn('m.created_by_role', page)
        self.assertIn('سجّله:', page)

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


    def test_daily_purchases_on_account_uses_remaining_line_balance(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        data = server.load()
        data['materials'] = [{'id': 1, 'name': 'سطر أول', 'price': 30000, 'paid_amount': 20000,
                              'purchase_date': yesterday, 'supplier_id': 1},
                             {'id': 2, 'name': 'سطر ثان', 'price': 26502.5, 'paid_amount': 0,
                              'purchase_date': yesterday, 'supplier_id': 1}]
        data['expenses'] = []
        self.assertEqual(server._daily_expense_totals(data, yesterday)['purchases_on_account'], 36502.5)

    def test_owner_paid_invoice_is_reported_without_cash_out(self):
        response = self.request(self.payload(
            [{'name': 'مالك', 'unit': 'كغ', 'quantity': 1, 'unit_price': 300}],
            paid_amount=300, payment_source='من جيب المالك', invoice_no='OWNER-1'))
        self.assertEqual(response.status_code, 201, response.get_json())
        data = server.load()
        report = server.closing_count_report(data, self.day)
        self.assertEqual(report['purchases_paid_owner'], 300)
        self.assertEqual(report['owner_pocket_supplier_payments'], 300)
        self.assertEqual(report['expected_cash'], 0)
        self.assertEqual(data['cash_movements'], [])

    def test_ten_line_invoice_is_one_due_row_and_one_fifo_payment_closes_it(self):
        lines = [{'name': f'تجميع {i}', 'unit': 'كغ', 'quantity': 1, 'unit_price': 10} for i in range(10)]
        response = self.request(self.payload(lines, paid_amount=0, invoice_no='GROUP-10', idempotency_key='group-10'))
        self.assertEqual(response.status_code, 201, response.get_json())
        due = server.supplier_due_invoices(server.load(), 1)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]['line_count'], 10)
        self.assertEqual(due[0]['total'], 100)
        with patch.object(server, 'installation_license_valid', return_value=True):
            payment = self.client.post('/api/suppliers/1/payments', json={
                'amount': 100, 'payment': 'من جيب المالك', 'payment_date': self.day, 'reference_no': 'GROUP-PAY'})
        self.assertEqual(payment.status_code, 201, payment.get_json())
        self.assertEqual(server.supplier_due_invoices(server.load(), 1), [])

    def test_invoice_yesterday_uses_purchase_date_for_receipt_and_inventory_movement(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        response = self.request(self.payload(
            [{'name': 'مؤرخ', 'unit': 'كغ', 'quantity': 2, 'unit_price': 25}],
            purchase_date=yesterday, invoice_no='YESTERDAY', idempotency_key='yesterday'))
        self.assertEqual(response.status_code, 201, response.get_json())
        data = server.load()
        self.assertTrue(data['materials'][0]['received_at'].startswith(yesterday))
        self.assertTrue(data['inventory_movements'][0]['timestamp'].startswith(yesterday))

    def test_paid_date_follows_money_out_date_not_invoice_date(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        sources = [('من الصندوق', 'purchases_paid_cash'),
                   ('من جيب المالك', 'purchases_paid_owner'),
                   ('شام كاش', 'purchases_paid_sham_cash')]
        for index, (source, report_key) in enumerate(sources):
            before_cash = server.closing_count_report(server.load(), self.day)['expected_cash']
            response = self.request(self.payload(
                [{'name': f'تاريخ الدفع {index}', 'unit': 'قطعة', 'quantity': 1, 'unit_price': 25}],
                purchase_date=yesterday, paid_amount=25, payment_source=source,
                invoice_no=f'PAID-DATE-{index}', idempotency_key=f'paid-date-{index}'))
            self.assertEqual(response.status_code, 201, response.get_json())
            data = server.load()
            self.assertEqual(data['materials'][-1]['paid_date'], self.day)
            self.assertEqual(data['purchase_invoices'][-1]['paid_date'], self.day)
            self.assertEqual(server._daily_expense_totals(data, yesterday)[report_key], 0)
            self.assertEqual(server._daily_expense_totals(data, self.day)[report_key], 25)
            if source == 'من الصندوق':
                self.assertEqual(server.closing_count_report(data, self.day)['expected_cash'], before_cash - 25)
                self.assertEqual(server.business_date(data['cash_movements'][-1]['timestamp'], data), self.day)
            elif source == 'شام كاش':
                self.assertEqual(server.business_date(data['payment_movements'][-1]['timestamp'], data), self.day)

    def test_supplier_statement_is_chronological_and_matches_summary_balance(self):
        self.request(self.payload([{'name': 'كشف', 'unit': 'كغ', 'quantity': 1, 'unit_price': 100}],
                                  paid_amount=20, invoice_no='STAT-1'))
        with patch.object(server, 'installation_license_valid', return_value=True):
            payment = self.client.post('/api/suppliers/1/payments', json={
                'amount': 30, 'payment': 'من جيب المالك', 'payment_date': self.day, 'reference_no': 'STAT-PAY'})
        self.assertEqual(payment.status_code, 201, payment.get_json())
        with patch.object(server, 'installation_license_valid', return_value=True):
            response = self.client.get('/api/suppliers/1/statement')
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['type'] for row in body['entries']], ['invoice', 'payment'])
        self.assertEqual(body['balance'], server.supplier_summary(server.load())[0]['due_total'])
        self.assertEqual(body['balance'], 50)

    def test_manual_material_and_expense_support_owner_and_sham_cash_sources(self):
        with patch.object(server, 'installation_license_valid', return_value=True):
            material = self.client.post('/api/materials', json={
                'name': 'مصدر', 'unit': 'قطعة', 'quantity': 1, 'price': 40, 'paid_amount': 40,
                'supplier_id': 1, 'payment': 'من جيب المالك', 'purchase_date': self.day})
            expense = self.client.post('/api/expenses', json={'note': 'مصروف شام', 'amount': 15, 'payment': 'شام كاش'})
        self.assertEqual(expense.status_code, 201, expense.get_json())
        data = server.load()
        self.assertFalse(any(row.get('reference_type') == 'material_purchase' for row in data['cash_movements']))
        self.assertTrue(any(row.get('reference_type') == 'expense' and row.get('channel') == 'wallet/sham_cash' for row in data['payment_movements']))

    def test_cashier_quick_expense_is_cash_only_and_limited_to_today_or_yesterday(self):
        today = server.business_date(data=server.load())
        yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        older = (date.fromisoformat(today) - timedelta(days=2)).isoformat()
        self.set_role('cashier')
        hooks = server.app.after_request_funcs[None]
        server.app.after_request_funcs[None] = [hook for hook in hooks if hook.__name__ != 'audit_successful_mutation']
        try:
            with patch.object(server, 'backup', return_value=None), patch.object(server, 'installation_license_valid', return_value=True):
                cash = self.client.post('/api/expenses', json={
                    'note': 'غاز من الصندوق', 'amount': 201, 'category': 'غاز',
                    'payment': 'من الصندوق', 'date': today})
                yesterday_cash = self.client.post('/api/expenses', json={
                    'note': 'ماء من الصندوق', 'amount': 20, 'category': 'ماء',
                    'payment': 'من الصندوق', 'date': yesterday})
                owner = self.client.post('/api/expenses', json={
                    'note': 'مصروف من المالك', 'amount': 3, 'category': 'أخرى',
                    'payment': 'من جيب المالك', 'date': today})
                old = self.client.post('/api/expenses', json={
                    'note': 'مصروف قديم', 'amount': 4, 'category': 'أخرى',
                    'payment': 'من الصندوق', 'date': older})
                listed = self.client.get('/api/expenses')
                deleted = self.client.delete(f"/api/expenses/{cash.get_json()['expense']['id']}")
        finally:
            server.app.after_request_funcs[None] = hooks
        self.assertEqual(cash.status_code, 201, cash.get_json())
        self.assertEqual(yesterday_cash.status_code, 201, yesterday_cash.get_json())
        self.assertEqual(owner.status_code, 403, owner.get_json())
        self.assertEqual(old.status_code, 403, old.get_json())
        self.assertIn('تاريخ المصروف', old.get_json()['error'])
        self.assertEqual(listed.status_code, 403)
        self.assertEqual(deleted.status_code, 403)

    def test_quick_expense_category_and_source_breakdown_is_display_only_on_closing_reports(self):
        day = server.business_date(data=server.load())
        hooks = server.app.after_request_funcs[None]
        server.app.after_request_funcs[None] = [hook for hook in hooks if hook.__name__ != 'audit_successful_mutation']
        try:
            with patch.object(server, 'backup', return_value=None), patch.object(server, 'installation_license_valid', return_value=True):
                purchase = self.request(self.payload(
                    [{'name': 'شراء نقدي للتقرير', 'unit': 'قطعة', 'quantity': 1, 'unit_price': 30000}],
                    paid_amount=30000, purchase_date=day, invoice_no='EXPENSE-REPORT-30K',
                    idempotency_key='expense-report-30k'))
                for index, (note, amount, category, payment) in enumerate((
                    ('غاز', 20000, 'غاز', 'من الصندوق'),
                    ('ماء', 5000, 'ماء', 'من الصندوق'),
                    ('مصروف من المالك', 3000, 'أخرى', 'من جيب المالك'),
                    ('مصروف شام كاش', 4000, 'أخرى', 'شام كاش'),
                )):
                    response = self.client.post('/api/expenses', json={
                        'note': note, 'amount': amount, 'category': category,
                        'payment': payment, 'date': day})
                    self.assertEqual(response.status_code, 201, response.get_json())
        finally:
            server.app.after_request_funcs[None] = hooks
        self.assertEqual(purchase.status_code, 201, purchase.get_json())

        data = server.load()
        before_financials = server.closing_count_report(data, day)
        self.assertEqual(before_financials['cash_out'], 55000)
        self.assertEqual(before_financials['expenses']['other_expenses_total'], 32000)
        category_totals = before_financials['other_expenses_by_category']
        self.assertEqual(category_totals['غاز'], 20000)
        self.assertEqual(category_totals['ماء'], 5000)
        self.assertEqual(category_totals['أخرى'], 7000)
        self.assertEqual(sum(category_totals.values()), before_financials['expenses']['other_expenses_total'])
        self.assertEqual(before_financials['other_expenses_paid_cash'], 25000)
        self.assertEqual(before_financials['other_expenses_paid_owner'], 3000)
        self.assertEqual(before_financials['other_expenses_paid_sham_cash'], 4000)
        self.assertEqual(before_financials['net_total'], -62000)

        data['settings']['printer'] = {
            'connection_mode': 'network', 'network_host': '127.0.0.1',
            'network_port': 9100, 'paper_width': 58,
            'auto_print_receipt': False, 'auto_print_kitchen': False,
        }
        server.save(data)
        for path in ('/api/reports/closing-count', '/api/reports/closing-count/v2'):
            with patch.object(server, 'installation_license_valid', return_value=True):
                response = self.client.get(path + '?date=' + day)
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()['other_expenses_by_category'], category_totals)

        with patch.object(server, 'submit_network_raw_print', return_value={
            'ok': True, 'status': 'submitted', 'message': 'test print', 'job_id': 'quick-expense-print',
        }) as submit, patch.object(server, 'installation_license_valid', return_value=True):
            printed = []
            for path in ('/api/printer/closing-count/print', '/api/printer/closing-count/v2/print'):
                response = self.client.post(path, json={'date': day})
                self.assertEqual(response.status_code, 200, response.get_json())
                printed.append(submit.call_args.args[2])
        expected_labels = (
            'مصاريف — غاز', 'مصاريف — ماء', 'مصاريف — أخرى',
            'مصاريف دُفعت من الصندوق', 'مصاريف دُفعت من جيب المالك', 'مصاريف دُفعت بشام كاش',
        )
        for preview in printed:
            for label in expected_labels:
                self.assertIn(label, preview)
            self.assertIn('20,000', preview)
            self.assertIn('5,000', preview)
            self.assertIn('7,000', preview)
            self.assertIn('25,000', preview)
            self.assertIn('3,000', preview)
            self.assertIn('4,000', preview)


if __name__ == '__main__':
    unittest.main()
