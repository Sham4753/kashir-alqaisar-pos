"""PR-P data-safety tests for concurrent sales and interrupted backups."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


FIXTURE = {
    "menu": {"اختبار": [{"id": 1, "name": "صنف", "price": 1000, "image": ""}]},
    "orders": [],
    "orders_archive": [],
    "settings": {
        "commercial": {"setup_completed": True},
        "currency": "SYP",
        "printer": {"auto_print_receipt": False, "auto_print_kitchen": False, "printer_name": ""},
    },
}


class PRPPerformanceSafetyTests(unittest.TestCase):
    def run_child(self, code: str, env: dict[str, str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
        child_env = os.environ.copy()
        child_env.update(env)
        child_env["PYTHONPATH"] = str(ROOT)
        return subprocess.run(
            [sys.executable, "-c", textwrap.dedent(code)],
            cwd=ROOT,
            env=child_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )

    def test_concurrent_sales_do_not_drop_orders(self):
        with tempfile.TemporaryDirectory(prefix="caesar-prp-concurrent-") as vault:
            Path(vault, "data.json").write_text(json.dumps(FIXTURE, ensure_ascii=False), encoding="utf-8")
            result = self.run_child(
                """
                import json, threading
                from app import server
                server.installation_license_valid = lambda data: True
                errors = []
                def worker(index):
                    try:
                        with server.app.test_client() as client:
                            with client.session_transaction() as session:
                                session['username'] = 'bench'; session['role'] = 'manager'
                            response = client.post('/api/orders', json={
                                'items': [{'id': 1, 'quantity': 1}], 'payment': 'نقدي',
                                'cash_received': 1000, 'type': 'سفري'})
                            if response.status_code != 200:
                                errors.append((index, response.status_code))
                    except Exception as exc:
                        errors.append((index, repr(exc)))
                threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
                for thread in threads: thread.start()
                for thread in threads: thread.join()
                state = server.load()
                rows = state.get('orders', []) + state.get('orders_archive', [])
                ids = {row.get('id') for row in rows}
                print(json.dumps({'errors': errors, 'orders': len(rows), 'unique_ids': len(ids)}))
                assert not errors and len(rows) == 8 and len(ids) == 8
                """,
                {"CAESAR_VAULT_DIR": vault},
            )
            report = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(report, {"errors": [], "orders": 8, "unique_ids": 8})

    def test_kill_during_background_backup_preserves_saved_sale(self):
        if not hasattr(signal, "SIGKILL"):
            self.skipTest("SIGKILL is not available on Windows")
        with tempfile.TemporaryDirectory(prefix="caesar-prp-kill-") as vault:
            vault_path = Path(vault)
            Path(vault, "data.json").write_text(json.dumps(FIXTURE, ensure_ascii=False), encoding="utf-8")
            marker = vault_path / "backup-started"
            child_env = {"CAESAR_VAULT_DIR": vault, "PRP_MARKER": str(marker)}
            # Start without waiting for the intentionally blocked child.
            env = os.environ.copy(); env.update(child_env); env["PYTHONPATH"] = str(ROOT)
            code = textwrap.dedent(
                """
                import os, time
                from pathlib import Path
                from app import server
                server.installation_license_valid = lambda data: True
                state = server.load()
                state['orders'].append({'id': 'ORD-KILL', 'timestamp': '2026-12-13T03:00:00',
                                        'items': [], 'total': 10, 'payment': 'نقدي'})
                server.save(state, ['ORD-KILL'])
                original = server.atomic_write_json
                def slow_write(path, value):
                    Path(os.environ['PRP_MARKER']).write_text(str(path), encoding='utf-8')
                    time.sleep(30)
                    return original(path, value)
                server.atomic_write_json = slow_write
                server._last_backup_at = 0.0; server._last_backup_date = ''
                server.backup(force=False)
                time.sleep(30)
                """
            )
            process = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env)
            try:
                for _ in range(400):
                    if marker.exists(): break
                    process.poll()
                    if process.returncode is not None:
                        self.fail(f"backup child exited early: {process.returncode}")
                    time.sleep(0.05)
                self.assertTrue(marker.exists(), "background backup did not start")
                os.kill(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
            finally:
                if process.poll() is None:
                    process.kill(); process.wait()

            result = self.run_child(
                """
                import json
                from app import server
                state = server.load()
                rows = state.get('orders', []) + state.get('orders_archive', [])
                assert any(row.get('id') == 'ORD-KILL' for row in rows), rows
                print(json.dumps({'orders': len(rows), 'found': True}))
                """,
                {"CAESAR_VAULT_DIR": vault},
            )
            self.assertEqual(json.loads(result.stdout.strip().splitlines()[-1]), {"orders": 1, "found": True})

    def test_failed_background_backup_resets_throttle_for_retry(self):
        from app import server

        original_at = server._last_backup_at
        original_date = server._last_backup_date
        original_executor = server._backup_executor
        try:
            server._last_backup_at = 123.0
            server._last_backup_date = "2099-01-01"
            with patch.object(server, "build_backup_bundle", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    server._write_background_backup({}, "retry-test", "2099-01-01")
            self.assertEqual(server._last_backup_at, 0.0)
            self.assertEqual(server._last_backup_date, "")

            class ImmediateExecutor:
                def submit(self, function, *args):
                    function(*args)
                    return object()

            with patch.object(server, "load", return_value={"orders": []}), \
                 patch.object(server, "_get_backup_executor", return_value=ImmediateExecutor()), \
                 patch.object(server, "_write_background_backup") as write:
                server.backup(force=False)
            write.assert_called_once()
        finally:
            server._last_backup_at = original_at
            server._last_backup_date = original_date
            server._backup_executor = original_executor

    def test_desktop_shutdown_forces_backup_and_waits_for_worker(self):
        import caesar_desktop

        events = []
        with patch.object(caesar_desktop.server, "backup", side_effect=lambda force=False: events.append(("backup", force))), \
             patch.object(caesar_desktop.server, "wait_for_backup_worker", side_effect=lambda: events.append(("wait",))):
            caesar_desktop._finalize_backup_on_shutdown()
        self.assertEqual(events, [("backup", True), ("wait",)])


if __name__ == "__main__":
    unittest.main()
