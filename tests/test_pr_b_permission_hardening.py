import atexit
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
_TEST_VAULT = tempfile.TemporaryDirectory()
atexit.register(_TEST_VAULT.cleanup)
os.environ["CAESAR_VAULT_DIR"] = _TEST_VAULT.name

import server  # noqa: E402
from permissions import ALL_ROLES, allowed_roles_for_request  # noqa: E402


class PermissionHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        vault = Path(self.tmp.name)
        server.VAULT_DIR = str(vault)
        server.DATA_FILE = str(vault / "data.json")
        server.DATABASE_FILE = str(vault / "caesar.sqlite3")
        server.FLASH_BACKUP = str(vault / "data_backup.json")
        server.BACKUP_DIR = str(vault / "backups")
        server.COLD_ARCHIVE_DIR = str(vault / "cold")
        Path(server.BACKUP_DIR).mkdir()
        Path(server.COLD_ARCHIVE_DIR).mkdir()
        Path(server.DATA_FILE).write_text(json.dumps({
            "materials": [], "suppliers": [{"id": 1, "name": "مورد اختباري"}],
            "supplier_payments": [], "expenses": [], "inventory": [],
            "inventory_movements": [], "cash_movements": [], "payment_movements": [],
            "audit_log": [], "purchase_invoices": [], "menu": {},
            "_maintenance": {"last_compaction": "2026-12-29"},
            "settings": {
                "users": [{"username": "manager", "role": "manager"}],
                "commercial": {"setup_completed": True},
                "support_info": {"support_phone": "000"},
            },
        }, ensure_ascii=False), encoding="utf-8")
        server.app.config["TESTING"] = True
        self.client = server.app.test_client()
        server.load()

    def tearDown(self):
        self.tmp.cleanup()

    def set_role(self, role=None):
        with self.client.session_transaction() as session:
            session.clear()
            if role:
                session["username"] = role
                session["role"] = role
                session["screen_locked"] = False

    def get(self, path):
        with patch.object(server, "installation_license_valid", return_value=True):
            return self.client.get(path)

    def test_policy_contract_is_explicit_and_minimal(self):
        self.assertEqual(
            allowed_roles_for_request("GET", "/api/settings/support-info"),
            ALL_ROLES,
        )
        self.assertEqual(
            allowed_roles_for_request("POST", "/api/settings/support-info"),
            frozenset({"manager"}),
        )
        self.assertEqual(
            allowed_roles_for_request("GET", "/api/menu/profitability"),
            frozenset({"manager"}),
        )
        self.assertEqual(
            allowed_roles_for_request("GET", "/api/suppliers/summary"),
            frozenset({"supervisor", "manager"}),
        )

    def test_support_info_get_is_public_but_post_is_manager_only_at_http_boundary(self):
        self.set_role(None)
        self.assertEqual(self.get("/api/settings/support-info").status_code, 200)
        self.assertEqual(self.post("/api/settings/support-info").status_code, 401)
        self.set_role("cashier")
        self.assertEqual(self.post("/api/settings/support-info").status_code, 403)
        self.set_role("manager")
        self.assertEqual(self.get("/api/settings/support-info").status_code, 200)
        self.assertEqual(self.post("/api/settings/support-info").status_code, 200)

    def post(self, path):
        with patch.object(server, "installation_license_valid", return_value=True):
            return self.client.post(path, json={})

    def test_welcome_still_renders_support_box_from_public_endpoint(self):
        welcome = (ROOT / "app" / "welcome.html").read_text(encoding="utf-8")
        self.assertIn('id="supportBox"', welcome)
        self.assertIn("fetch('/api/settings/support-info')", welcome)

    def test_profitability_is_manager_only_at_http_boundary(self):
        for role in ("cashier", "supervisor"):
            with self.subTest(role=role):
                self.set_role(role)
                self.assertEqual(self.get("/api/menu/profitability").status_code, 403)
        self.set_role("manager")
        self.assertEqual(self.get("/api/menu/profitability").status_code, 200)

    def test_supplier_summary_is_management_only_at_http_boundary(self):
        self.set_role("cashier")
        self.assertEqual(self.get("/api/suppliers/summary").status_code, 403)
        for role in ("supervisor", "manager"):
            with self.subTest(role=role):
                self.set_role(role)
                response = self.get("/api/suppliers/summary")
                self.assertEqual(response.status_code, 200, response.get_json())


if __name__ == "__main__":
    unittest.main()
