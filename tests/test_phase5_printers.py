"""Synthetic phase-5 regressions. Set a disposable vault BEFORE any application import."""
import atexit
from copy import deepcopy
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

IMPORT_VAULT = tempfile.TemporaryDirectory(prefix='caesar_phase5_import_')
atexit.register(IMPORT_VAULT.cleanup)
os.environ['CAESAR_VAULT_DIR'] = IMPORT_VAULT.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import test_security_and_print as fixture_module
from printer_profiles import validate_routing, item_details, detail_commands, enriched_document, product_unit
from paper_printing import paginate_structured
server = fixture_module.server


def routing_config(width=80):
    return {'profiles': [
        {'id': 'default', 'name': 'الافتراضية', 'paper_width': width, 'connection': 'network', 'host': '127.0.0.1', 'port': 9100},
        {'id': 'grill', 'name': 'الشواية', 'paper_width': 50, 'connection': 'network', 'host': '127.0.0.2', 'port': 9101},
    ], 'invoice_printer_id': 'default', 'report_printer_id': 'default', 'station_printers': {'grill': 'grill'}}


class Phase5PrinterTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.SecurityAndPrintTests()
        self.fixture.setUp()
        self.client = self.fixture.client
        self.fixture.login('manager', 'manager-pass')
        self.today = datetime.now().strftime('%Y-%m-%d')

    def tearDown(self):
        self.fixture.tearDown()

    def configure(self, config=None):
        response = self.client.post('/api/printer/profiles', json=config or routing_config())
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()['routing']

    def seed(self):
        data = server.load()
        data['settings']['printer'].update(auto_print_kitchen=True, auto_print_receipt=False)
        data['menu']['السندويشات'][0].update(kitchen_station='grill', unit='وجبة')
        data['menu']['السندويشات'].append({'id': 2, 'name': 'عصير', 'price': 30, 'kitchen_station': 'drinks'})
        server.save(data)
        self.configure()

    def sale(self):
        return self.client.post('/api/orders', json={'items': [{'product_id': 1, 'quantity': 2}, {'product_id': 2, 'quantity': 1}],
                                                     'payment': 'نقدي', 'type': 'سفري', 'kitchen_release': 'now'})

    def test_profiles_persist_and_do_not_modify_legacy_settings_or_menu(self):
        before = server.load()
        config = routing_config()
        config['profiles'].append({'id': 'a4', 'name': 'المكتب', 'paper_width': 'A4', 'connection': 'windows', 'printer_name': "Office ' A4"})
        config['profiles'].append({'id': 'usb', 'name': 'الكاشير USB', 'paper_width': 50, 'connection': 'usb', 'printer_name': 'USB Queue'})
        config['report_printer_id'] = 'a4'
        self.configure(config)
        result = self.client.get('/api/printer/profiles').get_json()
        self.assertEqual(result['routing'], config)
        after = server.load()
        self.assertEqual(before['settings']['printer'], after['settings']['printer'])
        self.assertEqual(before['menu'], after['menu'])
        self.assertEqual(result['stations'], server.KITCHEN_STATION_LABELS)
        # Saving the old screen must not discard the independently stored routing.
        self.assertEqual(self.client.post('/api/printer/settings', json={'paper_width': 80}).status_code, 200)
        self.assertEqual(server.load()['settings']['printer_routing'], config)

    def test_profile_validation_is_atomic_and_strict(self):
        self.configure()
        before = deepcopy(server.load()['settings']['printer_routing'])
        invalid = []
        for key, value in [('paper_width', 58), ('paper_width', 112), ('paper_width', 80.0), ('paper_width', True),
                           ('connection', 'serial'), ('host', 'host.example'), ('host', '127.0.0.1\nBAD'),
                           ('port', 0), ('port', 65536), ('port', '9100'), ('name', '\x1eBAD')]:
            cfg = routing_config(); cfg['profiles'][0][key] = value; invalid.append(cfg)
        cfg = routing_config(); cfg['profiles'][0]['paper_width'] = 'A4'; invalid.append(cfg)
        cfg = routing_config(); cfg['profiles'][1]['id'] = 'default'; invalid.append(cfg)
        cfg = routing_config(); cfg['profiles'][1]['name'] = 'الافتراضية'; invalid.append(cfg)
        cfg = routing_config(); cfg['invoice_printer_id'] = 'missing'; invalid.append(cfg)
        cfg = routing_config(); cfg['station_printers'] = {'unknown': 'default'}; invalid.append(cfg)
        cfg = routing_config(); cfg['station_printers'] = {'grill': 'missing'}; invalid.append(cfg)
        cfg = routing_config(); cfg['invoice_printer_id'] = []; invalid.append(cfg)
        cfg = routing_config(); cfg['station_printers'] = {'grill': []}; invalid.append(cfg)
        cfg = routing_config(); cfg['profiles'][0] = {'id': 'usb', 'name': 'USB', 'paper_width': 50, 'connection': 'usb', 'printer_name': ''}; invalid.append(cfg)
        invalid.extend([None, [], {'profiles': {}}, {'profiles': [None]}])
        for index, cfg in enumerate(invalid):
            with self.subTest(index=index):
                response = self.client.post('/api/printer/profiles', json=cfg)
                self.assertEqual(response.status_code, 400, response.get_json())
                self.assertEqual(server.load()['settings']['printer_routing'], before)
        self.assertEqual(self.client.post('/api/printer/profiles', json={'profiles': [], 'station_printers': {}}).status_code, 200)

    def test_rbac_blocks_nonmanager_profiles_views_print_and_tests(self):
        paths = [('get', '/api/printer/profiles'), ('post', '/api/printer/profiles'),
                 ('post', '/api/printer/profiles/default/test'), ('get', '/api/reports/daily-items/v2'),
                 ('get', '/api/reports/closing-count/v2'), ('post', '/api/printer/daily-report/v2/print'),
                 ('post', '/api/printer/closing-count/v2/print')]
        from permissions import allowed_roles_for_request
        for method, path in paths:
            self.assertEqual(allowed_roles_for_request(method, path), {'manager'})
        for role in ('cashier', 'supervisor', 'waiter'):
            with self.client.session_transaction() as session:
                session['role'] = role; session['username'] = role
            for method, path in paths:
                with self.subTest(role=role, path=path):
                    self.assertEqual(getattr(self.client, method)(path).status_code, 403)

    def test_successful_station_routes_only_its_items_and_missing_station_falls_back(self):
        self.seed()
        with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted', 'message': 'accepted'}) as submit:
            response = self.sale()
            self.assertEqual(response.status_code, 200)
            server.PRINT_QUEUE.join()
        calls = submit.call_args_list
        self.assertEqual([c.args[0] for c in calls], ['127.0.0.2', '127.0.0.1'])
        self.assertIn('سندويش اختبار', calls[0].args[2]); self.assertNotIn('عصير', calls[0].args[2])
        self.assertIn('عصير', calls[1].args[2]); self.assertNotIn('سندويش اختبار', calls[1].args[2])
        self.assertIn('تعذر طباعة القسم المشروبات', calls[1].args[2])
        saved = server.load()
        events = saved['print_log'][-1]['routing_events']
        self.assertFalse(events[0]['fallback']); self.assertTrue(events[1]['fallback'])
        self.assertEqual(saved['orders'][0]['total'], 50)
        self.assertEqual([i['unit'] for i in saved['orders'][0]['items']], ['وجبة', 'قطعة'])
        self.assertEqual(len([r for r in saved['audit_log'] if r.get('action') == 'kitchen_print_routing']), 2)

    def test_disconnected_or_exception_station_falls_back_with_audit_and_sale_persisted_first(self):
        for failure in ('return', 'exception'):
            with self.subTest(failure=failure):
                self.seed()
                calls = []
                def send(host, port, text, *args):
                    # All sends happen after both order and cashbook were persisted.
                    saved = server.load()
                    self.assertTrue(saved['orders'])
                    self.assertTrue(saved['cash_movements'])
                    calls.append((host, text))
                    if host == '127.0.0.2':
                        if failure == 'exception':
                            raise OSError('unplugged')
                        return {'ok': False, 'status': 'failed', 'message': 'offline'}
                    return {'ok': True, 'status': 'submitted', 'message': 'accepted'}
                with patch.object(server, 'submit_network_raw_print', side_effect=send):
                    response = self.sale(); server.PRINT_QUEUE.join()
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.get_json()['ok'])
                self.assertEqual([host for host, text in calls], ['127.0.0.2', '127.0.0.1', '127.0.0.1'])
                self.assertIn('تعذر طباعة القسم الشواية', calls[1][1])
                entry = [r for r in server.load()['print_log'] if r['type'] == 'kitchen'][-1]
                self.assertEqual(entry['status'], 'submitted')
                self.assertEqual(entry['routing_events'][0]['fallback_status'], 'submitted')
                self.assertIn('تعذر طباعة القسم الشواية', entry['message'])

    def test_all_printers_fail_and_full_queue_never_lose_sale_or_accounting(self):
        self.seed()
        with patch.object(server, 'submit_network_raw_print', side_effect=RuntimeError('driver failed')):
            response = self.sale(); server.PRINT_QUEUE.join()
        self.assertEqual(response.status_code, 200)
        saved = server.load()
        self.assertEqual(saved['orders'][0]['total'], 50)
        self.assertEqual(saved['print_log'][-1]['status'], 'failed')
        self.assertEqual(len(saved['print_log'][-1]['routing_events']), 2)
        with patch.object(server.PRINT_QUEUE, 'put_nowait', side_effect=server.queue.Full):
            response = self.sale()
        self.assertEqual(response.status_code, 200)
        saved = server.load()
        self.assertEqual(len(saved['orders']), 2)
        self.assertEqual(sum(o['total'] for o in saved['orders']), 100)
        self.assertEqual(saved['print_log'][-1]['status'], 'failed')

    def test_windows_offline_station_is_not_submitted_and_falls_back_to_network(self):
        self.seed()
        config = routing_config()
        config['profiles'][1] = {'id': 'grill', 'name': 'الشواية USB', 'paper_width': 50, 'connection': 'usb', 'printer_name': 'USB Grill'}
        self.configure(config)
        statuses = [{'name': 'USB Grill', 'work_offline': True, 'status': 'offline', 'status_code': 7}]
        with patch.object(server, 'list_windows_printer_status', return_value=statuses) as status, \
             patch.object(server, 'submit_silent_thermal_print') as usb, \
             patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}) as network:
            response = self.sale(); server.PRINT_QUEUE.join()
        self.assertEqual(response.status_code, 200)
        usb.assert_not_called(); status.assert_called_once()
        self.assertEqual(network.call_args_list[0].args[0], '127.0.0.1')
        self.assertIn('تعذر طباعة القسم الشواية', network.call_args_list[0].args[2])
        event = server.load()['print_log'][-1]['routing_events'][0]
        self.assertEqual(event['primary_status'], 'disconnected')

    def test_reprint_and_retry_use_new_invoice_profile_with_legacy_target_empty(self):
        self.seed()
        with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}):
            response = self.sale(); server.PRINT_QUEUE.join()
        order_id = response.get_json()['id']
        with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}) as send:
            response = self.client.post('/api/printer/orders/' + order_id + '/print', json={'type': 'receipt'})
            server.PRINT_QUEUE.join()
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertTrue(response.get_json()['ok'])
        self.assertEqual(send.call_args.args[0], '127.0.0.1')
        data = server.load()
        data['print_log'].append({'id': 'retry-test', 'order_id': order_id, 'type': 'receipt', 'status': 'failed', 'resolved': False})
        server.save(data)
        with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}) as send:
            response = self.client.post('/api/printer/orders/' + order_id + '/retry', json={'type': 'receipt'})
            server.PRINT_QUEUE.join()
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(send.call_args.args[0], '127.0.0.1')
        self.assertFalse(server.load()['settings']['printer']['auto_print_receipt'])

    def test_units_are_optional_preserve_old_products_and_snapshot_server_value_only(self):
        before = deepcopy(server.load()['menu'])
        self.client.get('/api/menu')
        self.assertEqual(server.load()['menu'], before)
        self.assertEqual(self.client.put('/api/product/1', json={'price': 12}).status_code, 200)
        self.assertNotIn('unit', server.load()['menu']['السندويشات'][0])
        self.assertEqual(self.client.put('/api/product/1', json={'unit': 'كغ'}).status_code, 200)
        approved, error = server.approved_order_items(server.load(), [{'product_id': 1, 'quantity': 1, 'unit': 'مزور'}])
        self.assertIsNone(error); self.assertEqual(approved[0]['unit'], 'كغ')
        for value in ['x' * 25, 'كغ\nTEST']:
            self.assertEqual(self.client.put('/api/product/1', json={'unit': value}).status_code, 400)
        response = self.client.post('/api/product', json={'category': 'السندويشات', 'id': 9, 'name': 'جديد', 'price': 30})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(server.load()['menu']['السندويشات'][-1]['unit'], 'قطعة')

    def test_daily_totals_product_flag_defaults_off_and_is_snapshotted_on_sale(self):
        response = self.client.post('/api/product', json={
            'category': 'السندويشات', 'id': 3, 'name': 'خبز إضافي', 'price': 5, 'unit': 'قطعة',
        })
        self.assertEqual(response.status_code, 200)
        saved_product = next(row for row in server.load()['menu']['السندويشات'] if row['id'] == 3)
        self.assertFalse(saved_product['include_in_daily_totals'])
        response = self.client.put('/api/product/3', json={
            'name': 'خبز إضافي', 'price': 5, 'include_in_daily_totals': True,
        })
        self.assertEqual(response.status_code, 200)
        response = self.client.put('/api/product/1', json={'include_in_daily_totals': True})
        self.assertEqual(response.status_code, 200)
        saved_product = next(row for row in server.load()['menu']['السندويشات'] if row['id'] == 1)
        self.assertTrue(saved_product['include_in_daily_totals'])
        self.seed()
        response = self.sale()
        self.assertEqual(response.status_code, 200)
        snapshots = {row['product_id']: row['include_in_daily_totals'] for row in server.load()['orders'][0]['items']}
        self.assertEqual(snapshots, {1: True, 2: False})

    def test_invalid_preexisting_unit_metadata_does_not_block_sale_or_rewrite_product(self):
        data = server.load()
        data['menu']['السندويشات'][0]['unit'] = 'وحدة\x01قديمة'
        server.save(data)
        response = self.client.post('/api/orders', json={'items': [{'product_id': 1, 'quantity': 1}], 'payment': 'نقدي', 'type': 'سفري'})
        self.assertEqual(response.status_code, 200, response.get_json())
        saved = server.load()
        self.assertEqual(saved['menu']['السندويشات'][0]['unit'], 'وحدة\x01قديمة')
        self.assertEqual(saved['orders'][0]['items'][0]['unit'], 'قطعة')

    def report_fixture(self):
        data = server.load()
        item = {'name': 'اسم عربي طويل جدًا للاختبار دون قص الاسم أو استبداله بنقاط', 'quantity': 2, 'price': 12500, 'unit': 'وجبة'}
        stamp = self.today + 'T12:00:00'
        data['orders'] = [{'id': 'ORD-9999', 'timestamp': stamp, 'subtotal': 25000, 'discount_total': 100,
                           'rounding_adjustment': 5, 'total': 24905, 'items': [item], 'payment': 'نقدي', 'cash_amount': 24905},
                          {'id': 'ORD-9998', 'timestamp': stamp, 'total': 600, 'items': [dict(item, quantity=1, price=600)]},
                          {'id': 'ORD-9997', 'timestamp': stamp, 'total': 600, 'items': [dict(item, quantity=1, price=600, unit='كغ')]},
                          {'id': 'ORD-VOID', 'timestamp': stamp, 'total': 100, 'voided': True, 'items': [dict(item, name='ملغى')]},
                          {'id': 'ORD-PENDING', 'timestamp': stamp, 'total': 100, 'payment_status': 'pending_delivery', 'items': [dict(item, name='معلق')]}]
        data['orders_archive'] = [{'id': 'ORD-OLD', 'timestamp': stamp, 'total': 300, 'items': [{'name': 'قديم', 'quantity': 3, 'price': 100}]}]
        data['expenses'] = [{'id': 1, 'date': self.today, 'amount_base': 5, 'amount': 5}]
        server.save(data, [o['id'] for o in data['orders'] + data['orders_archive']])
        return data

    def test_enriched_views_preserve_every_legacy_field_and_historical_snapshots(self):
        self.report_fixture()
        before = deepcopy(server.load())
        for kind in ('daily-items', 'closing-count'):
            old = self.client.get('/api/reports/' + kind).get_json()
            new = self.client.get('/api/reports/' + kind + '/v2').get_json()
            self.assertEqual({k: new[k] for k in old}, old)
            rows = new['item_details']
            self.assertEqual(len(rows), 4)
            self.assertEqual(sorted((r['unit'], r['unit_price']) for r in rows if r['name'] != 'قديم'), [('كغ', 600), ('وجبة', 600), ('وجبة', 12500)])
            self.assertEqual(next(r for r in rows if r['name'] == 'قديم')['unit'], 'قطعة')
        after = server.load()
        self.assertEqual(before['orders'], after['orders'])
        self.assertEqual(before['orders_archive'], after['orders_archive'])
        self.assertEqual(before['menu'], after['menu'])

    def test_original_print_paths_use_profile_width_and_enrichment_but_return_legacy_data(self):
        self.report_fixture()
        for width in (50, 80, 'A4'):
            config = routing_config()
            if width == 'A4':
                config['profiles'][0].update(paper_width='A4', connection='windows', printer_name='A4 queue')
                config['profiles'][0].pop('host'); config['profiles'][0].pop('port')
            else: config['profiles'][0]['paper_width'] = width
            self.configure(config)
            for path, kind in (('daily-report', 'daily-items'), ('closing-count', 'closing-count')):
                with self.subTest(width=width, kind=kind):
                    with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}) as thermal, \
                         patch.object(server, 'submit_a4_windows_print', return_value={'ok': True, 'status': 'submitted'}) as a4:
                        response = self.client.post('/api/printer/' + path + '/print', json={'date': self.today})
                    body = response.get_json(); self.assertTrue(body['ok'], body)
                    old = self.client.get('/api/reports/' + kind).get_json(); old.pop('ok')
                    self.assertEqual(body['report'], old)
                    text = a4.call_args.args[1] if width == 'A4' else thermal.call_args.args[2]
                    if width != 'A4': self.assertEqual(thermal.call_args.args[4], width)
                    self.assertIn('12,500', text); self.assertIn('26,405', text); self.assertIn('وجبة', text)
                    self.assertIn('اسم عربي طويل جدًا للاختبار دون قص الاسم أو استبداله بنقاط', text)
                    self.assertNotIn('ORD-', text); self.assertNotIn('ملغى', text)
                    self.assertNotIn('\x02معلق\n', text)

    def test_default_invoice_profile_not_legacy_target(self):
        self.configure()
        data = server.load()
        data['settings']['printer'].update(printer_name='DO NOT USE', auto_print_receipt=True)
        with patch.object(server, 'submit_network_raw_print', return_value={'ok': True, 'status': 'submitted'}) as submit:
            log = server.queue_thermal_print(data, {'id': 'TEST', 'items': []}, 'receipt', wait=True)
        self.assertEqual(log['status'], 'submitted')
        self.assertEqual(submit.call_args.args[0], '127.0.0.1')

    def test_manual_reports_do_not_use_windows_default_or_change_settings(self):
        data = server.load()
        data['settings']['printer'] = {'paper_width': 80}
        before = deepcopy(data['settings'])
        with patch.object(server.sys, 'platform', 'win32'), \
             patch.object(server, 'get_default_windows_printer', return_value='Windows Default') as get_default:
            printer = server._report_printer_for_manual_print(data)
        self.assertEqual(printer, {'paper_width': 80})
        self.assertEqual(data['settings'], before)
        get_default.assert_not_called()
        self.assertFalse(server.routing_enabled(data))


