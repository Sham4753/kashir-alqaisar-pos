import unittest

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from permissions import allowed_roles_for_request, page_allowed, role_can_access


class RbacPolicyTests(unittest.TestCase):
    def test_cashier_can_run_daily_operations(self):
        self.assertTrue(role_can_access("GET", "/api/menu", "cashier"))
        self.assertTrue(role_can_access("POST", "/api/orders", "cashier"))
        self.assertTrue(role_can_access("GET", "/api/sync/status", "cashier"))
        self.assertTrue(role_can_access("GET", "/api/settings/cashier-rounding-limit", "cashier"))
        self.assertFalse(role_can_access("POST", "/api/settings/cashier-rounding-limit", "cashier"))
        self.assertTrue(role_can_access("POST", "/api/settings/cashier-rounding-limit", "manager"))

    def test_cashier_cannot_access_management(self):
        self.assertFalse(role_can_access("GET", "/api/analytics", "cashier"))
        self.assertFalse(role_can_access("POST", "/api/category", "cashier"))
        self.assertFalse(role_can_access("POST", "/api/settings/users", "cashier"))

    def test_only_manager_can_void_an_order(self):
        self.assertTrue(role_can_access("POST", "/api/orders/123/void", "manager"))
        self.assertFalse(role_can_access("POST", "/api/orders/123/void", "cashier"))
        self.assertFalse(role_can_access("POST", "/api/orders/123/void", "supervisor"))

    def test_only_manager_can_make_cash_spending_employee_and_material_changes(self):
        sensitive_routes = (
            ("POST", "/api/employees"),
            ("PUT", "/api/employees/1"),
            ("DELETE", "/api/employees/1"),
            ("POST", "/api/employees/1/pay-salary"),
            ("POST", "/api/employees/1/advance"),
            ("PUT", "/api/materials/1"),
            ("DELETE", "/api/materials/1"),
            ("DELETE", "/api/expenses/1"),
            ("POST", "/api/suppliers/1/payments"),
        )
        for method, path in sensitive_routes:
            with self.subTest(method=method, path=path):
                self.assertTrue(role_can_access(method, path, "manager"))
                self.assertFalse(role_can_access(method, path, "cashier"))
                self.assertFalse(role_can_access(method, path, "supervisor"))


    def test_purchase_supplier_route_matrix_is_explicit_for_all_roles(self):
        allowed = {
            ("GET", "/api/purchases/defaults"): {"cashier", "supervisor", "manager"},
            ("POST", "/api/purchases/invoices"): {"cashier", "manager"},
            ("POST", "/api/materials"): {"cashier", "manager"},
            ("GET", "/api/suppliers"): {"cashier", "supervisor", "manager"},
            ("GET", "/api/materials"): {"supervisor", "manager"},
            ("GET", "/api/suppliers/1/payments"): {"supervisor", "manager"},
            ("GET", "/api/suppliers/due-invoices"): {"manager"},
            ("GET", "/api/suppliers/1/statement"): {"supervisor", "manager"},
            ("POST", "/api/suppliers/1/payments"): {"manager"},
            ("POST", "/api/expenses"): {"cashier", "manager"},
            ("GET", "/api/expenses"): {"manager"},
            ("DELETE", "/api/expenses/1"): {"manager"},
            ("POST", "/api/suppliers"): {"manager"},
            ("PUT", "/api/suppliers/1"): {"manager"},
            ("DELETE", "/api/suppliers/1"): {"manager"},
            ("PUT", "/api/materials/1"): {"manager"},
            ("DELETE", "/api/materials/1"): {"manager"},
            ("POST", "/api/suppliers/1/payments/void"): {"manager"},
            ("GET", "/api/settings/business-day-cutoff"): {"supervisor", "manager"},
            ("POST", "/api/settings/business-day-cutoff"): {"manager"},
        }
        for route, permitted_roles in allowed.items():
            method, path = route
            for role in ("cashier", "supervisor", "manager"):
                with self.subTest(method=method, path=path, role=role):
                    self.assertEqual(role_can_access(method, path, role), role in permitted_roles)

    def test_supervisor_can_read_materials_but_not_employees_or_spend_money(self):
        self.assertTrue(role_can_access("GET", "/api/materials", "supervisor"))
        self.assertFalse(role_can_access("GET", "/api/employees", "supervisor"))
        self.assertFalse(role_can_access("GET", "/api/expenses", "supervisor"))

    def test_manager_can_access_management(self):
        self.assertTrue(role_can_access("GET", "/api/analytics", "manager"))
        self.assertTrue(role_can_access("POST", "/api/category", "manager"))
        self.assertEqual(allowed_roles_for_request("POST", "/api/category"), frozenset({"manager"}))

    def test_business_date_is_available_to_cashier_and_manager_but_not_supervisor(self):
        method, path = 'GET', '/api/business-date'
        self.assertTrue(role_can_access(method, path, 'cashier'))
        self.assertTrue(role_can_access(method, path, 'manager'))
        self.assertFalse(role_can_access(method, path, 'supervisor'))
        self.assertEqual(allowed_roles_for_request(method, path), frozenset({'cashier', 'manager'}))

    def test_daily_items_report_and_print_are_manager_only(self):
        routes = (
            ("GET", "/api/reports/daily-items"),
            ("POST", "/api/printer/daily-report/print"),
        )
        for method, path in routes:
            with self.subTest(method=method, path=path):
                self.assertTrue(role_can_access(method, path, "manager"))
                self.assertFalse(role_can_access(method, path, "supervisor"))
                self.assertFalse(role_can_access(method, path, "cashier"))
                self.assertEqual(allowed_roles_for_request(method, path), frozenset({"manager"}))

    def test_cashier_can_settle_pending_delivery(self):
        method, path = "POST", "/api/delivery/orders/ORD-123/settle"
        self.assertTrue(role_can_access(method, path, "cashier"))
        self.assertTrue(role_can_access(method, path, "supervisor"))
        self.assertTrue(role_can_access(method, path, "manager"))
        self.assertFalse(role_can_access(method, path, "waiter"))
        self.assertEqual(allowed_roles_for_request(method, path),
                         frozenset({"cashier", "supervisor", "manager"}))

    def test_unknown_write_is_closed_by_default(self):
        self.assertFalse(role_can_access("POST", "/api/new-future-route", "cashier"))
        self.assertTrue(role_can_access("POST", "/api/new-future-route", "manager"))

    def test_page_roles_are_explicit(self):
        self.assertTrue(page_allowed("index.html", "cashier"))
        self.assertFalse(page_allowed("settings.html", "cashier"))
        self.assertTrue(page_allowed("settings.html", "manager"))


if __name__ == "__main__":
    unittest.main()
