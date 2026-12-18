import json
import atexit
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP_DIR))
TEST_VAULT = tempfile.TemporaryDirectory()
atexit.register(TEST_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = TEST_VAULT.name
import server  # noqa: E402


class DailyItemsReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        vault = Path(self.temp.name)
        server.VAULT_DIR = str(vault)
        server.DATA_FILE = str(vault / 'data.json')
        server.DATABASE_FILE = str(vault / 'caesar.sqlite3')
        server.FLASH_BACKUP = str(vault / 'data_backup.json')
        server.BACKUP_DIR = str(vault / 'backups')
        server.COLD_ARCHIVE_DIR = str(vault / 'archive_cold')
        Path(server.BACKUP_DIR).mkdir(parents=True, exist_ok=True)
        Path(server.COLD_ARCHIVE_DIR).mkdir(parents=True, exist_ok=True)
        fixture = {
            'orders': [], 'orders_archive': [], 'order_counter': 0,
            'settings': {
                'restaurant': {'name': 'مطعم الاختبار'},
                'commercial': {'setup_completed': True},
                'currency': 'SYP',
                'printer': {
                    'connection_mode': 'network', 'network_host': '127.0.0.1', 'network_port': 9100,
                    'paper_width': 58, 'auto_print_receipt': False, 'auto_print_kitchen': False,
                },
                'users': [
                    {'username': 'manager', 'role': 'manager'},
                    {'username': 'cashier', 'role': 'cashier'},
                    {'username': 'supervisor', 'role': 'supervisor'},
                ],
            },
            'employees': [{'id': 1, 'name': 'موظف اختبار', 'salary': 9000}],
            'expenses': [],
        }
        Path(server.DATA_FILE).write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.set_role('manager')
        self.today = datetime.now().strftime('%Y-%m-%d')
        self.seed_orders()

    def tearDown(self):
        server.PRINT_QUEUE.join()
        self.temp.cleanup()

    def set_role(self, role):
        with self.client.session_transaction() as session:
            session['username'] = role
            session['role'] = role
            session['screen_locked'] = False

    def request_api(self, method, *args, **kwargs):
        with patch.object(server, 'installation_license_valid', return_value=True):
            return getattr(self.client, method)(*args, **kwargs)

    def seed_orders(self):
        data = server.load()
        stamp = self.today + 'T12:00:00'
        data['orders'] = [
            {'id': 'ORD-0001', 'timestamp': stamp, 'items': [
                {'name': 'فروجة', 'price': 50, 'quantity': 2},
            ], 'total': 100, 'payment': 'شام كاش', 'sham_cash_amount': 100,
                'sham_cash_reference': 'WALLET-100'},
            {'id': 'ORD-0003', 'timestamp': stamp, 'voided': True, 'items': [
                {'name': 'كريسبي ملغى', 'price': 100, 'quantity': 4},
            ], 'total': 400},
            {'id': 'ORD-0004', 'timestamp': stamp, 'type': 'تسديد دين',
             'accounting_type': 'debt_payment', 'items': [
                 {'name': 'تسديد دين', 'price': 1000, 'quantity': 1},
             ], 'total': 1000},
            {'id': 'ORD-0005', 'timestamp': stamp, 'subtotal': 200, 'discount_total': 50,
             'rounding_adjustment': 5,
             'items': [{'name': 'كريسبي', 'price': 100, 'quantity': 2}], 'total': 155},
        ]
        data['orders_archive'] = [
            {'id': 'ORD-0002', 'timestamp': stamp, 'items': [
                {'name': 'فروجة', 'price': 50, 'quantity': 1},
                {'name': 'فروجة', 'price': 60, 'quantity': 1},
                {'name': 'شاورما دبل', 'price': 80, 'quantity': 3},
            ], 'total': 350},
        ]
        data['expenses'] = [
            {'id': 1, 'material_id': 10, 'amount': 300, 'amount_base': 100,
             'date': stamp, 'payment': 'نقدي'},
            {'id': 2, 'employee_id': 1, 'amount': 40, 'amount_base': 40,
             'date': stamp, 'category': 'رواتب'},
            {'id': 3, 'amount': 80, 'amount_base': 20, 'date': stamp,
             'category': 'كهرباء'},
            {'id': 4, 'material_id': 11, 'amount': 700, 'amount_base': 700,
             'date': stamp, 'voided': True},
            {'id': 5, 'employee_id': 1, 'amount': 90, 'amount_base': 90,
             'date': stamp, 'voided': True},
            {'id': 6, 'material_id': 12, 'amount': 200, 'amount_base': 200,
             'date': stamp, 'is_reversal': True},
            {'id': 7, 'amount': 50, 'amount_base': -50, 'date': stamp},
            {'id': 8, 'material_id': 13, 'amount': 999, 'amount_base': 999,
             'date': '2020-01-01T09:00:00'},
        ]
        server.save(data, ['ORD-0001', 'ORD-0002', 'ORD-0003', 'ORD-0004', 'ORD-0005'])

    def test_report_aggregates_live_and_archived_sales_and_excludes_voids_and_debt(self):
        response = self.request_api('get', '/api/reports/daily-items?date=' + self.today)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['currency'], 'SYP')
        self.assertEqual(body['item_count'], 3)
        rows = {row['name']: row for row in body['items']}
        self.assertEqual(rows['فروجة']['quantity'], 4)
        self.assertEqual(rows['شاورما دبل']['quantity'], 3)
        self.assertEqual(rows['كريسبي']['quantity'], 2)
        self.assertEqual(body['quantity_total'], 9)
        self.assertEqual(body['sales_total'], 605)
        self.assertEqual(body['sales_total_base'], 605)
        self.assertEqual(body['purchases_total'], 100)
        self.assertEqual(body['payroll_total'], 40)
        self.assertEqual(body['other_expenses_total'], 20)
        self.assertEqual(body['net_total'], 445)
        self.assertEqual(body['sham_cash_total'], 100)
        self.assertNotIn('price', rows['كريسبي'])
        self.assertNotIn('كريسبي ملغى', rows)
        self.assertNotIn('تسديد دين', rows)

    def test_day_without_expenses_has_zero_cost_totals_and_net_equals_sales(self):
        data = server.load()
        data['expenses'] = []
        server.save(data)
        response = self.request_api('get', '/api/reports/daily-items?date=' + self.today)
        self.assertEqual(response.status_code, 200)
        report = response.get_json()
        self.assertEqual(report['purchases_total'], 0)
        self.assertEqual(report['payroll_total'], 0)
        self.assertEqual(report['other_expenses_total'], 0)
        self.assertEqual(report['sales_total'], 605)
        self.assertEqual(report['net_total'], 605)

    def test_end_of_day_totals_use_paid_base_expenses_without_double_counting(self):
        data = server.load()
        data['expenses'] = [
            {'id': 1, 'date': self.today, 'amount': 30, 'amount_base': 30,
             'material_id': 7, 'category': 'مشتريات مواد'},
            {'id': 2, 'date': self.today, 'amount': 12, 'amount_base': 12,
             'employee_id': 4, 'category': 'راتب/سلفة'},
            {'id': 3, 'date': self.today, 'amount': 8, 'amount_base': 8,
             'category': 'مصروف تشغيلي'},
            {'id': 4, 'date': self.today, 'amount': 500, 'amount_base': 500,
             'category': 'مشتريات مواد', 'voided': True},
        ]
        data['cash_movements'] = [{'timestamp': self.today + 'T13:00:00', 'direction': 'in',
                                   'reference_type': 'expense_void', 'amount': 500, 'amount_base': 500}]
        server.save(data)
        report = server.daily_items_report(server.load(), self.today)
        self.assertEqual(report['sales_total_base'], 605)
        self.assertEqual(report['purchases_total'], 30)
        self.assertEqual(report['payroll_total'], 12)
        self.assertEqual(report['other_expenses_total'], 8)
        self.assertEqual(report['net_total'], 555)

    def test_day_without_sales_or_expenses_has_zero_purchase_and_net(self):
        tomorrow = (datetime.strptime(self.today, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
        report = server.daily_items_report(server.load(), tomorrow)
        self.assertEqual(report['sales_total_base'], 0)
        self.assertEqual(report['purchases_total'], 0)
        self.assertEqual(report['payroll_total'], 0)
        self.assertEqual(report['other_expenses_total'], 0)
        self.assertEqual(report['net_total'], 0)

    def test_daily_report_endpoints_are_manager_only(self):
        for role in ('cashier', 'supervisor'):
            self.set_role(role)
            with self.subTest(role=role):
                get_response = self.request_api('get', '/api/reports/daily-items')
                self.assertEqual(get_response.status_code, 403)
                post_response = self.request_api('post', '/api/printer/daily-report/print', json={'date': self.today})
                self.assertEqual(post_response.status_code, 403)
        self.set_role('manager')
        response = self.request_api('get', '/api/reports/daily-items?date=not-a-date')
        self.assertEqual(response.status_code, 400)

    def test_manual_print_for_previous_day_uses_only_that_day_and_prints_date(self):
        previous_day = (datetime.strptime(self.today, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        data = server.load()
        data['orders'] = [
            {'id': 'ORD-PREVIOUS', 'timestamp': previous_day + 'T23:00:00', 'total': 75,
             'items': [{'name': 'صنف الأمس', 'price': 75, 'quantity': 1}]},
            {'id': 'ORD-TODAY', 'timestamp': self.today + 'T12:00:00', 'total': 999,
             'items': [{'name': 'صنف اليوم', 'price': 999, 'quantity': 1}]},
        ]
        data['orders_archive'] = []
        data['expenses'] = []
        server.save(data)
        with patch.object(server, 'submit_network_raw_print', return_value={
            'ok': True, 'status': 'submitted', 'message': 'test print', 'job_id': 'test-job',
        }) as submit:
            response = self.request_api('post', '/api/printer/daily-report/print', json={'date': previous_day})
        self.assertEqual(response.status_code, 200)
        report = response.get_json()['report']
        self.assertEqual(report['date'], previous_day)
        self.assertEqual(report['sales_total'], 75)
        self.assertEqual([row['name'] for row in report['items']], ['صنف الأمس'])
        commands = [line[1:].split(server.RECEIPT_US) for line in submit.call_args.args[2].splitlines()]
        printed_lines = [parts[1] for parts in commands if parts[0] == 'C']
        self.assertEqual(printed_lines[:2], ['تقرير آخر النهار', 'التاريخ: ' + previous_day])
        with patch.object(server, 'submit_network_raw_print', return_value={
            'ok': True, 'status': 'submitted', 'message': 'test print', 'job_id': 'closing-test-job',
        }) as closing_submit:
            closing_response = self.request_api('post', '/api/printer/closing-count/print',
                                                json={'date': previous_day})
        self.assertEqual(closing_response.status_code, 200)
        self.assertEqual(closing_response.get_json()['report']['date'], previous_day)
        closing_text = closing_submit.call_args.args[2]
        self.assertIn('التاريخ: ' + previous_day, closing_text)

    def test_manual_report_print_rejects_future_date_and_empty_day(self):
        future_day = (datetime.strptime(self.today, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
        future_response = self.request_api('post', '/api/printer/daily-report/print', json={'date': future_day})
        self.assertEqual(future_response.status_code, 400)
        self.assertIn('مستقبلي', future_response.get_json()['error'])
        empty_day = '2001-01-01'
        response = self.request_api('post', '/api/printer/closing-count/print', json={'date': empty_day})
        self.assertEqual(response.status_code, 400)
        self.assertIn('لا توجد بيانات', response.get_json()['error'])

    def test_business_date_api_is_available_to_manager_and_cashier_only(self):
        for role in ('manager', 'cashier'):
            self.set_role(role)
            with self.subTest(role=role):
                response = self.request_api('get', '/api/business-date')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()['business_date'], self.today)
        self.set_role('supervisor')
        self.assertEqual(self.request_api('get', '/api/business-date').status_code, 403)

    def test_manual_report_print_without_printer_returns_400_without_changing_settings(self):
        data = server.load()
        data['settings'].pop('printer', None)
        data['settings'].pop('printer_routing', None)
        server.save(data)
        before_settings = json.loads(json.dumps(server.load()['settings']))
        paths = (
            '/api/printer/daily-report/print',
            '/api/printer/closing-count/print',
            '/api/printer/daily-report/v2/print',
            '/api/printer/closing-count/v2/print',
        )
        with patch.object(server.sys, 'platform', 'win32'), \
             patch.object(server, 'get_default_windows_printer', return_value='Windows Default') as get_default:
            for path in paths:
                with self.subTest(path=path):
                    response = self.request_api('post', path, json={'date': self.today})
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.get_json()['error'], 'حدد طابعة حرارية أو عنوان طابعة الشبكة أولاً')
                    self.assertEqual(server.load()['settings'], before_settings)
            get_default.assert_not_called()

    def test_print_uses_current_paper_width_and_keeps_legacy_daily_totals(self):
        self.set_role('manager')
        with patch.object(server, 'submit_network_raw_print', return_value={
            'ok': True, 'status': 'submitted', 'message': 'test print', 'job_id': 'test-job',
        }) as submit:
            response = self.request_api('post', '/api/printer/daily-report/print', json={'date': self.today})
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['print']['type'], 'daily_report')
        self.assertEqual(body['report']['sales_total'], 605)
        self.assertEqual(body['report']['sales_total_base'], 605)
        self.assertEqual(body['report']['purchases_total'], 100)
        self.assertEqual(body['report']['payroll_total'], 40)
        self.assertEqual(body['report']['other_expenses_total'], 20)
        self.assertEqual(body['report']['net_total'], 445)
        self.assertEqual(body['report']['sham_cash_total'], 100)
        self.assertEqual(submit.call_args.args[4], 58)
        document_text = submit.call_args.args[2]
        commands = [line[1:].split(server.RECEIPT_US) for line in document_text.splitlines()]
        self.assertTrue(commands)
        self.assertTrue(all(parts[0] in {'C', 'KV', 'RULE', 'ROW'} for parts in commands))
        printed_lines = [parts[1] for parts in commands if parts[0] == 'C']
        self.assertEqual(printed_lines[:2], ['تقرير آخر النهار', 'التاريخ: ' + self.today])
        self.assertIn('فروجة', document_text)
        self.assertIn('كريسبي', document_text)
        self.assertIn('شاورما دبل', document_text)
        self.assertIn('شام كاش', document_text)
        self.assertEqual(document_text.count('شام كاش'), 1)
        self.assertEqual(printed_lines[-5:], [
            'المبيع = 605 ل.س', 'المشتريات = 100 ل.س', 'الرواتب = 40 ل.س',
            'مصاريف أخرى = 20 ل.س', 'الصافي = 445 ل.س',
        ])
        self.assertLess(document_text.index('شام كاش'), document_text.index('المبيع ='))
        self.assertNotIn('ORD-', document_text)
        self.assertNotIn('DAILY-REPORT', document_text)
        self.assertIn('ROW', document_text)
        self.assertTrue(any(parts[0] == 'ROW' and parts[-2] == '80' for parts in commands))
        self.assertNotIn('الفاتورة', document_text)
        saved = server.load()
        entries = [row for row in saved.get('print_log', []) if row.get('type') == 'daily_report']
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['status'], 'submitted')
        self.assertEqual(entries[0]['order_id'], 'DAILY-REPORT-' + self.today)

    def test_v2_groups_products_by_department_reconciles_discount_and_excludes_void_and_pending(self):
        data = server.load()
        stale_order_ids = [row.get('id') for row in (data.get('orders', []) or [])
                           + (data.get('orders_archive', []) or []) if row.get('id')]
        data['menu'] = {'الشاورما': [
            {'id': 1, 'name': 'شاورما عادية', 'price': 100, 'unit': 'ساندويشة'},
            {'id': 2, 'name': 'شاورما دبل', 'price': 200, 'unit': 'ساندويشة',
             'include_in_daily_totals': True},
        ]}
        stamp = self.today + 'T12:00:00'
        yesterday = (datetime.strptime(self.today, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        data['orders'] = [
            {'id': 'ORD-PAID', 'timestamp': stamp, 'subtotal': 300, 'discount_total': 30,
             'rounding_adjustment': 3, 'total': 273, 'payment': 'نقدي', 'cash_amount': 273,
             'items': [
                 {'product_id': 1, 'name': 'شاورما عادية', 'price': 100, 'quantity': 1,
                  'unit': 'ساندويشة', 'include_in_daily_totals': False},
                 {'product_id': 2, 'name': 'شاورما دبل', 'price': 200, 'quantity': 1,
                  'unit': 'ساندويشة', 'include_in_daily_totals': True},
             ]},
            {'id': 'ORD-VOID', 'timestamp': stamp, 'voided': True, 'total': 500,
             'items': [{'product_id': 1, 'name': 'ملغى', 'price': 500, 'quantity': 1}]},
            {'id': 'ORD-PENDING', 'timestamp': stamp, 'type': 'ديليفري', 'payment_status': 'pending_delivery',
             'total': 40, 'items': [{'product_id': 1, 'name': 'معلق', 'price': 40, 'quantity': 1}]},
            {'id': 'ORD-PENDING-OLD', 'timestamp': yesterday + 'T12:00:00', 'type': 'ديليفري',
             'payment_status': 'pending_delivery', 'total': 65,
             'items': [{'product_id': 1, 'name': 'معلق من يوم سابق', 'price': 65, 'quantity': 1}]},
        ]
        # A current product edit must not override an explicit false sale snapshot.
        data['menu']['الشاورما'][0]['include_in_daily_totals'] = True
        data['orders_archive'] = []
        data['debts'] = [{'id': 1, 'date': self.today, 'amount': 25, 'currency': 'SYP'}]
        data['expenses'] = [
            {'id': 1, 'date': self.today, 'material_id': 10, 'amount': 30, 'amount_base': 30,
             'paid_amount_base': 15},
            {'id': 2, 'date': self.today, 'employee_id': 2, 'amount': 8, 'amount_base': 8,
             'category': 'سلفة موظف', 'note': 'سلفة موظف: اختبار'},
        ]
        data['supplier_payments'] = [{'id': 1, 'date': self.today, 'amount': 5}]
        server.save(data, stale_order_ids + ['ORD-PAID', 'ORD-VOID', 'ORD-PENDING', 'ORD-PENDING-OLD'])
        legacy = server.daily_items_report(server.load(), self.today)

        response = self.request_api('get', '/api/reports/daily-items/v2?date=' + self.today)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual({key: body[key] for key in legacy}, legacy)
        self.assertEqual(body['sales_total'], 273)
        self.assertEqual(body['payment_summary'], {
            'cash_sales': 273, 'card_sales': 0, 'sham_cash_sales': 0,
            'unpaid_delivery_total': 40, 'unpaid_delivery_current_total': 105,
            'new_debts_total': 25,
            'employee_advances_total': 8, 'purchase_payments_total': 20,
        })
        self.assertEqual(len(body['department_sections']), 1)
        section = body['department_sections'][0]
        self.assertEqual(section['name'], 'الشاورما')
        self.assertEqual(section['amount'], 273)
        items = {row['name']: row for row in section['items']}
        self.assertEqual(set(items), {'شاورما عادية', 'شاورما دبل'})
        self.assertNotIn('معلق', items)
        self.assertNotIn('معلق من يوم سابق', items)
        self.assertEqual(items['شاورما عادية']['unit'], 'ساندويشة')
        self.assertEqual(items['شاورما عادية']['unit_price'], 100)
        self.assertEqual(items['شاورما عادية']['total'], 91)
        self.assertEqual(items['شاورما دبل']['total'], 182)
        self.assertEqual(sum(row['total'] for row in section['items']), section['amount'])
        self.assertEqual(body['department_section_adjustment'], 0)
        self.assertEqual(body['totals_items'], [
            {'department': 'الشاورما', 'name': 'شاورما دبل', 'unit': 'ساندويشة', 'quantity': 1.0}
        ])
        self.assertNotIn('unit_price', body['totals_items'][0])
        self.assertNotIn('total', body['totals_items'][0])
        printed = server._aggregate_report_document(
            body, 'daily_report_v2', 50, server.thermal_daily_items_structured,
            server.thermal_closing_count_structured)
        self.assertIn('شاورما عادية', printed)
        self.assertIn('شاورما دبل', printed)
        self.assertNotIn('ملغى', printed)
        self.assertNotIn('ORD-PAID', printed)
        self.assertIn('توصيل غير مدفوع اليوم', printed)
        self.assertIn('إجمالي التوصيل المعلق حالياً', printed)
        self.assertIn('ديون الزبائن الجديدة اليوم', printed)
        printed_table = server._aggregate_report_document(
            body, 'daily_report_v2', 80, server.thermal_daily_items_structured,
            server.thermal_closing_count_structured)
        self.assertIn('القيمة بعد الخصم', printed_table)

    def test_deleted_product_is_unclassified_and_missing_historical_price_is_transparent(self):
        data = server.load()
        stale_order_ids = [row.get('id') for row in (data.get('orders', []) or [])
                           + (data.get('orders_archive', []) or []) if row.get('id')]
        data['menu'] = {'الشاورما': [
            {'id': 1, 'name': 'موجود', 'price': 100},
            {'id': 3, 'name': 'منتج قديم بلا سعر', 'price': 999, 'unit': 'ساندويشة'},
        ]}
        stamp = self.today + 'T12:00:00'
        data['orders'] = [
            {'id': 'ORD-DELETED', 'timestamp': stamp, 'total': 50, 'items': [
                {'product_id': 99, 'name': 'منتج محذوف', 'price': 50, 'quantity': 1}]},
            {'id': 'ORD-PRICE-MISSING', 'timestamp': stamp, 'total': 12, 'items': [
                {'product_id': 98, 'name': 'منتج قديم بلا سعر', 'quantity': 1}]},
        ]
        data['orders_archive'] = []
        server.save(data, stale_order_ids + ['ORD-DELETED', 'ORD-PRICE-MISSING'])
        response = self.request_api('get', '/api/reports/daily-items/v2?date=' + self.today)
        self.assertEqual(response.status_code, 200)
        report = response.get_json()
        self.assertEqual(report['sales_total'], 62)
        self.assertEqual(sum(section['amount'] for section in report['department_sections'])
                         + report['department_section_adjustment'], 62)
        unclassified = next(section for section in report['department_sections'] if section['name'] == 'غير مصنف')
        rows = {row['name']: row for row in unclassified['items']}
        self.assertEqual(rows['منتج محذوف']['total'], 50)
        self.assertIsNone(rows['منتج قديم بلا سعر']['unit_price'])
        self.assertIsNone(rows['منتج قديم بلا سعر']['total'])
        self.assertEqual(report['department_section_adjustment'], 12)
        printed = server._aggregate_report_document(
            report, 'daily_report_v2', 80, server.thermal_daily_items_structured,
            server.thermal_closing_count_structured)
        self.assertIn('منتج محذوف', printed)
        self.assertIn('منتج قديم بلا سعر', printed)
        self.assertIn('قيمة غير موزعة على الأقسام', printed)


if __name__ == '__main__':
    unittest.main()
