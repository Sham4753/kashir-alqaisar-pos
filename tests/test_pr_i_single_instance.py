"""PR-I: نسخة واحدة فقط + فشل مبكر سريع عند المنفذ المشغول.

الاختبارات تستعمل خزنة مؤقتة اصطناعية فقط؛ لا تُقرأ ولا تُعدّل أي خزنة حقيقية.
"""
import ast
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / 'app' / 'server.py'


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class SingleInstanceContractTests(unittest.TestCase):
    def test_contract_declares_single_instance_scope(self):
        contract = json.loads((ROOT / 'tests/feature_contracts/pr-i-single-instance.json').read_text(encoding='utf-8'))
        self.assertEqual(contract['feature'], 'pr-i-single-instance')
        self.assertIn('caesar_instance.lock', contract['lock_file'])
        self.assertTrue(contract['startup']['fail_fast_on_busy_port'])
        self.assertFalse(contract['safety']['kills_other_process'])
        self.assertFalse(contract['safety']['changes_order_path'])
        self.assertFalse(contract['safety']['changes_storage_format'])

    def test_start_flask_acquires_lock_before_migration_and_load(self):
        tree = ast.parse(SERVER_PATH.read_text(encoding='utf-8'))
        funcs = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        self.assertIn('_acquire_single_instance_lock', funcs)
        self.assertIn('_release_single_instance_lock', funcs)
        self.assertIn('_port_is_listening', funcs)
        start = funcs['start_flask']
        # ast.walk is breadth-first, so use source line numbers for order.
        call_lines = {}
        for node in ast.walk(start):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                call_lines.setdefault(node.func.id, []).append(node.lineno)
        self.assertIn('_release_single_instance_lock', call_lines)
        self.assertLess(min(call_lines['_acquire_single_instance_lock']),
                        min(call_lines['migrate_product_images']))
        self.assertLess(min(call_lines['_acquire_single_instance_lock']),
                        min(call_lines['load']))
        self.assertLess(min(call_lines['_port_is_listening']),
                        min(call_lines['migrate_product_images']))


class SingleInstanceBehaviorTests(unittest.TestCase):
    def run_child(self, code, port=None):
        with tempfile.TemporaryDirectory(prefix='caesar-pri-test-') as vault:
            Path(vault, 'data.json').write_text(
                json.dumps({'menu': {}, 'orders': [], 'orders_archive': [], 'settings': {}}),
                encoding='utf-8')
            env = os.environ.copy()
            env.update(CAESAR_VAULT_DIR=vault,
                       PYTHONPATH=os.pathsep.join((str(ROOT), '/tmp/prs-deps')))
            if port is not None:
                env['CAESAR_PORT'] = str(port)
            return subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                                  text=True, capture_output=True, timeout=60)

    def test_second_lock_in_same_vault_is_refused(self):
        code = (
            "from app import server\n"
            "assert server._acquire_single_instance_lock(), 'first lock must succeed'\n"
            "import subprocess,sys,os\n"
            "child_code=(\"from app import server\\n\"\n"
            "            \"ok=server._acquire_single_instance_lock()\\n\"\n"
            "            \"print('SECOND_OK' if ok else 'SECOND_REFUSED')\\n\")\n"
            "env=dict(os.environ)\n"
            "r=subprocess.run([sys.executable,'-c',child_code],env=env,text=True,capture_output=True,timeout=30)\n"
            "print(r.stdout)\n"
            "assert 'SECOND_REFUSED' in r.stdout, r.stdout + r.stderr\n"
            "assert 'SECOND_OK' not in r.stdout\n"
            "server._release_single_instance_lock()\n"
            "assert server._acquire_single_instance_lock(), 'lock must be reusable after release'\n"
            "server._release_single_instance_lock()\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('SECOND_REFUSED', result.stdout)
        self.assertIn('ok', result.stdout)

    def test_busy_port_fails_fast_without_migration_or_load(self):
        port = _free_port()
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        holder.bind(('127.0.0.1', port))
        holder.listen(1)
        try:
            code = (
                "from app import server\n"
                "calls=[]\n"
                "server.migrate_product_images=lambda: calls.append('migrate')\n"
                "server.load=lambda run_maintenance=True: calls.append('load') or {}\n"
                "server.start_flask()\n"
                "assert calls==[], calls\n"
                "assert server._instance_lock_handle is None\n"
                "print('ok')\n"
            )
            result = self.run_child(code, port=port)
        finally:
            holder.close()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)
        self.assertIn('مستخدم من عملية أخرى', result.stdout)

    def test_free_port_probe_is_false_and_fast(self):
        code = (
            "import time\n"
            "from app import server\n"
            "started=time.perf_counter()\n"
            f"busy=server._port_is_listening('127.0.0.1', {_free_port()})\n"
            "elapsed=time.perf_counter()-started\n"
            "assert busy is False\n"
            "assert elapsed < 2.0, elapsed\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)


if __name__ == '__main__':
    unittest.main()
