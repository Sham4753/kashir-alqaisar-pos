import ast
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT / 'app' / 'server.py'

DEFERRED_GROUPS = {
    '_ensure_visual_dependencies': {
        'Image', 'ImageDraw', 'ImageFont', 'arabic_reshaper', 'get_display',
    },
    '_ensure_printing_dependencies': {
        'dispatch_routed_job', 'submit_a4_windows_print',
    },
    '_ensure_reportlab_dependencies': {
        'REPORTLAB_AVAILABLE', 'A4', 'getSampleStyleSheet', 'ParagraphStyle',
        'TA_RIGHT', 'TA_CENTER', 'pdfmetrics', 'TTFont', 'SimpleDocTemplate',
        'Paragraph', 'Spacer', 'Table', 'TableStyle', 'colors',
    },
    '_ensure_qrcode_dependency': {'qrcode', 'SvgPathImage'},
}


class FunctionUseVisitor(ast.NodeVisitor):
    """Record deferred-name loads and loader calls per lexical function scope."""

    def __init__(self):
        self.functions = []
        self.stack = []

    def visit_FunctionDef(self, node):
        current = {'name': node.name, 'loads': set(), 'calls': set()}
        self.functions.append(current)
        # Decorators/defaults are evaluated by the parent scope; the body belongs
        # to this function. Deferred globals in function bodies are the contract.
        self.stack.append(current)
        for statement in node.body:
            self.visit(statement)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Name(self, node):
        if self.stack and isinstance(node.ctx, ast.Load):
            self.stack[-1]['loads'].add(node.id)

    def visit_Call(self, node):
        if self.stack and isinstance(node.func, ast.Name):
            self.stack[-1]['calls'].add(node.func.id)
        self.generic_visit(node)


