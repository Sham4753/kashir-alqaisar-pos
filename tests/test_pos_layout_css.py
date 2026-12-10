import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'app'
CSS = (APP / 'pos-modern.css').read_text(encoding='utf-8')
PHASE_CSS = (APP / 'phase4-pos.css').read_text(encoding='utf-8')
LAYOUT_CSS = CSS + '\n' + PHASE_CSS
HTML = (APP / 'index.html').read_text(encoding='utf-8')


class PosLayoutTests(unittest.TestCase):
    def test_desktop_uses_catalog_and_compact_cart_columns(self):
        rules = re.findall(r'body\.caesar-page-index \.app \{([^}]*)\}', CSS)
        desktop = rules[0]
        self.assertIn('grid-template-columns: minmax(0, 1fr) minmax(330px, 370px);', desktop)
        self.assertIn('grid-template-areas: "main order";', desktop)
        self.assertNotIn('delivery', desktop)
        self.assertNotIn('!important', desktop)

    def test_tablet_and_mobile_keep_cart_drawer_without_delivery_drawer(self):
        self.assertIn('@media (max-width: 1080px)', CSS)
        self.assertRegex(CSS, r'\.order-panel\s*\{[^}]*position:\s*fixed;')
        self.assertRegex(CSS, r'\.mobile-cart-bar\s*\{[^}]*position:\s*fixed;')
        self.assertIn('body.caesar-page-index.cart-open .order-panel', CSS)
        self.assertIn('body.caesar-page-index.cart-open .cart-scrim', CSS)
        self.assertIn('id="openCartButton"', HTML)
        self.assertIn('aria-controls="orderPanel"', HTML)
        self.assertIn('id="cartScrim"', HTML)
        self.assertIn('id="closeCartButton"', HTML)
        self.assertNotIn('grid-area: delivery;', LAYOUT_CSS)

    def test_pending_delivery_is_a_dropdown_anchored_under_its_trigger(self):
        self.assertIn('.pending-delivery-dropdown { position: relative;', CSS)
        panel_rule = CSS.split('body.caesar-page-index .pending-delivery-panel {', 1)[1].split('}', 1)[0]
        self.assertIn('position: absolute;', panel_rule)
        self.assertIn('inset-block-start: calc(100% + 8px);', panel_rule)
        self.assertIn('opacity: 0;', panel_rule)
        self.assertIn('visibility: hidden;', panel_rule)
        self.assertIn('body.caesar-page-index.pending-delivery-open .pending-delivery-panel', CSS)
        self.assertNotIn('grid-area: delivery;', LAYOUT_CSS)
        self.assertLess(HTML.index('id="pendingDeliveryToggle"'), HTML.index('id="pendingDeliveryPanel"'))
        for role_id in ('cashierReprintButton', 'pendingDeliveryToggle', 'pendingDeliveryPanel', 'quickShamCashButton'):
            self.assertRegex(HTML, rf'id="{role_id}"[^>]*data-role="pos-operations"')
        self.assertIn('aria-controls="pendingDeliveryPanel"', HTML)
        self.assertIn('aria-expanded="false"', HTML)
        self.assertIn("requirement==='pos-operations'?['cashier','supervisor','manager'].includes(role)", HTML)

    def test_pending_delivery_dropdown_supports_pointer_escape_and_keyboard_focus(self):
        self.assertIn("event.target.closest('#pendingDeliveryDropdown')", HTML)
        self.assertIn("event.key==='Escape'", HTML)
        self.assertIn("document.getElementById('pendingDeliveryToggle').focus()", HTML)
        self.assertIn("toggle.setAttribute('aria-expanded',String(open))", HTML)
        self.assertIn("togglePendingDeliveryPanel(false)", HTML)
        self.assertIn('id="pendingDeliveryClose"', HTML)
        self.assertIn('pending-delivery-actions', HTML)
        self.assertIn("textContent='طباعة'", HTML)
        self.assertIn("textContent='تسوية'", HTML)
        self.assertIn("order.daily_no||order.display_no||order.id", HTML)
        self.assertIn("api('/api/printer/orders/'+encodeURIComponent(order.id)+'/print'", HTML)
        self.assertIn("JSON.stringify({type:'receipt'})", HTML)
        self.assertIn("return'عمر الطلب: أقل من دقيقة'", HTML)
        self.assertIn("return'عمر الطلب: '+minutes+' '+unit", HTML)
        self.assertIn("['cashier','supervisor','manager'].includes(state.user?.role)", HTML)

    def test_tablet_and_mobile_use_fixed_cart_drawer(self):
        self.assertIn('body.caesar-page-index.cart-open .order-panel', CSS)
        self.assertIn('body.caesar-page-index.cart-open .cart-scrim', CSS)
        self.assertIn('id="openCartButton"', HTML)
        self.assertIn('id="cartScrim"', HTML)

    def test_cashier_tools_category_all_search_and_theme_status_remain_visible(self):
        for button in ('clearButton', 'undoButton', 'holdButton', 'heldOrdersButton'):
            self.assertIn(f'id="{button}"', HTML)
        self.assertIn('.order-tools .icon-button svg { display: block;', CSS)
        self.assertIn('.icon-button.danger { color: var(--q-danger) !important;', CSS)
        self.assertIn('label.textContent=category', HTML)
        self.assertIn('.category > span:not(.category-icon)', CSS)
        self.assertIn('placeholder="بحث"', HTML)
        self.assertIn('padding-inline: 40px 34px !important;', CSS)
        self.assertIn('input[type="search"]::placeholder { color: var(--q-muted) !important;', CSS)
        self.assertIn('padding-inline: 38px 12px !important;', CSS)
        self.assertIn('direction: rtl; text-align: right;', CSS)
        self.assertIn('body.caesar-page-index .top-actions .connection-chip {\n  position: static;', CSS)
        self.assertIn('body.caesar-page-index .top-actions { padding-inline-start: 54px; }', CSS)

    def test_cashier_rail_has_only_required_shortcuts_and_delivery_badge(self):
        rail = re.search(r'<nav class="cashier-rail"[\s\S]*?</nav>', HTML).group(0)
        for required in ('/index.html', '/orders_list.html', '/kitchen.html', '/tables.html',
                         '/delivery.html', '/shift.html', 'id="cashierLockButton"',
                         'id="deliveryOpenCount"'):
            self.assertIn(required, rail)
        self.assertIn('data-role="cashier"', rail)
        self.assertIn('class="rail-count"', rail)
        self.assertIn('body.caesar-page-index [hidden] { display: none !important; }', CSS)

    def test_product_tiles_are_dense_with_minimum_48px_add_target(self):
        self.assertIn('min-height: 88px;', CSS)
        self.assertRegex(CSS, r'\.product-card\s*\{[\s\S]*?min-height:\s*88px;')
        self.assertIn('width: 48px; height: 48px;', CSS)
        self.assertIn('width: 48px; height: 48px; flex: 0 0 48px;', CSS)
        self.assertIn('minmax(165px, 1fr)', CSS)
        self.assertIn('font-size: 9px;', CSS)
        self.assertIn('grid-template-columns: repeat(2, minmax(0, 1fr));', CSS)
        self.assertIn('min-width: 46px; min-height: 48px; flex: 1 1 0;', CSS)

    def test_category_row_and_compact_counter_chips_exist(self):
        self.assertIn('id="categoryBar"', HTML)
        self.assertIn('category-tone-', HTML)
        for token in ('counter-strip', 'counter-card', 'counter-icon'):
            self.assertIn(token, CSS)
        for counter in ('counterOrders', 'counterReady', 'counterSales'):
            self.assertIn(f'id="{counter}"', HTML)

    def test_basket_has_one_total_optional_note_and_cash_and_wallet_actions(self):
        self.assertEqual(HTML.count('id="total"'), 1)
        self.assertNotIn('id="subtotal"', HTML)
        self.assertIn('mobileCartTotal', HTML)
        self.assertIn("noteToggle.innerHTML=svgIcon('note')", HTML)
        self.assertIn('note.hidden=!note.value', HTML)
        self.assertIn('id="checkoutButton"', HTML)
        self.assertIn('id="quickShamCashButton"', HTML)
        self.assertIn('min-height: 58px !important;', CSS)
        self.assertIn('id="printState" aria-live="polite"', HTML)
        self.assertIn("openPayment('شام كاش')", HTML)
        self.assertIn('paymentEl.method.value=paymentMethod', HTML)

    def test_delivery_counter_api_and_accessible_dropdown_state_are_wired(self):
        self.assertIn("api('/api/delivery/orders')", HTML)
        self.assertIn('refreshDeliveryBadge()', HTML)
        self.assertIn('function syncCartAccessibility()', HTML)
        self.assertIn("document.body.classList.toggle('is-cashier',role==='cashier');syncPendingDeliveryAccessibility()", HTML)
        self.assertIn('const panel=document.getElementById(\'pendingDeliveryPanel\'),toggle=', HTML)
        self.assertIn("window.addEventListener('resize',syncCartAccessibility)", HTML)
        self.assertIn('aria-hidden="true"', HTML)
        self.assertIn('margin: 0;', CSS)
        self.assertIn('top: 12px !important;', CSS)


if __name__ == '__main__':
    unittest.main()
