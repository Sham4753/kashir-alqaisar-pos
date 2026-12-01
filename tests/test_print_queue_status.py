import unittest
import json
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import test_security_and_print as fixture_module

server = fixture_module.server


class PrintQueueStatusTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.SecurityAndPrintTests()
        self.fixture.setUp()
        self.client = self.fixture.client
        self.assertEqual(self.fixture.login('cashier', 'cashier-pass').status_code, 200)
        data = server.load()
        data['orders'] = [{
            'id': 'ORD-QUEUE-1', 'timestamp': '2026-10-30T12:00:00', 'items': [],
            'total': 0, 'payment': 'نقدي', 'cash_amount': 0, 'card_amount': 0,
        }]
        data['settings']['printer'].update({
            'connection_mode': 'network', 'network_host': '192.0.2.55', 'network_port': 9100,
        })
        server.save(data, ['ORD-QUEUE-1'])

    def tearDown(self):
        self.fixture.tearDown()

    def test_reprint_accepts_queued_job_and_marks_document_as_copy(self):
        captured = []

        def fake_queue(_data, order, ticket_type='receipt', wait=False):
            captured.append((dict(order), ticket_type, wait))
            return {'ok': True, 'status': 'queued', 'message': 'queued'}

        with patch.object(server, 'queue_thermal_print', side_effect=fake_queue):
            response = self.client.post('/api/printer/orders/ORD-QUEUE-1/print')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()['ok'])
        reprint, ticket_type, wait = captured[0]
        self.assertEqual(ticket_type, 'receipt')
        self.assertFalse(wait)
        self.assertTrue(reprint['is_reprint'])
        self.assertEqual(reprint['reprint_requested_by'], 'cashier')
        self.assertEqual(reprint['reprint_requested_role'], 'cashier')
        self.assertTrue(reprint['reprint_requested_at'])
        self.assertIn('نسخة', server.thermal_receipt_structured(server.load(), reprint))

    def test_voided_invoice_is_badged_from_sqlite_and_reprint_is_rejected(self):
        data = server.load()
        order = data['orders'][0]
        order.update({'timestamp': datetime.now().isoformat(), 'voided': True})
        server.save(data, ['ORD-QUEUE-1'])

        # Simulate an older/stale JSON payload while the indexed SQLite voided flag is authoritative.
        conn = server.db_connect()
        try:
            state_row = conn.execute('SELECT payload FROM app_state WHERE id=1').fetchone()
            state = json.loads(state_row['payload'])
            state['orders'][0]['voided'] = False
            conn.execute('UPDATE app_state SET payload=? WHERE id=1',
                         (json.dumps(state, ensure_ascii=False, separators=(',', ':')),))
            order_row = conn.execute('SELECT payload, voided FROM orders WHERE id=?', ('ORD-QUEUE-1',)).fetchone()
            stale_order = json.loads(order_row['payload'])
            stale_order['voided'] = False
            conn.execute('UPDATE orders SET payload=? WHERE id=?',
                         (json.dumps(stale_order, ensure_ascii=False, separators=(',', ':')), 'ORD-QUEUE-1'))
            self.assertEqual(order_row['voided'], 1)
        finally:
            conn.close()

        listing = self.client.get('/api/orders?scope=today&limit=200&include_voided=1').get_json()
        listed = next(row for row in listing['orders'] if row['id'] == 'ORD-QUEUE-1')
        self.assertTrue(listed['voided'])
        with patch.object(server, 'queue_thermal_print') as queue_print:
            response = self.client.post('/api/printer/orders/ORD-QUEUE-1/print', json={'type': 'receipt'})
        self.assertEqual(response.status_code, 409)
        self.assertIn('الفاتورة ملغاة', response.get_json()['error'])
        queue_print.assert_not_called()
        self.assertEqual(server.load().get('print_log', []), [])

    def test_cashier_can_reprint_kitchen_ticket_and_actor_is_audited(self):
        data = server.load()
        data['orders'][0].update({'kitchen_release': 'now', 'kitchen_status': 'new'})
        server.save(data, ['ORD-QUEUE-1'])
        with patch.object(server.sys, 'platform', 'win32'), \
                patch.object(server.PRINT_QUEUE, 'put_nowait') as enqueue:
            response = self.client.post('/api/printer/orders/ORD-QUEUE-1/print', json={'type': 'kitchen'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()['ok'])
        self.assertEqual(response.get_json()['type'], 'kitchen')
        enqueue.assert_called_once()
        log = server.load()['print_log'][-1]
        self.assertEqual(log['type'], 'kitchen')
        self.assertTrue(log['is_reprint'])
        self.assertEqual(log['requested_by'], 'cashier')
        self.assertEqual(log['requested_by_role'], 'cashier')
        self.assertTrue(log['requested_at'])
        self.assertIn('نسخة معاد طبعها', server.thermal_receipt_text(
            server.load(), {**data['orders'][0], 'is_reprint': True}, 'kitchen'))

    def test_kitchen_reprint_waits_until_order_is_released(self):
        data = server.load()
        data['orders'][0].update({'kitchen_release': 'later', 'kitchen_status': 'held'})
        server.save(data, ['ORD-QUEUE-1'])
        with patch.object(server, 'queue_thermal_print') as queue_print:
            response = self.client.post('/api/printer/orders/ORD-QUEUE-1/print', json={'type': 'kitchen'})
        self.assertEqual(response.status_code, 409)
        queue_print.assert_not_called()

    def test_print_log_export_includes_reprint_actor_role_and_time(self):
        export = server.create_print_log_xlsx([{
            'timestamp': '2026-10-30T12:00:00', 'order_id': 'ORD-QUEUE-1',
            'type': 'receipt', 'status': 'sent', 'is_reprint': True,
            'requested_by': 'cashier', 'requested_by_role': 'cashier',
            'requested_at': '2026-10-30T12:01:00',
        }])
        with zipfile.ZipFile(export) as workbook:
            sheet = workbook.read('xl/worksheets/sheet1.xml').decode('utf-8')
        self.assertIn('إعادة طباعة', sheet)
        self.assertIn('منفذ الإعادة', sheet)
        self.assertIn('cashier', sheet)
        self.assertIn('2026-10-30T12:01:00', sheet)

    def test_retry_accepts_queued_replacement_but_refuses_running_queued_job(self):
        data = server.load()
        data['print_log'] = [{
            'id': 'failed-one', 'order_id': 'ORD-QUEUE-1', 'type': 'receipt',
            'status': 'failed', 'resolved': False, 'message': 'offline',
        }]
        server.save(data)
        calls = []

        def fake_queue(_data, _order, ticket_type='receipt', wait=False):
            calls.append((ticket_type, wait))
            return {'ok': True, 'status': 'queued', 'message': 'queued'}

        with patch.object(server, 'queue_thermal_print', side_effect=fake_queue):
            retried = self.client.post('/api/printer/orders/ORD-QUEUE-1/retry', json={'type': 'receipt'})
        self.assertEqual(retried.status_code, 200)
        self.assertTrue(retried.get_json()['ok'])
        self.assertEqual(calls, [('receipt', False)])
        row = server.load()['print_log'][0]
        self.assertTrue(row['resolved'])
        self.assertEqual(row['resolution'], 'retry_queued')

        data = server.load()
        data['print_log'] = [{
            'id': 'queued-one', 'order_id': 'ORD-QUEUE-1', 'type': 'receipt',
            'status': 'queued', 'resolved': False, 'message': 'working',
        }]
        server.save(data)
        with patch.object(server, 'queue_thermal_print') as queue_print:
            running = self.client.post('/api/printer/orders/ORD-QUEUE-1/retry', json={'type': 'receipt'})
        self.assertEqual(running.status_code, 409)
        queue_print.assert_not_called()

    def test_sale_page_treats_queued_as_an_accepted_print_state(self):
        index = (Path(__file__).resolve().parents[1] / 'app' / 'index.html').read_text(encoding='utf-8')
        self.assertIn("['queued','submitted','sent'].includes(printed.status)", index)


if __name__ == '__main__':
    unittest.main()
