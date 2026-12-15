import atexit
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP_DIR))
TEST_VAULT = tempfile.TemporaryDirectory()
atexit.register(TEST_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = TEST_VAULT.name
import server  # noqa: E402


class BusinessDayCutoffTests(unittest.TestCase):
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
        fixture = {'orders': [], 'orders_archive': [], 'expenses': [], 'cash_movements': [],
                   'shifts': [], 'settings': {'business_day_cutoff_hour': 4,
                   'commercial': {'setup_completed': True},
                   'users': [{'username': 'manager', 'role': 'manager'},
                             {'username': 'cashier', 'role': 'cashier'}]}}
        Path(server.DATA_FILE).write_text(json.dumps(fixture), encoding='utf-8')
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

    def test_boundary_and_date_only_label(self):
        data = {'settings': {'business_day_cutoff_hour': 4}}
        self.assertEqual(server.business_date(datetime(2026, 3, 9, 3, 59, 59), data), '2026-03-08')
        self.assertEqual(server.business_date(datetime(2026, 3, 9, 4, 0), data), '2026-03-09')
        self.assertEqual(server.business_date('2026-03-09', data), '2026-03-09')
        self.assertEqual(server.business_day_timestamp_bounds('2026-03-09', data),
                         ('2026-03-09T04:00:00', '2026-03-10T04:00:00'))

    def test_default_and_invalid_stored_cutoff_fall_back_to_midnight(self):
        self.assertEqual(server.business_day_cutoff_hour({}), 0)
        for invalid in (-1, 9, True, 'not-an-hour'):
            self.assertEqual(server.business_day_cutoff_hour({'settings': {'business_day_cutoff_hour': invalid}}), 0)

    def test_daily_number_rolls_at_cutoff_not_midnight(self):
        data = {'settings': {'business_day_cutoff_hour': 4}, 'daily_order_counter': 0,
                'orders': [], 'orders_archive': []}
        self.assertEqual(server.next_daily_order_no(data, datetime(2026, 3, 9, 3, 59)), 1)
        self.assertEqual(server.next_daily_order_no(data, datetime(2026, 3, 9, 3, 59, 30)), 2)
        self.assertEqual(data['daily_order_date'], '2026-03-08')
        self.assertEqual(server.next_daily_order_no(data, datetime(2026, 3, 9, 4, 0)), 1)
        self.assertEqual(data['daily_order_date'], '2026-03-09')

    def test_daily_report_and_cashbook_group_pre_cutoff_events_to_previous_day(self):
        data = {'settings': {'business_day_cutoff_hour': 4}, 'orders': [
            {'id': 'before', 'timestamp': '2026-03-09T03:59:00', 'total': 10, 'items': []},
            {'id': 'at', 'timestamp': '2026-03-09T04:00:00', 'total': 20, 'items': []}],
            'orders_archive': [], 'expenses': [], 'cash_movements': [
                {'timestamp': '2026-03-09T03:59:00', 'direction': 'in', 'channel': 'cash', 'amount': 10},
                {'timestamp': '2026-03-09T04:00:00', 'direction': 'in', 'channel': 'cash', 'amount': 20}]}
        previous_orders = server._report_period_orders(data, 'daily', '2026-03-08', '2026-03-08')
        current_orders = server._report_period_orders(data, 'daily', '2026-03-09', '2026-03-09')
        self.assertEqual([o['id'] for o in previous_orders], ['before'])
        self.assertEqual([o['id'] for o in current_orders], ['at'])
        self.assertEqual(server._daily_cashbook_summary(data, '2026-03-08')['cash_in'], 10)
        self.assertEqual(server._daily_cashbook_summary(data, '2026-03-09')['cash_in'], 20)
        self.assertEqual(data['orders'][0]['timestamp'], '2026-03-09T03:59:00')

    def test_cutoff_api_requires_manager_and_rejects_out_of_range(self):
        self.set_role('cashier')
        self.assertEqual(self.request_api('get', '/api/settings/business-day-cutoff').status_code, 403)
        self.assertEqual(self.request_api('post', '/api/settings/business-day-cutoff', json={'business_day_cutoff_hour': 8}).status_code, 403)
        self.set_role('manager')
        for bad in (-1, 9, 2.5, True, '4'):
            response = self.request_api('post', '/api/settings/business-day-cutoff', json={'business_day_cutoff_hour': bad})
            self.assertEqual(response.status_code, 400)
        response = self.request_api('post', '/api/settings/business-day-cutoff', json={'business_day_cutoff_hour': 8})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(server.load()['settings']['business_day_cutoff_hour'], 8)

    def test_shift_close_records_business_date_and_actual_time_without_auto_close(self):
        data = server.load()
        data['orders'] = [{'id': 'early', 'timestamp': '2026-03-09T03:00:00', 'total': 7}]
        server.save(data)
        with patch.object(server, 'business_date', return_value='2026-03-08'):
            with patch.object(server, 'backup'):
                with server.app.app_context():
                    response = server.close_shift()
        self.assertEqual(response.get_json()['date'], '2026-03-08')
        self.assertRegex(response.get_json()['time'], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}')
        stored = server.load()
        self.assertEqual(stored['orders'][0]['timestamp'], '2026-03-09T03:00:00')
        self.assertEqual(len(stored['orders']), 1)


if __name__ == '__main__':
    unittest.main()
