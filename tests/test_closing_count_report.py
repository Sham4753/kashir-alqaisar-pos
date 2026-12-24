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


class ClosingCountReportTests(unittest.TestCase):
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
        self.today = datetime.now().strftime('%Y-%m-%d')
        fixture = {
            'orders': [], 'orders_archive': [], 'order_counter': 0,
            'menu': {}, 'expenses': [], 'materials': [], 'suppliers': [],
            'supplier_payments': [], 'debts': [], 'cash_movements': [],
            'payment_movements': [],
            'settings': {
                'restaurant': {'name': 'مطعم الاختبار'},
                'commercial': {'setup_completed': True},
                'currency': 'SYP',
                'printer': {
                    'connection_mode': 'network', 'network_host': '127.0.0.1',
                    'network_port': 9100, 'paper_width': 58,
                    'auto_print_receipt': False, 'auto_print_kitchen': False,
                },
                'users': [
                    {'username': 'manager', 'role': 'manager'},
                    {'username': 'cashier', 'role': 'cashier'},
                    {'username': 'supervisor', 'role': 'supervisor'},
                ],
            },
        }
        Path(server.DATA_FILE).write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.set_role('manager')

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

    def save_data(self, data):
        server.save(data)

    def report(self, day=None):
        day = day or self.today
        response = self.request_api('get', '/api/reports/closing-count?date=' + day)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body['ok'])
        return body

    def test_departments_reconcile_to_final_sales_after_discount_and_adjustment(self):
        data = server.load()
        data['menu'] = {
            'الشاورما': [{'id': 1, 'name': 'ساندويش شاورما', 'price': 100}],
            'الغربي': [{'id': 2, 'name': 'برغر', 'price': 200}],
        }
        data['orders'] = [{
            'id': 'ORD-1001', 'timestamp': self.today + 'T12:00:00',
            'subtotal': 300, 'discount_total': 30, 'rounding_adjustment': 3,
            'total': 273, 'payment': 'نقدي', 'cash_amount': 273,
            'items': [
                {'product_id': 1, 'name': 'ساندويش شاورما', 'price': 100, 'quantity': 1},
                {'product_id': 2, 'name': 'برغر', 'price': 200, 'quantity': 1},
            ],
        }]
        self.save_data(data)
        report = self.report()
        sections = {row['name']: row['amount'] for row in report['sections']}
        self.assertEqual(sections, {'الغربي': 182, 'الشاورما': 91})
        self.assertEqual(sum(sections.values()) + report['section_adjustment'], report['total_sales'])
        self.assertEqual(report['total_sales'], 273)
        self.assertEqual(report['section_adjustment'], 0)

    def test_more_than_twelve_categories_are_grouped_under_other_sections(self):
        data = server.load()
        items, menu = [], {}
        for index in range(14):
            category = f'قسم {index + 1:02d}'
            name = f'منتج {index + 1:02d}'
            menu[category] = [{'id': index + 1, 'name': name, 'price': 100}]
            items.append({'product_id': index + 1, 'name': name, 'price': 100, 'quantity': 1})
        data['menu'] = menu
        data['orders'] = [{
            'id': 'ORD-1002', 'timestamp': self.today + 'T12:00:00',
            'subtotal': 1400, 'discount_total': 10, 'rounding_adjustment': 5,
            'total': 1395, 'payment': 'نقدي', 'cash_amount': 1395, 'items': items,
        }]
        self.save_data(data)
        report = self.report()
        self.assertEqual(len(report['sections']), 12)
        self.assertIn('أقسام أخرى', {row['name'] for row in report['sections']})
        self.assertEqual(sum(row['amount'] for row in report['sections']) + report['section_adjustment'], 1395)
        commands = server.thermal_closing_count_structured(data, report).splitlines()
        self.assertLessEqual(len(commands), 30)
        worst_case = {
            'date': self.today,
            'sections': [{'name': f'قسم {i}', 'amount': 1} for i in range(12)],
            'section_adjustment': 1, 'total_sales': 13,
            'channels': {'cash': 5, 'card': 4, 'sham_cash': 4},
            'expenses': {'purchases_total': 1, 'payroll_total': 1, 'other_expenses_total': 1},
            'supplier_due': 1, 'customer_debt': 1, 'net_total': 10,
            'opening_cash': 100, 'expected_cash': 100,
        }
        self.assertLessEqual(len(server.thermal_closing_count_structured(data, worst_case).splitlines()), 30)

    def test_empty_day_has_zero_totals_and_no_empty_sections_or_channels(self):
        data = server.load()
        self.save_data(data)
        tomorrow = (datetime.strptime(self.today, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
        report = self.report(tomorrow)
        self.assertEqual(report['sections'], [])
        self.assertEqual(report['total_sales'], 0)
        self.assertEqual(report['channels'], {'cash': 0, 'card': 0, 'sham_cash': 0})
        self.assertEqual(report['expenses'], {
            'purchases_total': 0, 'payroll_total': 0, 'other_expenses_total': 0,
        })
        self.assertEqual(report['net_total'], 0)
        self.assertEqual(report['expected_cash'], 0)

    def test_channels_exclude_pending_delivery_and_voided_invoices(self):
        data = server.load()
        stamp = self.today + 'T12:00:00'
        data['orders'] = [
            {'id': 'ORD-2001', 'timestamp': stamp, 'total': 100, 'payment': 'مختلط',
             'cash_amount': 60, 'card_amount': 30, 'sham_cash_amount': 10, 'items': []},
            {'id': 'ORD-2002', 'timestamp': stamp, 'total': 25, 'payment': 'شام كاش',
             'sham_cash_amount': 25, 'items': []},
            {'id': 'ORD-2003', 'timestamp': stamp, 'total': 50, 'payment': 'نقدي',
             'cash_amount': 50, 'payment_status': 'pending_delivery', 'type': 'ديليفري', 'items': []},
            {'id': 'ORD-2004', 'timestamp': stamp, 'total': 70, 'payment': 'نقدي',
             'cash_amount': 70, 'voided': True, 'items': []},
        ]
        self.save_data(data)
        report = self.report()
        self.assertEqual(report['total_sales'], 125)
        self.assertEqual(report['channels'], {'cash': 60, 'card': 30, 'sham_cash': 35})
        self.assertEqual(sum(report['channels'].values()), report['total_sales'])
        printed = server.thermal_closing_count_structured(data, report)
        self.assertNotIn('ORD-2003', printed)
        self.assertNotIn('ORD-2004', printed)

    def test_delivery_settled_today_uses_settlement_date(self):
        data = server.load()
        yesterday = (datetime.strptime(self.today, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        data['orders'] = [{
            'id': 'ORD-2005', 'timestamp': yesterday + 'T23:00:00',
            'settled_at': self.today + 'T08:00:00', 'delivery_origin_pending': True,
            'payment_status': 'paid', 'total': 80, 'payment': 'نقدي', 'cash_amount': 80,
            'items': [],
        }]
        self.save_data(data)
        self.assertEqual(self.report()['total_sales'], 80)
        self.assertEqual(self.report(yesterday)['total_sales'], 0)

    def test_expenses_and_debts_have_correct_directions_and_net_excludes_debt(self):
        data = server.load()
        data['orders'] = [{
            'id': 'ORD-3001', 'timestamp': self.today + 'T12:00:00', 'total': 1000,
            'payment': 'نقدي', 'cash_amount': 1000, 'items': [],
        }]
        data['expenses'] = [
            {'id': 1, 'date': self.today, 'amount': 200, 'amount_base': 200, 'material_id': 10},
            {'id': 2, 'date': self.today, 'amount': 100, 'amount_base': 100, 'employee_id': 8},
            {'id': 3, 'date': self.today, 'amount': 50, 'amount_base': 50},
            {'id': 4, 'date': self.today, 'amount': 900, 'amount_base': 900, 'material_id': 11, 'voided': True},
            {'id': 5, 'date': self.today, 'amount': 800, 'amount_base': 800, 'is_reversal': True},
        ]
        data['suppliers'] = [{'id': 7, 'name': 'مورد المواد'}]
        data['materials'] = [{'id': 10, 'supplier_id': 7, 'price': 300, 'paid_amount': 180}]
        data['debts'] = [
            {'id': 1, 'name': 'زبون', 'amount': 120, 'paid': 40, 'currency': 'SYP', 'exchange_rate': 1},
            {'id': 2, 'name': 'دين ملغى', 'amount': 700, 'paid': 0, 'currency': 'SYP', 'voided': True},
        ]
        self.save_data(data)
        report = self.report()
        self.assertEqual(report['supplier_due'], 120)
        self.assertEqual(report['customer_debt'], 80)
        self.assertEqual(report['net_total'], 650)
        self.assertEqual(report['section_adjustment'], 1000)
        ticket = server.thermal_closing_count_structured(data, report)
        self.assertIn('خصم/تسوية', ticket)
        self.assertIn('دين علينا (حتى الآن)', ticket)
        self.assertIn('ديون لنا (حتى الآن)', ticket)
        self.assertNotIn('دين ملغى', ticket)
        self.assertNotIn('دين لنا', ticket.replace('ديون لنا', ''))

    def test_expected_cash_is_net_cashbook_only_and_matches_shift_close(self):
        data = server.load()
        data['orders'] = [
            {'id': 'ORD-4001', 'timestamp': self.today + 'T10:00:00', 'total': 100,
             'payment': 'مختلط', 'cash_amount': 100, 'card_amount': 0, 'sham_cash_amount': 0, 'items': []},
            {'id': 'DEBT-4002', 'timestamp': self.today + 'T11:00:00', 'total': 15,
             'payment': 'نقدي', 'cash_amount': 15, 'type': 'تسديد دين',
             'accounting_type': 'debt_payment', 'items': []},
        ]
        data['cash_movements'] = [
            {'timestamp': self.today + 'T10:00:00', 'direction': 'in', 'channel': 'cash',
             'amount': 100, 'amount_base': 100, 'reference_type': 'order', 'reference_id': 'ORD-4001'},
            {'timestamp': self.today + 'T10:00:00', 'direction': 'in', 'channel': 'card',
             'amount': 50, 'amount_base': 50, 'reference_type': 'order', 'reference_id': 'ORD-CARD'},
            {'timestamp': self.today + 'T12:00:00', 'direction': 'out', 'channel': 'cash',
             'amount': 20, 'amount_base': 20, 'reference_type': 'expense', 'reference_id': '1'},
            {'timestamp': self.today + 'T13:00:00', 'direction': 'out', 'channel': 'cash',
             'amount': 10, 'amount_base': 10, 'reference_type': 'supplier_payment', 'reference_id': '1'},
        ]
        data['payment_movements'] = [{
            'timestamp': self.today + 'T12:00:00', 'direction': 'in', 'channel': 'wallet/sham_cash',
            'amount': 90, 'amount_base': 90, 'reference_type': 'order', 'reference_id': 'ORD-WALLET',
        }]
        self.save_data(data)
        report = self.report()
        self.assertEqual(report['cash_in'], 115)
        self.assertEqual(report['cash_out'], 30)
        self.assertEqual(report['expected_cash'], 85)
        response = self.request_api('post', '/api/shifts/close', json={'actual_cash': 85})
        self.assertEqual(response.status_code, 200)
        shift = response.get_json()['shift']
        self.assertEqual(shift['expected_cash'], report['expected_cash'])
        self.assertEqual(shift['difference'], 0)

    def test_cashier_cannot_print_closing_count_for_old_date(self):
        old_day = (datetime.strptime(self.today, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        self.set_role('cashier')
        response = self.request_api('post', '/api/printer/closing-count/print', json={'date': old_day})
        self.assertEqual(response.status_code, 403)

    def test_manager_only_endpoints_and_invalid_date(self):
        for role in ('cashier', 'supervisor'):
            self.set_role(role)
            with self.subTest(role=role):
                self.assertEqual(self.request_api('get', '/api/reports/closing-count').status_code, 403)
                self.assertEqual(self.request_api('post', '/api/printer/closing-count/print', json={}).status_code, 403)
        self.set_role('manager')
        self.assertEqual(self.request_api('get', '/api/reports/closing-count?date=bad').status_code, 400)

    def test_print_uses_closing_count_ticket_kv_rows_and_80mm(self):
        data = server.load()
        data['menu'] = {'مشروبات': [{'id': 91, 'name': 'عصير', 'price': 90}]}
        data['orders'] = [{
            'id': 'ORD-9009', 'timestamp': self.today + 'T12:00:00', 'total': 90,
            'payment': 'نقدي', 'cash_amount': 90,
            'items': [{'product_id': 91, 'name': 'عصير', 'price': 90, 'quantity': 1}],
        }]
        self.save_data(data)
        with patch.object(server, 'submit_network_raw_print', return_value={
            'ok': True, 'status': 'submitted', 'message': 'test print', 'job_id': 'test-job',
        }) as submit:
            response = self.request_api('post', '/api/printer/closing-count/print', json={'date': self.today})
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['print']['type'], 'closing_count')
        self.assertEqual(body['report']['total_sales'], 90)
        self.assertEqual(submit.call_args.args[4], 58)
        text = submit.call_args.args[2]
        commands = [line[1:].split(server.RECEIPT_US) for line in text.splitlines()]
        self.assertEqual(commands[0][0], 'C')
        self.assertEqual(commands[0][1], 'جرد آخر النهار')
        self.assertTrue(all(row[0] in {'C', 'KV', 'RULE', 'GAP', 'ROW'} for row in commands))
        labels = [row[1] for row in commands if row[0] == 'KV']
        self.assertIn('مشروبات', labels)
        self.assertIn('إجمالي المبيع', labels)
        self.assertIn('في الصندوق (نقد)', labels)
        self.assertNotIn('بطاقة', labels)
        self.assertNotIn('شام كاش', labels)
        self.assertNotIn('ORD-9009', text)
        self.assertNotIn('invoice', text.lower())
        saved = server.load()
        entries = [row for row in saved.get('print_log', []) if row.get('type') == 'closing_count']
        self.assertEqual(len(entries), 1)


    def test_inventory_adjustments_keep_units_separate_and_limit_ticket_rows(self):
        data = server.load()
        data['inventory_counts'] = [{
            'date': self.today, 'timestamp': self.today + 'T23:00:00', 'counted_items': 12,
            'rows': [
                {'name': 'طحين', 'difference': 3, 'unit': 'كغ'},
                {'name': 'علب', 'difference': -2, 'unit': 'قطعة'},
            ] + [{'name': f'مادة {i}', 'difference': 1, 'unit': 'وحدة'} for i in range(10)],
        }]
        self.save_data(data)
        report = self.report()
        self.assertEqual([row['unit'] for row in report['inventory_adjustments'][:2]], ['كغ', 'قطعة'])
        self.assertEqual(report['inventory_count_summary']['changed_count'], 12)
        text = server.thermal_closing_count_structured(data, report)
        self.assertIn('تسويات الجرد: 12 مادة', text)
        self.assertIn('طحين', text)
        self.assertIn('+3 كغ', text)
        self.assertIn('-2 قطعة', text)
        self.assertIn('و 2 أخرى', text)
        self.assertNotIn('1.0', text)

    def test_inventory_report_combines_all_same_day_count_snapshots(self):
        data = server.load()
        data['inventory_counts'] = [
            {
                'date': self.today, 'timestamp': self.today + 'T10:00:00',
                'counted_items': 2,
                'rows': [
                    {'name': 'مادة 1', 'difference': 3, 'unit': 'كغ'},
                    {'name': 'مادة 2', 'difference': -1, 'unit': 'قطعة'},
                ],
            },
            {
                'date': self.today, 'timestamp': self.today + 'T18:00:00',
                'counted_items': 1, 'rows': [],
            },
        ]
        self.save_data(data)
        report = self.report()
        self.assertEqual([row['name'] for row in report['inventory_adjustments']], ['مادة 1', 'مادة 2'])
        self.assertEqual(report['inventory_count_summary'], {'counted_items': 3, 'changed_count': 2})
        text = server.thermal_closing_count_structured(data, report)
        self.assertIn('تسويات الجرد: 2 مادة', text)
        self.assertIn('مادة 1', text)
        self.assertIn('مادة 2', text)
        self.assertNotIn('جُرد 1 مادة بلا فروقات', text)

    def test_opening_cash_is_printed_when_explicitly_available_even_if_zero(self):
        report = {'date': self.today, 'opening_cash': 0}
        text = server.thermal_closing_count_structured({}, report)
        self.assertIn('الرصيد الافتتاحي', text)
        self.assertIn('الرصيد الافتتاحي' + server.RECEIPT_US + '0', text)


if __name__ == '__main__':
    unittest.main()
