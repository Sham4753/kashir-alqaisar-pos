import datetime
import copy
import importlib
import unittest
from unittest.mock import patch

import test_security_and_print as fx

server = fx.server


class DeliverySettlementTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fx.SecurityAndPrintTests()
        self.fixture.setUp()
        self.client = self.fixture.client

    def tearDown(self):
        self.fixture.tearDown()

    def login(self, role='cashier'):
        password = {'cashier': 'cashier-pass', 'manager': 'manager-pass',
                    'supervisor': 'supervisor-pass'}[role]
        return self.client.post('/api/auth/login', json={'username': role, 'password': password})

    def create_delivery(self, **values):
        payload = {'items': [{'product_id': 1, 'quantity': 2}], 'type': 'ديليفري',
                   'customer': 'زبون التوصيل', 'customer_phone': '0999000000',
                   'kitchen_release': 'later'}
        payload.update(values)
        return self.client.post('/api/orders', json=payload)

    def test_customer_is_optional_except_delivery_and_contact_is_cleaned(self):
        self.login()
        ordinary = self.client.post('/api/orders', json={
            'items': [{'product_id': 1, 'quantity': 1}], 'payment': 'نقدي'
        })
        self.assertEqual(ordinary.status_code, 200)
        self.assertEqual(self.client.get(f"/api/order/{ordinary.get_json()['id']}").get_json()['customer'], '')

        no_customer = self.create_delivery(customer='\n\t')
        self.assertEqual(no_customer.status_code, 400)
        created = self.create_delivery(customer='  علي\n\x00 حسن  ', customer_phone=' 09\r\n99 ')
        self.assertEqual(created.status_code, 200)
        order = self.client.get(f"/api/order/{created.get_json()['id']}").get_json()
        self.assertEqual(order['customer'], 'علي حسن')
        self.assertEqual(order['customer_phone'], '09 99')
        self.assertEqual(order['payment_status'], 'pending_delivery')
        self.assertEqual(order['payment'], 'غير مدفوع')
        self.assertEqual(order['cash_amount'], 0)
        self.assertEqual(order['card_amount'], 0)
        self.assertEqual(order['kitchen_release'], 'now')
        self.assertNotEqual(order['print_status']['receipt']['status'], 'deferred')
        self.assertIn('الزبون: علي حسن', server.thermal_receipt_text(server.load(), order))
        self.assertIn('هاتف الزبون: 09 99', server.thermal_receipt_text(server.load(), order))
        self.assertIn('الزبون: علي حسن', server.thermal_receipt_text(server.load(), order, 'kitchen'))

    def test_pending_delivery_forces_receipt_print_and_print_failure_does_not_fail_save(self):
        self.login()
        calls = []

        def failed_printer(data, order, ticket_type='receipt', wait=False, manual=False, force=False):
            calls.append((ticket_type, force))
            return {'ok': False, 'status': 'failed', 'type': ticket_type,
                    'message': 'تعذر الوصول إلى الطابعة'}

        with patch.object(server, 'queue_thermal_print', side_effect=failed_printer):
            created = self.create_delivery()

        self.assertEqual(created.status_code, 200, created.get_json())
        result = created.get_json()
        self.assertEqual(result['payment_status'], 'pending_delivery')
        self.assertEqual(result['print']['receipt']['status'], 'failed')
        self.assertIn(('receipt', True), calls)
        self.assertEqual(result['daily_no'], server.load()['orders'][-1]['daily_no'])
        order = self.client.get(f"/api/order/{result['id']}").get_json()
        self.assertIn('حالة الدفع: معلق', server.thermal_receipt_text(server.load(), order))
        self.assertIn('توصيل - غير مدفوع', server.thermal_receipt_text(server.load(), order))
        structured = server.thermal_receipt_structured(server.load(), order)
        self.assertIn('حالة الدفع', structured)
        self.assertIn('توصيل - غير مدفوع', structured)
        data = server.load()
        self.assertEqual(data.get('cash_movements', []), [])
        self.assertEqual(data.get('payment_movements', []), [])

    def test_pending_delivery_is_not_a_sale_or_cash_movement_before_settlement(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200)
        order_id = created.get_json()['id']
        self.assertEqual(server.load().get('cash_movements', []), [])
        shift = self.client.get('/api/shifts/current').get_json()
        self.assertEqual(shift['orders'], 0)
        self.assertEqual(shift['sales'], 0)
        self.assertEqual(shift['cash'], 0)
        self.assertEqual([row['id'] for row in shift['pending_delivery_orders']], [order_id])

        self.login('manager')
        analytics = self.client.get('/api/analytics?period=daily').get_json()
        self.assertEqual(analytics['total_sales'], 0)
        self.assertEqual([row['id'] for row in analytics['pending_delivery_orders']], [order_id])
        cashbook = self.client.get('/api/cashbook/summary').get_json()
        self.assertEqual(cashbook['cash_in'], 0)

    def test_pending_delivery_cannot_be_split_and_order_and_cash_remain_unchanged(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200)
        order_id = created.get_json()['id']
        before = server.load()
        original_order = copy.deepcopy(next(row for row in before['orders'] if row['id'] == order_id))
        original_movements = copy.deepcopy(before.get('cash_movements', []))

        response = self.client.post(f'/api/orders/{order_id}/split', json={'item_indexes': [0]})

        self.assertEqual(response.status_code, 409)
        self.assertIn('غير مسدّد', response.get_json()['error'])
        after = server.load()
        self.assertEqual(next(row for row in after['orders'] if row['id'] == order_id), original_order)
        self.assertEqual(after.get('cash_movements', []), original_movements)

    def test_pending_delivery_items_cannot_be_edited_and_order_and_cash_remain_unchanged(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200)
        order_id = created.get_json()['id']
        before = server.load()
        original_order = copy.deepcopy(next(row for row in before['orders'] if row['id'] == order_id))
        original_movements = copy.deepcopy(before.get('cash_movements', []))

        response = self.client.post(f'/api/orders/{order_id}/edit-items', json={
            'username': 'manager', 'password': 'manager-pass',
            'items': [{'product_id': 1, 'quantity': 1}], 'reason': 'محاولة تعديل معلّق'
        })

        self.assertEqual(response.status_code, 409)
        self.assertIn('غير مسدّد', response.get_json()['error'])
        after = server.load()
        self.assertEqual(next(row for row in after['orders'] if row['id'] == order_id), original_order)
        self.assertEqual(after.get('cash_movements', []), original_movements)

    def test_settlement_is_once_only_and_archived_pending_survives_close_and_reload(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200)
        order_id = created.get_json()['id']
        before = self.client.get('/api/delivery/orders').get_json()
        self.assertEqual(before[0]['payment_status'], 'pending_delivery')
        self.assertEqual(before[0]['customer'], 'زبون التوصيل')
        self.assertEqual(before[0]['customer_phone'], '0999000000')

        self.login('manager')
        driver_response = self.client.post('/api/delivery/drivers', json={'name': 'سائق اختبار'})
        self.assertEqual(driver_response.status_code, 200)
        driver_id = driver_response.get_json()['driver']['id']
        self.login()
        departure = self.client.post(f'/api/delivery/orders/{order_id}', json={
            'driver_id': driver_id, 'status': 'out_for_delivery'
        })
        self.assertEqual(departure.status_code, 200)
        self.assertEqual(departure.get_json()['order']['delivery_out_driver_name'], 'سائق اختبار')
        self.assertTrue(departure.get_json()['order']['delivery_out_at'])
        shift_before = self.client.get('/api/shifts/current').get_json()
        self.assertEqual(shift_before['sales'], 0)
        self.assertEqual(len(shift_before['pending_delivery_orders']), 1)

        self.login('manager')
        closed = self.client.post('/api/shifts/close', json={'reason': 'اختبار'}).get_json()['shift']
        self.assertEqual(closed['sales'], 0)
        self.assertEqual(closed['expected_cash'], 0)
        self.assertEqual(len(closed['pending_delivery_orders']), 1)
        self.assertEqual(self.client.post('/api/orders/archive', json={}).status_code, 200)
        reloaded = server.load()
        archived = next(order for order in reloaded['orders_archive'] if order['id'] == order_id)
        self.assertEqual(archived['payment_status'], 'pending_delivery')
        self.assertEqual(reloaded.get('cash_movements', []), [])

        self.login()
        self.assertEqual(len(self.client.get('/api/delivery/orders').get_json()), 1)
        settled = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
            'payment': 'نقدي', 'cash_received': 20, 'rounding_adjustment': 0
        })
        self.assertEqual(settled.status_code, 200, settled.get_json())
        order = self.client.get(f'/api/order/{order_id}').get_json()
        self.assertEqual(order['payment_status'], 'paid')
        self.assertEqual(order['payment'], 'نقدي')
        self.assertEqual(order['cash_amount'], 20)
        self.assertTrue(order['settled_at'])
        self.assertEqual(order['delivery_status'], 'delivered')
        self.assertEqual(self.client.get('/api/shifts/current').get_json()['sales'], 20)

        self.login('manager')
        cashbook = self.client.get('/api/cashbook/summary').get_json()
        self.assertEqual(cashbook['cash_in'], 20)
        repeated = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
            'payment': 'نقدي', 'cash_received': 20
        })
        self.assertEqual(repeated.status_code, 409)
        self.assertEqual(len(server.load()['cash_movements']), 1)
        analytics = self.client.get('/api/analytics?period=daily').get_json()
        self.assertEqual(analytics['total_sales'], 20)

    def test_settlement_queues_paid_receipt_after_paid_state_is_saved(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200, created.get_json())
        order_id = created.get_json()['id']
        queued = []

        def capture_print(data, order, ticket_type):
            queued.append((ticket_type, order.get('payment_status'), order.get('payment')))
            return {'status': 'queued', 'message': 'test receipt queued'}

        with patch.object(server, 'queue_thermal_print', side_effect=capture_print):
            response = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
                'payment': 'نقدي', 'cash_received': 20, 'rounding_adjustment': 0
            })

        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(queued, [('receipt', 'paid', 'نقدي')])
        self.assertEqual(response.get_json()['print']['receipt']['status'], 'queued')

    def test_mixed_settlement_splits_cash_and_card_movements(self):
        self.login()
        created = self.create_delivery(items=[{'product_id': 1, 'quantity': 3}])
        order_id = created.get_json()['id']
        settled = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
            'payment': 'مختلط', 'cash_amount': 12, 'card_amount': 18,
            'cash_received': 12, 'rounding_adjustment': 0
        })
        self.assertEqual(settled.status_code, 200, settled.get_json())
        order = self.client.get(f'/api/order/{order_id}').get_json()
        self.assertEqual(order['cash_amount'], 12)
        self.assertEqual(order['card_amount'], 18)
        movements = server.load()['cash_movements']
        self.assertEqual([(row['channel'], row['amount']) for row in movements],
                         [('cash', 12), ('card', 18)])

    def test_delivery_settlement_accepts_sham_cash_without_cash_drawer_movement(self):
        self.login()
        created = self.create_delivery()
        self.assertEqual(created.status_code, 200, created.get_json())
        order_id = created.get_json()['id']
        settled = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
            'payment': 'شام كاش', 'cash_received': 0, 'sham_cash_reference': 'DELIVERY-WALLET-1',
            'rounding_adjustment': 0,
        })
        self.assertEqual(settled.status_code, 200, settled.get_json())
        order = self.client.get(f'/api/order/{order_id}').get_json()
        self.assertEqual(order['payment'], 'شام كاش')
        self.assertEqual(order['payment_status'], 'paid')
        self.assertEqual(order['cash_amount'], 0)
        self.assertEqual(order['sham_cash_amount'], 20)
        self.assertEqual(order['sham_cash_reference'], 'DELIVERY-WALLET-1')
        data = server.load()
        self.assertEqual(data.get('cash_movements', []), [])
        self.assertEqual(data['payment_movements'][-1]['channel'], 'wallet/sham_cash')
        self.assertEqual(data['payment_movements'][-1]['amount'], 20)
        shift = self.client.get('/api/shifts/current').get_json()
        self.assertEqual(shift['sales'], 20)
        self.assertEqual(shift['cash'], 0)
        self.assertEqual(shift['sham_cash'], 20)
        self.login('manager')
        analytics = self.client.get('/api/analytics?period=daily').get_json()
        self.assertEqual(analytics['total_sales'], 20)
        self.assertEqual(analytics['total_sham_cash'], 20)

    def test_delivery_created_yesterday_is_reported_on_settlement_day(self):
        self.login()
        created = self.create_delivery()
        order_id = created.get_json()['id']
        now = datetime.datetime.now()
        yesterday = (now - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
        data = server.load()
        order = data['orders'][-1]
        order['timestamp'] = (now - datetime.timedelta(days=1)).isoformat()
        server.save(data, [order_id])

        settled = self.client.post(f'/api/delivery/orders/{order_id}/settle', json={
            'payment': 'نقدي', 'cash_received': 20, 'rounding_adjustment': 0
        })
        self.assertEqual(settled.status_code, 200, settled.get_json())
        self.assertEqual(settled.get_json()['order']['settled_at'][:10], now.strftime('%Y-%m-%d'))

        self.login('manager')
        today_report = self.client.get('/api/analytics?period=daily').get_json()
        yesterday_report = self.client.get(
            f'/api/analytics?period=custom&from={yesterday}&to={yesterday}'
        ).get_json()
        self.assertEqual(today_report['total_sales'], 20)
        self.assertEqual(today_report['total_orders'], 1)
        self.assertEqual(yesterday_report['total_sales'], 0)
        self.assertEqual(self.client.get('/api/shifts/current').get_json()['sales'], 20)

    def test_old_order_without_delivery_fields_remains_paid_and_reportable(self):
        timestamp = datetime.datetime.now().isoformat()
        data = server.load()
        legacy = {'id': 'ORD-0042', 'timestamp': timestamp, 'type': 'ديليفري',
                  'total': 10, 'payment': 'نقدي', 'cash_amount': 10, 'card_amount': 0,
                  'items': [{'name': 'سندويش اختبار', 'quantity': 1, 'price': 10}]}
        data['orders'].append(legacy)
        server.save(data, [legacy['id']])
        self.login('manager')
        row = next(row for row in self.client.get('/api/delivery/orders').get_json()
                   if row['id'] == 'ORD-0042')
        self.assertEqual(row['payment_status'], 'paid')
        self.assertEqual(row['customer'], '')
        self.assertEqual(row['customer_phone'], '')
        self.assertEqual(self.client.get('/api/analytics?period=daily').get_json()['total_sales'], 10)
        self.assertIn('ORD-0042', server.thermal_receipt_text(server.load(), legacy))

    def test_pending_cancellation_requires_reason_and_does_not_move_cash(self):
        self.login()
        created = self.create_delivery()
        order_id = created.get_json()['id']
        self.login('manager')
        no_reason = self.client.post(f'/api/orders/{order_id}/void', json={})
        self.assertEqual(no_reason.status_code, 400)
        cancelled = self.client.post(f'/api/orders/{order_id}/void', json={'reason': 'الزبون ألغى الطلب'})
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(server.load().get('cash_movements', []), [])
        self.assertTrue(self.client.get(f'/api/order/{order_id}').get_json()['voided'])


if __name__ == '__main__':
    unittest.main()