class PRSLazyDependencyCoverageTests(unittest.TestCase):
    def run_child(self, code, extra_env=None):
        with tempfile.TemporaryDirectory(prefix='caesar-prs-cold-') as vault:
            Path(vault, 'data.json').write_text(
                json.dumps({'menu': {}, 'orders': [], 'orders_archive': [], 'settings': {}}),
                encoding='utf-8',
            )
            env = os.environ.copy()
            env.update(
                CAESAR_VAULT_DIR=vault,
                PYTHONPATH=os.pathsep.join((str(ROOT), '/tmp/prs-deps')),
                PYTHONUTF8='1',
            )
            if extra_env:
                env.update(extra_env)
            return subprocess.run(
                [sys.executable, '-c', textwrap.dedent(code)],
                cwd=ROOT, env=env, text=True, capture_output=True, check=True, timeout=45,
            )

    def test_every_function_using_deferred_globals_calls_the_matching_loader(self):
        tree = ast.parse(SERVER_PATH.read_text(encoding='utf-8'))
        visitor = FunctionUseVisitor()
        visitor.visit(tree)
        loader_names = set(DEFERRED_GROUPS)
        failures = []
        for function in visitor.functions:
            if function['name'] in loader_names:
                continue
            required = {
                loader for loader, names in DEFERRED_GROUPS.items()
                if function['loads'] & names
            }
            missing = required - function['calls']
            if missing:
                failures.append(
                    f"{function['name']}: loads {sorted(function['loads'] & set().union(*DEFERRED_GROUPS.values()))}; "
                    f"missing {sorted(missing)}"
                )
        self.assertFalse(failures, 'Deferred dependency use without a loader call:\n' + '\n'.join(failures))

    def test_cold_image_migration(self):
        result = self.run_child('''
            import base64
            from io import BytesIO
            from PIL import Image
            from app import server
            server.init_database()
            out = BytesIO(); Image.new('RGB', (16, 12), 'red').save(out, format='PNG')
            url = 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')
            server.save({'menu': {'اختبار': [{'id': 1, 'name': 'صورة', 'price': 5, 'image': url}]},
                         'orders': [], 'orders_archive': [], 'settings': {'restaurant': {'name': 'اختبار'}}})
            assert server.migrate_product_images() == 1
            assert server._verify_product_images_in_sqlite() == 1
            assert server.load()['menu']['اختبار'][0]['image_url'].startswith('/images/')
            print('cold-image-migration-ok')
        ''')
        self.assertIn('cold-image-migration-ok', result.stdout)

    def test_cold_new_product_image_upload(self):
        result = self.run_child('''
            import base64
            from io import BytesIO
            from PIL import Image
            from app import server
            server.app.before_request_funcs[None] = []
            server._STARTUP_MAINTENANCE_DEFERRED = False
            server.init_database()
            server.save({'menu': {'اختبار': []}, 'orders': [], 'orders_archive': [],
                         'settings': {'restaurant': {'name': 'اختبار'}}})
            out = BytesIO(); Image.new('RGB', (20, 10), 'blue').save(out, format='PNG')
            url = 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')
            response = server.app.test_client().post('/api/product', json={
                'category': 'اختبار', 'id': 17, 'name': 'منتج جديد', 'price': 25, 'image': url,
            })
            assert response.status_code == 200, response.get_data(as_text=True)
            product = server.load()['menu']['اختبار'][0]
            assert product['image_url'].startswith('/images/')
            assert product['image_thumb_url'].startswith('/images/thumbs/')
            print('cold-image-upload-ok')
        ''')
        self.assertIn('cold-image-upload-ok', result.stdout)

    def test_cold_financial_pdf_export(self):
        result = self.run_child('''
            from app import server
            server.app.before_request_funcs[None] = []
            server._STARTUP_MAINTENANCE_DEFERRED = False
            server.init_database()
            server.save({'menu': {}, 'orders': [], 'orders_archive': [],
                         'settings': {'restaurant': {'name': 'اختبار'}, 'currency': 'SYP'}})
            client = server.app.test_client()
            with client.session_transaction() as session:
                session['role'] = 'manager'
            response = client.get('/api/analytics/financial.pdf?period=daily')
            assert response.status_code == 200, response.get_data(as_text=True)
            assert response.data.startswith(b'%PDF-')
            print('cold-financial-pdf-ok')
        ''')
        self.assertIn('cold-financial-pdf-ok', result.stdout)

    def test_cold_receipt_preview(self):
        result = self.run_child('''
            from app import server
            server.app.before_request_funcs[None] = []
            server._STARTUP_MAINTENANCE_DEFERRED = False
            server.init_database()
            server.save({'menu': {}, 'orders': [], 'orders_archive': [],
                         'settings': {'restaurant': {'name': 'اختبار'}}})
            response = server.app.test_client().post('/api/printer/preview', json={
                'printer': {'paper_width': 58, 'font_size': 'small'},
            })
            assert response.status_code == 200, response.get_data(as_text=True)
            assert response.mimetype == 'image/png' and response.data.startswith(b'\\x89PNG')
            print('cold-receipt-preview-ok')
        ''')
        self.assertIn('cold-receipt-preview-ok', result.stdout)

    def test_cold_end_of_day_report_print_is_simulated(self):
        result = self.run_child('''
            from datetime import datetime
            from unittest.mock import patch
            from app import server
            server.app.before_request_funcs[None] = []
            server._STARTUP_MAINTENANCE_DEFERRED = False
            server.init_database()
            server.save({'menu': {}, 'orders': [{'id': 'ORD-COLD-REPORT',
                         'timestamp': datetime.now().strftime('%Y-%m-%d') + 'T12:00:00',
                         'total': 1, 'items': [{'name': 'صنف اختبار', 'price': 1, 'quantity': 1}]}],
                         'orders_archive': [],
                         'settings': {'restaurant': {'name': 'اختبار'}, 'currency': 'SYP',
                                      'printer': {'connection_mode': 'network', 'network_host': '127.0.0.1',
                                                  'network_port': 9100, 'paper_width': 58,
                                                  'auto_print_receipt': False, 'auto_print_kitchen': False}}})
            client = server.app.test_client()
            with client.session_transaction() as session:
                session['role'] = 'manager'
            today = datetime.now().strftime('%Y-%m-%d')
            with patch.object(server, 'submit_network_raw_print', return_value={
                'ok': True, 'status': 'submitted', 'message': 'simulated; no printer used', 'job_id': 'cold-test',
            }):
                response = client.post('/api/printer/daily-report/print', json={'date': today})
                server.PRINT_QUEUE.join()
            assert response.status_code == 200, response.get_data(as_text=True)
            body = response.get_json()
            assert body['ok'] and body['print']['status'] == 'submitted', body
            print('cold-daily-report-print-ok')
        ''')
        self.assertIn('cold-daily-report-print-ok', result.stdout)

    def test_cold_menu_qr_data_and_local_qr_svg(self):
        result = self.run_child('''
            from flask import jsonify
            from app import server
            server.app.before_request_funcs[None] = []
            server._STARTUP_MAINTENANCE_DEFERRED = False
            server.init_database()
            server.save({'menu': {'مشروبات': [{'id': 1, 'name': 'ماء', 'price': 5}]},
                         'orders': [], 'orders_archive': [],
                         'settings': {'restaurant': {'name': 'اختبار'}}})
            server.network_info = lambda: jsonify({'lan_enabled': True,
                'urls': ['http://127.0.0.1:8080/mobile.html'],
                'waiter_base_urls': ['http://127.0.0.1:8080']})
            client = server.app.test_client()
            menu = client.get('/api/qr/menu')
            assert menu.status_code == 200 and menu.get_json()['menu']['مشروبات'][0]['name'] == 'ماء'
            qr = client.get('/api/network/qr.svg')
            assert qr.status_code == 200, qr.get_data(as_text=True)
            assert qr.mimetype == 'image/svg+xml' and b'<svg' in qr.data.lower()
            print('cold-menu-qr-ok')
        ''', {'CAESAR_LAN': '1'})
        self.assertIn('cold-menu-qr-ok', result.stdout)

    def test_deferred_maintenance_holds_data_lock_until_sale_write_finishes(self):
        result = self.run_child('''
            import threading, time
            from app import server
            server.init_database()
            data = server.load(run_maintenance=False)
            data.setdefault('_maintenance', {})['last_compaction'] = '1900-01-01'
            server.save(data)
            entered = threading.Event(); release = threading.Event()
            sale_started = threading.Event(); sale_finished = threading.Event()
            errors = []
            def pause_compaction(snapshot):
                entered.set()
                if not release.wait(8):
                    raise RuntimeError('test did not release maintenance')
                return False
            server.compact_old_archive = pause_compaction
            maint = threading.Thread(target=server._run_deferred_startup_maintenance, daemon=True)
            maint.start()
            assert entered.wait(5), 'maintenance never entered compaction'
            # A different thread cannot acquire the lock while maintenance is in its write phase.
            assert not server.DATA_LOCK.acquire(blocking=False), 'maintenance did not hold DATA_LOCK'
            def simulated_sale():
                try:
                    sale_started.set()
                    with server.DATA_LOCK:
                        state = server.load(run_maintenance=False)
                        state.setdefault('orders', []).append({'id': 'LOCK-TEST-SALE', 'total': 12})
                        server.save(state)
                    sale_finished.set()
                except BaseException as exc:
                    errors.append(repr(exc))
            sale = threading.Thread(target=simulated_sale, daemon=True)
            sale.start()
            assert sale_started.wait(3)
            time.sleep(0.15)
            assert not sale_finished.is_set(), 'sale write overlapped deferred maintenance'
            release.set(); maint.join(8); sale.join(8)
            assert not maint.is_alive() and not sale.is_alive(), 'worker threads did not finish'
            assert not errors, errors
            final = server.load(run_maintenance=False)
            assert any(row.get('id') == 'LOCK-TEST-SALE' for row in final['orders'])
            assert final['_maintenance']['last_compaction'] != '1900-01-01'
            print('maintenance-sale-lock-ok')
        ''')
        self.assertIn('maintenance-sale-lock-ok', result.stdout)


if __name__ == '__main__':
    unittest.main()
