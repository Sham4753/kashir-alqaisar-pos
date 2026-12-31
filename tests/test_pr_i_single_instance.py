"""PR-I: نسخة واحدة + كاش صور/ستاتيك + ETag للمنيو.

الاختبارات تستعمل خزنة مؤقتة اصطناعية فقط؛ لا تُقرأ ولا تُعدّل أي خزنة حقيقية.
مسارات Windows (CreateMutexW/FindWindowW) لا تُشغَّل هنا — تُفحص مصدريًا فقط،
وما لم يُختبر فعليًا على Windows موثّق صراحة في docs/PR_I_SINGLE_INSTANCE_AR.md.
"""
import ast
import hashlib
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
DESKTOP_PATH = ROOT / 'caesar_desktop.py'
START_BAT_PATH = ROOT / 'Start.bat'


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _top_level_functions(path):
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}


class SingleInstanceContractTests(unittest.TestCase):
    def run_child(self, code):
        with tempfile.TemporaryDirectory(prefix='caesar-pri-winmock-') as vault:
            Path(vault, 'data.json').write_text(
                json.dumps({'menu': {}, 'orders': [], 'orders_archive': [], 'settings': {}}),
                encoding='utf-8')
            env = os.environ.copy()
            env.update(CAESAR_VAULT_DIR=vault,
                       PYTHONPATH=os.pathsep.join((str(ROOT), '/tmp/prs-deps')))
            return subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                                  text=True, capture_output=True, timeout=60)

    def test_contract_declares_single_instance_scope(self):
        contract = json.loads((ROOT / 'tests/feature_contracts/pr-i-single-instance.json').read_text(encoding='utf-8'))
        self.assertEqual(contract['feature'], 'pr-i-single-instance')
        self.assertEqual(contract['server_mutex_name'], 'Local\\CAESAR_POS_SERVER')
        self.assertEqual(contract['ui_mutex_name'], 'Local\\CAESAR_POS_UI')
        self.assertTrue(contract['startup']['fail_fast_on_busy_port'])
        self.assertTrue(contract['startup']['ui_mutex_before_server_start'])
        self.assertFalse(contract['safety']['kills_other_process'])
        self.assertFalse(contract['safety']['changes_order_path'])
        self.assertFalse(contract['safety']['changes_storage_format'])
        self.assertFalse(contract['safety']['locks_any_vault_file'])
        server_spec = contract['modules']['server.py']
        self.assertEqual(set(server_spec['changed_definitions']),
                         {'start_flask', 'disable_caching', 'get_menu'})
        self.assertEqual(set(server_spec['added_definitions']),
                         {'_acquire_single_instance_lock', '_release_single_instance_lock', '_port_is_listening'})
        desktop_spec = contract['modules']['../caesar_desktop.py']
        self.assertEqual(desktop_spec['changed_definitions'], ['main'])
        self.assertEqual(set(desktop_spec['added_definitions']),
                         {'_acquire_ui_mutex', '_bring_existing_window_to_front'})

    def test_start_flask_acquires_lock_before_migration_and_load(self):
        funcs = _top_level_functions(SERVER_PATH)
        for name in ('_acquire_single_instance_lock', '_release_single_instance_lock', '_port_is_listening'):
            self.assertIn(name, funcs)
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

    def test_lock_never_touches_vault_files(self):
        source = SERVER_PATH.read_text(encoding='utf-8-sig')
        self.assertIn("SERVER_MUTEX_NAME = 'Local\\\\CAESAR_POS_SERVER'", source)
        self.assertIn('CreateMutexW', source)
        self.assertIn('ERROR_ALREADY_EXISTS', source)
        self.assertNotIn('msvcrt.locking', source)
        self.assertNotIn('caesar_instance.lock', source)
        tree = ast.parse(source)
        assigns = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assigns[target.id] = node
        self.assertIn('INSTANCE_LOCK_FILE', assigns)
        segment = ast.get_source_segment(source, assigns['INSTANCE_LOCK_FILE']) or ''
        self.assertIn('gettempdir', segment)
        self.assertNotIn('VAULT_DIR', segment)

    def test_windows_server_mutex_rejects_existing_mutex_from_last_error(self):
        code = (
            "import ctypes\n"
            "from unittest.mock import Mock, patch\n"
            "from app import server\n"
            "kernel32 = Mock()\n"
            "kernel32.CreateMutexW.return_value = 1234\n"
            "with patch.object(server.sys, 'platform', 'win32'), \\\n"
            "     patch.object(ctypes, 'WinDLL', return_value=kernel32, create=True) as win_dll, \\\n"
            "     patch.object(ctypes, 'get_last_error', return_value=183, create=True):\n"
            "    assert server._acquire_single_instance_lock() is False\n"
            "win_dll.assert_called_once_with('kernel32', use_last_error=True)\n"
            "kernel32.CloseHandle.assert_called_once_with(1234)\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)

    def test_windows_ui_mutex_rejects_existing_mutex_from_last_error(self):
        code = (
            "import ctypes\n"
            "from unittest.mock import Mock, patch\n"
            "import caesar_desktop\n"
            "kernel32 = Mock()\n"
            "kernel32.CreateMutexW.return_value = 5678\n"
            "with patch.object(caesar_desktop.os, 'name', 'nt'), \\\n"
            "     patch.object(ctypes, 'WinDLL', return_value=kernel32, create=True) as win_dll, \\\n"
            "     patch.object(ctypes, 'get_last_error', return_value=183, create=True):\n"
            "    assert caesar_desktop._acquire_ui_mutex() is False\n"
            "win_dll.assert_called_once_with('kernel32', use_last_error=True)\n"
            "kernel32.CloseHandle.assert_called_once_with(5678)\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)

    def test_cache_policy_source_branches(self):
        funcs = _top_level_functions(SERVER_PATH)
        segment = ast.get_source_segment(SERVER_PATH.read_text(encoding='utf-8-sig'),
                                         funcs['disable_caching']) or ''
        self.assertIn("path.startswith('/images/')", segment)
        self.assertIn('public, max-age=31536000, immutable', segment)
        self.assertIn("path.startswith('/api/')", segment)
        self.assertIn("response.headers['Cache-Control'] = 'no-cache'", segment)
        menu_segment = ast.get_source_segment(SERVER_PATH.read_text(encoding='utf-8-sig'),
                                              funcs['get_menu']) or ''
        self.assertIn('If-None-Match', menu_segment)
        self.assertIn('sha256', menu_segment)
        self.assertIn('304', menu_segment)

    def test_desktop_mutex_before_server_start(self):
        funcs = _top_level_functions(DESKTOP_PATH)
        self.assertIn('_acquire_ui_mutex', funcs)
        self.assertIn('_bring_existing_window_to_front', funcs)
        source = DESKTOP_PATH.read_text(encoding='utf-8-sig')
        self.assertIn('Local\\\\CAESAR_POS_UI', source)
        self.assertIn('CreateMutexW', source)
        self.assertIn('FindWindowW', source)
        self.assertIn('SetForegroundWindow', source)
        main = funcs['main']
        calls = {}
        for node in ast.walk(main):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                calls.setdefault(node.func.id, []).append(node.lineno)
        self.assertIn('_acquire_ui_mutex', calls)
        self.assertIn('_bring_existing_window_to_front', calls)
        # المزلاج قبل إنشاء خيط الخادم: سطر الاستدعاء في main() يسبق Thread/run_server.
        thread_lines = [n.lineno for n in ast.walk(main)
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and n.func.attr == 'Thread']
        if thread_lines:
            self.assertLess(min(calls['_acquire_ui_mutex']), min(thread_lines))

    def test_start_bat_port_busy_never_pauses(self):
        text = START_BAT_PATH.read_text(encoding='utf-8-sig')
        marker = text.index(':port_busy')
        section = text[marker:]
        self.assertNotIn('pause', section.split(':')[0].lower())
        self.assertIn('exit /b 1', section)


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

    def test_second_lock_is_refused_and_reusable_after_release(self):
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

    def test_lock_path_is_outside_vault(self):
        code = (
            "import os\n"
            "from pathlib import Path\n"
            "from app import server\n"
            "vault=os.path.abspath(server.VAULT_DIR)\n"
            "lock=os.path.abspath(server.INSTANCE_LOCK_FILE)\n"
            "assert os.path.commonpath([lock, vault]) != vault, lock\n"
            "assert server.SERVER_MUTEX_NAME == 'Local\\\\CAESAR_POS_SERVER'\n"
            "assert not (Path(vault) / 'caesar_instance.lock').exists()\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)

    def test_vault_copy_and_read_while_lock_held(self):
        code = (
            "import shutil, tempfile\n"
            "from pathlib import Path\n"
            "from app import server\n"
            "vault=Path(server.VAULT_DIR)\n"
            "(vault / 'sub').mkdir(exist_ok=True)\n"
            "(vault / 'sub' / 'note.txt').write_text('x', encoding='utf-8')\n"
            "assert server._acquire_single_instance_lock()\n"
            "try:\n"
            "    files=[p for p in sorted(vault.rglob('*')) if p.is_file()]\n"
            "    assert files, 'vault must contain fixture files'\n"
            "    for p in files:\n"
            "        p.read_bytes()\n"
            "    with tempfile.TemporaryDirectory() as dest:\n"
            "        shutil.copytree(vault, Path(dest) / 'copy')\n"
            "        assert (Path(dest) / 'copy' / 'data.json').exists()\n"
            "    assert not (vault / 'caesar_instance.lock').exists()\n"
            "finally:\n"
            "    server._release_single_instance_lock()\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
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


class CacheAndMenuEtagBehaviorTests(unittest.TestCase):
    """قياس سلوكي حي على خزنة مؤقتة: رؤوس الكاش وETag المنيو و304."""

    def run_child(self, code):
        with tempfile.TemporaryDirectory(prefix='caesar-pri-cache-') as vault:
            fixture = {
                'menu': {'مشروبات': [{'id': 1, 'name': 'عصير برتقال', 'price': 5000}]},
                'orders': [], 'orders_archive': [],
                'settings': {'users': [{'username': 'manager', 'role': 'manager'}],
                             'commercial': {'setup_completed': True}},
            }
            Path(vault, 'data.json').write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
            env = os.environ.copy()
            env.update(CAESAR_VAULT_DIR=vault,
                       PYTHONPATH=os.pathsep.join((str(ROOT), '/tmp/prs-deps')))
            return subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                                  text=True, capture_output=True, timeout=60)

    def test_image_static_html_and_api_cache_headers(self):
        code = (
            "import hashlib\n"
            "from pathlib import Path\n"
            "from app import server\n"
            "server.installation_license_valid = lambda data: True\n"
            "server.load(run_maintenance=False)\n"
            "client = server.app.test_client()\n"
            "with client.session_transaction() as s:\n"
            "    s['username']='manager'; s['role']='manager'; s['screen_locked']=False\n"
            "name = hashlib.sha256(b'caesar-pri-test').hexdigest() + '.webp'\n"
            "p = Path(server.IMAGES_DIR) / name\n"
            "p.parent.mkdir(parents=True, exist_ok=True)\n"
            "p.write_bytes(b'RIFF' + b'\\x00' * 64)\n"
            "img = client.get('/images/' + name)\n"
            "assert img.status_code == 200, img.status_code\n"
            "assert img.headers.get('Cache-Control') == 'public, max-age=31536000, immutable', img.headers.get('Cache-Control')\n"
            "js = client.get('/design-system.js')\n"
            "assert js.status_code == 200, js.status_code\n"
            "assert js.headers.get('Cache-Control') == 'no-cache', js.headers.get('Cache-Control')\n"
            "assert js.headers.get('ETag'), 'static ETag missing'\n"
            "html = client.get('/login.html')\n"
            "assert html.headers.get('Cache-Control', '').startswith('no-store'), html.headers.get('Cache-Control')\n"
            "api = client.get('/api/menu')\n"
            "assert api.headers.get('Cache-Control', '').startswith('no-store'), api.headers.get('Cache-Control')\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)

    def test_menu_etag_and_304_roundtrip(self):
        code = (
            "from app import server\n"
            "server.installation_license_valid = lambda data: True\n"
            "server.load(run_maintenance=False)\n"
            "client = server.app.test_client()\n"
            "with client.session_transaction() as s:\n"
            "    s['username']='manager'; s['role']='manager'; s['screen_locked']=False\n"
            "first = client.get('/api/menu')\n"
            "assert first.status_code == 200, first.status_code\n"
            "etag = first.headers.get('ETag','')\n"
            "assert etag, 'menu ETag missing'\n"
            "cond = client.get('/api/menu', headers={'If-None-Match': etag})\n"
            "assert cond.status_code == 304, cond.status_code\n"
            "assert cond.headers.get('ETag') == etag\n"
            "assert len(cond.get_data()) == 0\n"
            "stale = client.get('/api/menu', headers={'If-None-Match': '\"deadbeef\"'})\n"
            "assert stale.status_code == 200, stale.status_code\n"
            "print('ok')\n"
        )
        result = self.run_child(code)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('ok', result.stdout)


if __name__ == '__main__':
    unittest.main()
