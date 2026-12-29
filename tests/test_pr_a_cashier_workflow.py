import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"


class CashierWorkflowContractTests(unittest.TestCase):
    def test_cashier_purchase_surface_has_two_large_actions(self):
        source = (APP / "raw_materials.html").read_text(encoding="utf-8")
        self.assertIn('id="cashierPurchaseActions"', source)
        self.assertIn('فاتورة مشتريات جديدة', source)
        self.assertIn('مصروف سريع', source)
        self.assertIn("body.classList.add('cashier-mode')", source)
        self.assertIn("document.querySelectorAll('[data-manager-only]').forEach", source)

    def test_cashier_surface_does_not_offer_manager_navigation(self):
        source = (APP / "raw_materials.html").read_text(encoding="utf-8")
        for href in ("menu_manager.html", "orders_list.html", "analytics.html", "settings.html"):
            self.assertIn(f'data-manager-only class="q-appbar-link', source)

    def test_purchase_actions_keep_existing_accounting_api_contract(self):
        source = (APP / "raw_materials.html").read_text(encoding="utf-8")
        self.assertIn("fetch('/api/purchases/invoices'", source)
        self.assertIn("fetch('/api/expenses'", source)
        self.assertIn('idempotency_key:invoiceIdempotencyKey', source)
        self.assertIn('payment_source:document.getElementById(\'invoicePaymentSource\').value', source)

    def test_cashier_quick_registration_contract_has_last_price_only_and_fast_controls(self):
        source = (APP / "raw_materials.html").read_text(encoding="utf-8")
        self.assertIn("/api/materials/cashier-options", source)
        self.assertIn("last_unit_price", source)
        self.assertIn('id="repeatLastInvoice"', source)
        self.assertIn('data-cashier-payment="cash"', source)
        self.assertIn('data-cashier-payment="due"', source)
        self.assertIn("localStorage.setItem('caesar:last-cashier-invoice'", source)
        self.assertIn("currentRole !== 'cashier'", source)
        self.assertIn("event.target.matches('input, select')", source)
        self.assertIn("last_supplier_id", source)

    def test_cashier_home_screen_contract_has_sale_catalog_and_payment_surface(self):
        source = (APP / "index.html").read_text(encoding="utf-8")
        for marker in ('id="products"', 'id="searchInput"', 'id="cart"',
                       'id="checkoutButton"', 'id="paymentForm"', 'initIdentity()',
                       'data-role="cashier"'):
            self.assertIn(marker, source)


if __name__ == "__main__":
    unittest.main()