class Phase5RenderTests(unittest.TestCase):
    def test_windows_error_paused_and_offline_states_are_unavailable(self):
        from print_routing import windows_unavailable
        for state in ({'work_offline': True}, {'status': 'error'}, {'status': 'paused'}, {'printer_state': 1},
                      {'printer_state': 2}, {'printer_state': 128}, {'status_code': 7}, None):
            with self.subTest(state=state):
                self.assertTrue(windows_unavailable(state))
        self.assertFalse(windows_unavailable({'status': 'ready', 'status_code': 4, 'printer_state': 1024}))

    def test_50_two_rows_80_single_row_a4_table_and_atomic_numbers(self):
        rows = [{'name': 'منتج', 'quantity': 1000, 'unit': 'قطعة', 'unit_price': 1234567, 'total': 1234567000}]
        for width, count in ((50, 2), (80, 2), ('A4', 2)):
            commands = detail_commands(rows, width)
            self.assertEqual(sum(line.startswith(server.RECEIPT_RS + 'ROW') for line in commands), count)
            self.assertIn('1,000 قطعة', '\n'.join(commands))
            self.assertIn('1,234,567,000', '\n'.join(commands))
            if width != 50:
                self.assertIn('القيمة بعد الخصم', '\n'.join(commands))
        self.assertEqual(detail_commands(rows, 50)[2].split(server.RECEIPT_US)[5:], ['منتج'])
        self.assertEqual(len(detail_commands(rows, 80)[-1].split(server.RECEIPT_US)[5:]), 4)
        for width, dots in ((50, 320), (80, 576)):
            short = '\n'.join(detail_commands(rows, width))
            long = '\n'.join(detail_commands([dict(rows[0], name='اسم عربي طويل جدًا يحتاج التفافًا داخل عمود الاسم ' * 12)], width))
            small = server.render_escpos_raster_payload(short, width)
            large = server.render_escpos_raster_payload(long, width)
            self.assertEqual(int.from_bytes(large[6:8], 'little') * 8, dots)
            self.assertGreater(int.from_bytes(large[8:10], 'little'), int.from_bytes(small[8:10], 'little'))

    def test_a4_pagination_and_nonwindows_not_fake_success(self):
        text = '\n'.join(detail_commands([{'name': 'سطر عربي', 'quantity': 1, 'unit': 'قطعة', 'unit_price': 1000, 'total': 1000}] * 80, 'A4'))
        pages = paginate_structured(text, server._a4_render_command)
        self.assertGreater(len(pages), 1)
        self.assertTrue(all(p.size == (1440, 2036) for p in pages))
        import paper_printing
        with patch.object(paper_printing.sys, 'platform', 'linux'):
            result = paper_printing.submit_a4_windows_print('A4', text, server._a4_render_command)
        self.assertFalse(result['ok']); self.assertEqual(result['status'], 'unavailable')

    def test_unknown_historical_price_is_not_replaced_by_current_menu(self):
        rows = item_details([{'items': [{'name': 'قديم بلا سعر', 'qty': 2}]}])
        self.assertEqual(rows[0]['unit'], 'قطعة')
        self.assertIsNone(rows[0]['unit_price']); self.assertIsNone(rows[0]['total'])
        self.assertIn('—', '\n'.join(detail_commands(rows, 80)))


if __name__ == '__main__':
    unittest.main()
