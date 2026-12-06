"""فحص حسابات الفاتورة: خصم، تقريب، دفع مختلط، إلغاء، عملات. يطبع نتائج الفحص صراحةً."""
import unittest
import zipfile
import test_security_and_print as fx

server = fx.server


class CheckoutMathAudit(unittest.TestCase):
    def setUp(self):
        self.f = fx.SecurityAndPrintTests(); self.f.setUp(); self.c = self.f.client
        d = server.load()
        d['menu'] = {'عام': [
            {'id': 1, 'name': 'أ', 'price': 10, 'recipe': []},
            {'id': 2, 'name': 'ب', 'price': 3.33, 'recipe': [],
             'modifiers': [{'name': 'جبنة', 'price': 1.11}]},
            {'id': 3, 'name': 'ج', 'price': 35000, 'recipe': []},
        ]}
        server.save(d)

    def tearDown(self):
        self.f.tearDown()

    def post(self, **kw):
        return self.c.post('/api/orders', json=kw)

    def test_basic_and_rounding(self):
        self.f.login('cashier', 'cashier-pass')
        r = self.post(items=[{'product_id': 2, 'quantity': 3, 'modifiers': [{'name': 'جبنة'}]}])
        self.assertEqual(r.get_json()['total'], round((3.33 + 1.11) * 3, 2))  # 13.32
        r = self.post(items=[{'product_id': 3, 'quantity': 3}], discount_pct=7.5)
        self.assertEqual(r.get_json()['total'], 97125.0)

    def test_item_note_is_saved_with_server_approved_order_line(self):
        self.f.login('cashier', 'cashier-pass')
        response = self.post(items=[{'product_id': 1, 'quantity': 1, 'note': 'بدون مخلل،\nصوص على جنب'}])
        self.assertEqual(response.status_code, 200)
        order = self.c.get(f"/api/order/{response.get_json()['id']}").get_json()
        self.assertEqual(order['items'][0]['note'], 'بدون مخلل، صوص على جنب')

    def test_held_cart_keeps_item_note(self):
        items, error = server.sanitize_held_items([
            {'id': 1, 'name': 'شاورما', 'price': 10, 'quantity': 1, 'note': 'بدون مخلل'}
        ])
        self.assertIsNone(error)
        self.assertEqual(items[0]['note'], 'بدون مخلل')

    def test_client_cannot_inject_price_or_fractional_qty(self):
        self.f.login('cashier', 'cashier-pass')
        r = self.post(items=[{'product_id': 1, 'quantity': 1, 'price': 0.01}])
        self.assertEqual(r.get_json()['total'], 10)
        self.assertEqual(self.post(items=[{'product_id': 1, 'quantity': 1.5}]).status_code, 400)
        self.assertEqual(self.post(items=[{'product_id': 1, 'quantity': -1}]).status_code, 400)
        self.assertEqual(self.post(items=[{'product_id': 1, 'quantity': 0}]).status_code, 400)

    def test_percent_discount_over_limit_needs_approval(self):
        self.f.login('cashier', 'cashier-pass')
        self.assertEqual(self.post(items=[{'product_id': 1, 'quantity': 1}], discount_pct=50).status_code, 403)

    def test_FINDING_fixed_discount_bypasses_approval(self):
        """الخصم بمبلغ ثابت لا يحتاج موافقة افتراضياً (discount_amount_limit=0 تعني معطّل)."""
        self.f.login('cashier', 'cashier-pass')
        r = self.post(items=[{'product_id': 3, 'quantity': 1}], discount_amount=35000)
        self.assertEqual(r.status_code, 403)  # after fix: needs manager approval

    def test_mixed_payment_must_match_total(self):
        self.f.login('cashier', 'cashier-pass')
        it = [{'product_id': 1, 'quantity': 3}]
        self.assertEqual(self.post(items=it, payment='مختلط', cash_amount=10, card_amount=19.99).status_code, 400)
        self.assertEqual(self.post(items=it, payment='مختلط', cash_amount=10, card_amount=20).status_code, 200)

    def test_full_sham_cash_is_not_cash_and_persists_in_payment_ledger_and_reports(self):
        self.f.login('cashier', 'cashier-pass')
        response = self.post(items=[{'product_id': 1, 'quantity': 1}], payment='شام كاش',
                             sham_cash_reference='SHAM-TEST-1', cash_received=0)
        self.assertEqual(response.status_code, 200, response.get_json())
        order = self.c.get(f"/api/order/{response.get_json()['id']}").get_json()
        self.assertEqual(order['total'], 10)
        self.assertEqual(order['cash_amount'], 0)
        self.assertEqual(order['card_amount'], 0)
        self.assertEqual(order['sham_cash_amount'], 10)
        self.assertEqual(order['cash_received'], 0)
        self.assertEqual(order['change_due'], 0)
        self.assertEqual(order['sham_cash_reference'], 'SHAM-TEST-1')
        data = server.load()
        for receipt in (server.thermal_receipt_text(data, order), server.thermal_receipt_structured(data, order)):
            self.assertIn('شام كاش', receipt)
            self.assertIn('SHAM-TEST-1', receipt)
            self.assertNotIn('المبلغ المستلم', receipt)
            self.assertNotIn('الباقي', receipt)

        persisted = server.load()
        self.assertEqual(len(persisted['payment_movements']), 1)
        self.assertEqual(persisted['payment_movements'][0]['channel'], 'wallet/sham_cash')
        self.assertEqual(persisted['payment_movements'][0]['amount_base'], 10)
        self.assertEqual(persisted.get('cash_movements', []), [])
        shift = self.c.get('/api/shifts/current').get_json()
        self.assertEqual((shift['sales'], shift['cash'], shift['card'], shift['sham_cash']), (10, 0, 0, 10))

        self.f.login('manager', 'manager-pass')
        analytics = self.c.get('/api/analytics?period=daily').get_json()
        self.assertEqual(analytics['total_sales'], 10)
        self.assertEqual(analytics['total_cash'], 0)
        self.assertEqual(analytics['total_card'], 0)
        self.assertEqual(analytics['total_sham_cash'], 10)
        financial = server.financial_report_payload(server.load(), 'daily')
        self.assertEqual(financial['summary']['sales'], 10)
        self.assertEqual(financial['summary']['cash_in'], 0)
        self.assertEqual(financial['summary']['sham_cash_sales'], 10)
        self.assertEqual(financial['cashier_summary'][0]['sham_cash'], 10)
        self.assertEqual(financial['paymentbook'][0]['channel'], 'wallet/sham_cash')
        workbook = zipfile.ZipFile(server.create_financial_xlsx(financial))
        payment_sheet = workbook.read('xl/worksheets/sheet5.xml').decode('utf-8')
        invoice_sheet = workbook.read('xl/worksheets/sheet3.xml').decode('utf-8')
        self.assertIn('wallet/sham_cash', payment_sheet)
        self.assertIn('SHAM-TEST-1', invoice_sheet)
        closed = self.c.post('/api/shifts/close', json={'reason': 'تحقق شام كاش'}).get_json()['shift']
        self.assertEqual(closed['expected_cash'], 0)
        self.assertEqual(closed['sham_cash'], 10)

    def test_mixed_cash_wallet_and_card_wallet_split_channels_and_exact_sales(self):
        self.f.login('cashier', 'cashier-pass')
        items = [{'product_id': 1, 'quantity': 3}]
        cash_wallet = self.post(items=items, payment='مختلط', cash_amount=10, card_amount=0,
                                sham_cash_amount=20, sham_cash_reference='CASH-WALLET', cash_received=10)
        card_wallet = self.post(items=items, payment='مختلط', cash_amount=0, card_amount=10,
                                sham_cash_amount=20, sham_cash_reference='CARD-WALLET', cash_received=0)
        self.assertEqual(cash_wallet.status_code, 200, cash_wallet.get_json())
        self.assertEqual(card_wallet.status_code, 200, card_wallet.get_json())
        data = server.load()
        self.assertEqual([(row['channel'], row['amount']) for row in data['cash_movements']],
                         [('cash', 10), ('card', 10)])
        wallet_rows = [row for row in data['payment_movements'] if row['direction'] == 'in']
        self.assertEqual([row['amount'] for row in wallet_rows], [20, 20])
        for result in (cash_wallet, card_wallet):
            order = self.c.get(f"/api/order/{result.get_json()['id']}").get_json()
            self.assertEqual(order['cash_amount'] + order['card_amount'] + order['sham_cash_amount'], order['total'])
            self.assertEqual(order['change_due'], 0)
        self.f.login('manager', 'manager-pass')
        analytics = self.c.get('/api/analytics?period=daily').get_json()
        self.assertEqual(analytics['total_sales'], 60)
        self.assertEqual(analytics['total_cash'], 10)
        self.assertEqual(analytics['total_card'], 10)
        self.assertEqual(analytics['total_sham_cash'], 40)
        self.assertEqual(analytics['total_cash'] + analytics['total_card'] + analytics['total_sham_cash'],
                         analytics['total_sales'])
        closed = self.c.post('/api/shifts/close', json={'reason': 'تحقق مختلط'}).get_json()['shift']
        self.assertEqual(closed['expected_cash'], 10)
        self.assertEqual(closed['sham_cash'], 40)

    def test_mixed_foreign_currency_uses_exact_base_wallet_remainder(self):
        self.f.login('manager', 'manager-pass')
        data = server.load()
        data['settings'].update(currency='USD', usd_rate=15000)
        server.save(data)
        response = self.post(items=[{'product_id': 3, 'quantity': 1}], payment='مختلط',
                             cash_amount=1, card_amount=0, sham_cash_amount_base=20000,
                             cash_received=1, sham_cash_reference='FX-WALLET')
        self.assertEqual(response.status_code, 200, response.get_json())
        order = self.c.get(f"/api/order/{response.get_json()['id']}").get_json()
        self.assertEqual(order['total'], 35000)
        self.assertEqual(order['cash_amount'], 15000)
        self.assertEqual(order['sham_cash_amount'], 20000)
        self.assertEqual(order['cash_amount'] + order['sham_cash_amount'], order['total'])

        mismatch = self.post(items=[{'product_id': 3, 'quantity': 1}], payment='مختلط',
                             cash_amount=1, card_amount=0, sham_cash_amount=1.33, cash_received=1)
        self.assertEqual(mismatch.status_code, 400)

    def test_wallet_split_and_item_edit_keep_payment_allocation_and_record_deltas(self):
        self.f.login('cashier', 'cashier-pass')
        created = self.post(items=[{'product_id': 1, 'quantity': 1},
                                   {'product_id': 2, 'quantity': 1, 'modifiers': [{'name': 'جبنة'}]}],
                            payment='مختلط', cash_amount=7.22, card_amount=0, sham_cash_amount=7.22,
                            cash_received=7.22, sham_cash_reference='SPLIT-REF')
        self.assertEqual(created.status_code, 200, created.get_json())
        order_id = created.get_json()['id']
        split = self.c.post(f'/api/orders/{order_id}/split', json={'item_indexes': [0]})
        self.assertEqual(split.status_code, 200, split.get_json())
        original = split.get_json()['original_order']
        moved = split.get_json()['new_order']
        self.assertEqual(server.round_money(original['cash_amount'] + moved['cash_amount']), 7.22)
        self.assertEqual(server.round_money(original['sham_cash_amount'] + moved['sham_cash_amount']), 7.22)
        self.assertEqual(original['cash_amount'] + original['sham_cash_amount'], original['total'])
        self.assertEqual(moved['cash_amount'] + moved['sham_cash_amount'], moved['total'])
        net_wallet = sum(row['amount'] if row['direction'] == 'in' else -row['amount']
                         for row in server.load()['payment_movements'])
        self.assertEqual(server.round_money(net_wallet), 7.22)

        sham_only = self.post(items=[{'product_id': 1, 'quantity': 1}], payment='شام كاش',
                              sham_cash_reference='EDIT-REF')
        self.assertEqual(sham_only.status_code, 200)
        edit_id = sham_only.get_json()['id']
        cash_before_edit = list(server.load()['cash_movements'])
        edited = self.c.post(f'/api/orders/{edit_id}/edit-items', json={
            'username': 'manager', 'password': 'manager-pass', 'reason': 'زيادة كمية شام كاش',
            'items': [{'product_id': 1, 'quantity': 2}],
        })
        self.assertEqual(edited.status_code, 200, edited.get_json())
        saved = self.c.get(f'/api/order/{edit_id}').get_json()
        self.assertEqual(saved['total'], 20)
        self.assertEqual(saved['sham_cash_amount'], 20)
        self.assertEqual(server.load()['cash_movements'], cash_before_edit)

    def test_legacy_payment_channel_fallback_and_wallet_refund_require_manager(self):
        self.assertEqual(server.order_payment_channels({'total': 12, 'payment': 'نقدي'})['cash'], 12)
        self.assertEqual(server.order_payment_channels({'total': 12, 'payment': 'بطاقة'})['card'], 12)
        self.assertEqual(server.order_payment_channels({'total': 12, 'payment': 'شام كاش'})['wallet/sham_cash'], 12)

        self.f.login('cashier', 'cashier-pass')
        created = self.post(items=[{'product_id': 1, 'quantity': 1}], payment='شام كاش')
        order_id = created.get_json()['id']
        denied = self.c.post(f'/api/orders/{order_id}/void', json={'reason': 'استرجاع محفظة'})
        self.assertEqual(denied.status_code, 403)
        self.f.login('manager', 'manager-pass')
        before_cash = list(server.load().get('cash_movements', []))
        voided = self.c.post(f'/api/orders/{order_id}/void', json={'reason': 'استرجاع محفظة'})
        self.assertEqual(voided.status_code, 200, voided.get_json())
        data = server.load()
        self.assertEqual(data.get('cash_movements', []), before_cash)
        self.assertEqual(data['payment_movements'][-1]['direction'], 'out')
        self.assertEqual(data['payment_movements'][-1]['channel'], 'wallet/sham_cash')
        self.assertEqual(data['payment_movements'][-1]['amount'], 10)

    def test_sham_cash_rejects_cash_received_and_amount_mismatch(self):
        self.assertIsNotNone(server.normalize_payment(10, {'payment': 'شام كاش', 'cash_received': 1})[1])
        self.assertIsNotNone(server.normalize_payment(10, {'payment': 'شام كاش', 'sham_cash_amount': 9.99})[1])
        self.assertIsNotNone(server.normalize_payment(10, {
            'payment': 'مختلط', 'cash_amount': 0, 'card_amount': 0,
            'sham_cash_amount': 10, 'cash_received': 1,
        })[1])

    def test_void_reverses_cash_exactly(self):
        self.f.login('manager', 'manager-pass')
        oid = self.post(items=[{'product_id': 3, 'quantity': 2}], payment='نقدي').get_json()['id']
        cb = self.c.get('/api/cashbook/summary').get_json()
        self.assertEqual(cb['cash_in'], 70000)
        r = self.c.post(f'/api/orders/{oid}/void', json={'reason': 't'})
        self.assertTrue(r.get_json()['ok'])
        cb = self.c.get('/api/cashbook/summary').get_json()
        print('\n[void] cashbook after void:', {k: cb.get(k) for k in ('cash_in', 'cash_out', 'net', 'balance')})
        self.assertEqual(cb['cash_in'] - cb['cash_out'], 0)
        self.assertEqual(self.c.post(f'/api/orders/{oid}/void', json={}).get_json().get('ok'), False)

    def test_usd_display_mode_order_total_stays_in_syp(self):
        self.f.login('manager', 'manager-pass')
        d = server.load(); d['settings'].update(currency='USD', usd_rate=15000); server.save(d)
        r = self.post(items=[{'product_id': 3, 'quantity': 1}]).get_json()
        o = [x for x in self.c.get('/api/orders').get_json()][0]
        print('\n[USD mode] total=%s currency=%s rate=%s' % (r['total'], o.get('currency'), o.get('exchange_rate')))
        an = self.c.get('/api/analytics?period=daily').get_json()
        print('[USD mode] analytics keys sample:', {k: an.get(k) for k in ('total_sales', 'revenue', 'sales') if k in an})
        self.assertEqual(r['total'], 35000)

    def test_cashier_invoice_adjustment_is_signed_separate_and_cashbook_uses_net_paid(self):
        self.f.login('cashier', 'cashier-pass')
        positive = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=0.5,
                             cash_received=11)
        self.assertEqual(positive.status_code, 200)
        first = self.c.get(f"/api/order/{positive.get_json()['id']}").get_json()
        self.assertEqual(first['total'], 10.5)
        self.assertEqual(first['rounding_adjustment'], 0.5)
        self.assertEqual(first['discount_total'], 0)
        self.assertEqual(first['cashier_name'], 'cashier')
        self.assertEqual(first['rounding_adjustment_by'], 'cashier')
        self.assertTrue(first['rounding_adjustment_at'])
        self.assertEqual(first['cash_amount'], 10.5)
        self.assertEqual(first['cash_received'], 11)
        self.assertEqual(first['change_due'], 0.5)
        data = server.load()
        text_receipt = server.thermal_receipt_text(data, first)
        structured_receipt = server.thermal_receipt_structured(data, first)
        for receipt in (text_receipt, structured_receipt):
            self.assertIn('تسوية المبلغ', receipt)
            self.assertIn('المبلغ المستلم', receipt)
            self.assertIn('الباقي', receipt)

        negative = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=-0.5,
                             cash_received=10)
        self.assertEqual(negative.status_code, 200)
        second = self.c.get(f"/api/order/{negative.get_json()['id']}").get_json()
        self.assertEqual(second['total'], 9.5)
        self.assertEqual(second['rounding_adjustment'], -0.5)
        self.assertEqual(second['cash_amount'], 9.5)
        self.assertEqual(second['change_due'], 0.5)
        self.f.login('manager', 'manager-pass')
        self.assertEqual(self.c.get('/api/cashbook/summary').get_json()['cash_in'], 20)

    def test_adjustment_limit_is_inclusive_at_five_percent_and_requires_manager_above(self):
        self.f.login('cashier', 'cashier-pass')
        boundary = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=0.5)
        self.assertEqual(boundary.status_code, 200)

        over_limit = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=0.51)
        self.assertEqual(over_limit.status_code, 403)
        self.assertTrue(over_limit.get_json().get('approval_required'))

        approved = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=0.51,
                             manager_approval={'username': 'manager', 'password': 'manager-pass'})
        self.assertEqual(approved.status_code, 200)
        order = self.c.get(f"/api/order/{approved.get_json()['id']}").get_json()
        self.assertEqual(order['total'], 10.51)
        self.assertEqual(order['manager_approval']['approved_by'], 'manager')
        self.assertEqual(order['manager_approval']['rounding_adjustment'], 0.51)

    def test_cashier_rounding_limit_is_configurable_and_validated(self):
        self.f.login('manager', 'manager-pass')
        default = self.c.get('/api/settings/cashier-rounding-limit')
        self.assertEqual(default.status_code, 200)
        self.assertEqual(default.get_json()['limit_percent'], 5.0)
        for value in (-0.01, 100.01, 'NaN', 'invalid'):
            with self.subTest(value=value):
                self.assertEqual(self.c.post('/api/settings/cashier-rounding-limit',
                                             json={'limit_percent': value}).status_code, 400)
        saved = self.c.post('/api/settings/cashier-rounding-limit', json={'limit_percent': 10})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.get_json()['limit_percent'], 10.0)

        self.f.login('cashier', 'cashier-pass')
        self.assertEqual(self.c.get('/api/settings/cashier-rounding-limit').get_json()['limit_percent'], 10.0)
        self.assertEqual(self.c.post('/api/settings/cashier-rounding-limit',
                                     json={'limit_percent': 20}).status_code, 403)
        boundary = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=1.0)
        self.assertEqual(boundary.status_code, 200)
        over_limit = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=1.01)
        self.assertEqual(over_limit.status_code, 403)
        self.assertTrue(over_limit.get_json().get('approval_required'))

    def test_negative_invoice_and_underpayment_are_rejected(self):
        self.f.login('cashier', 'cashier-pass')
        negative_total = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=-10.01)
        self.assertEqual(negative_total.status_code, 400)
        underpaid = self.post(items=[{'product_id': 1, 'quantity': 1}], rounding_adjustment=-0.5,
                              cash_received=9)
        self.assertEqual(underpaid.status_code, 400)

    def test_foreign_currency_adjustment_and_change_are_stored_in_base_currency(self):
        self.f.login('manager', 'manager-pass')
        data = server.load()
        data['settings'].update(currency='USD', usd_rate=15000)
        server.save(data)
        response = self.post(items=[{'product_id': 3, 'quantity': 1}], rounding_adjustment=0.1,
                             cash_received=2.5)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['total'], 36500)
        order = self.c.get(f"/api/order/{response.get_json()['id']}").get_json()
        self.assertEqual(order['rounding_adjustment'], 1500)
        self.assertEqual(order['cash_received'], 37500)
        self.assertEqual(order['change_due'], 1000)
        self.assertEqual(order['cash_amount'], 36500)

    def test_foreign_cash_input_requires_a_valid_rate_but_legacy_zero_adjustment_remains_valid(self):
        self.f.login('manager', 'manager-pass')
        data = server.load()
        data['settings']['currency'] = 'USD'
        data['settings'].pop('usd_rate', None)
        server.save(data)

        entered_cash = self.post(items=[{'product_id': 1, 'quantity': 1}], cash_received=10)
        self.assertEqual(entered_cash.status_code, 400)
        self.assertIn('تحويل المبلغ المستلم', entered_cash.get_json()['error'])

        legacy_payload = self.post(items=[{'product_id': 1, 'quantity': 1}])
        self.assertEqual(legacy_payload.status_code, 200)
        self.assertEqual(legacy_payload.get_json()['total'], 10)

    def test_legacy_payment_payload_defaults_received_amount_to_due_total(self):
        normalized, error = server.normalize_payment(10, {'payment': 'نقدي'})
        self.assertIsNone(error)
        self.assertEqual(normalized['cash_amount'], 10)
        self.assertEqual(normalized['cash_received'], 10)
        self.assertEqual(normalized['change_due'], 0)

    def test_card_receipts_do_not_label_card_payment_as_cash_received(self):
        self.f.login('cashier', 'cashier-pass')
        response = self.post(items=[{'product_id': 1, 'quantity': 1}], payment='بطاقة')
        self.assertEqual(response.status_code, 200)
        order = self.c.get(f"/api/order/{response.get_json()['id']}").get_json()
        data = server.load()
        for receipt in (server.thermal_receipt_text(data, order), server.thermal_receipt_structured(data, order)):
            self.assertNotIn('المبلغ المستلم', receipt)


if __name__ == '__main__':
    unittest.main()
