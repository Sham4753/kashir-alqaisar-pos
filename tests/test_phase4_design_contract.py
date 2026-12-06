"""Phase 4 presentation boundaries; baseline checks skip in source-only ZIPs."""
import ast
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
BASE = "d4f1c51d166883270f67ddaccac6488b1abaeb59"
VERSION = "20261206-phase4"
ASSETS = ("icons.js", "phase4.css", "phase4-pos.css", "phase4-operations.css", "phase4-admin.css")
PHASE5_IDS = {'menu_manager.html': {'prodUnit', 'newProdUnit'}, 'printer_settings.html': {'printerProfiles'}}
PHASE5_FUNCTIONS = {
    'add_product', 'update_product', 'approved_order_items', 'print_daily_items_report',
    'print_closing_count_report', 'render_escpos_raster_payload', 'thermal_receipt_text',
    '_dispatch_print_job', '_print_worker', 'queue_thermal_print', 'retry_failed_print', 'reprint_order',
}
PHASE5_ROUTES = {
    '/api/printer/profiles', '/api/printer/profiles/<profile_id>/test',
    '/api/reports/daily-items/v2', '/api/reports/closing-count/v2',
    '/api/printer/daily-report/v2/print', '/api/printer/closing-count/v2/print',
}


class MarkupContract(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.contract = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        protected = tuple((key, value) for key, value in attrs if key == "id" or key.startswith("data-"))
        if protected:
            self.contract.append((tag, protected))


class Phase4DesignContractTests(unittest.TestCase):
    def test_all_pages_load_local_final_styles_and_registry_in_order(self):
        pages = list(APP.glob("*.html"))
        self.assertEqual(len(pages), 25)
        for path in pages:
            with self.subTest(page=path.name):
                text = path.read_text(encoding="utf-8-sig")
                self.assertIn(f'/phase4.css?v={VERSION}', text)
                self.assertIn(f'/icons.js?v={VERSION}', text)
                icon_tag = re.search(r'<script\b[^>]*src=[\'\"]/icons\.js\?[^>]+>', text).group()
                theme_tag = re.search(r'<script\b[^>]*src=[\'\"]/?design-system\.js\?[^>]+>', text).group()
                self.assertNotRegex(icon_tag, r'\b(?:defer|async)\b')
                # A synchronous head registry executes before a deferred theme,
                # even when its source tag follows the deferred tag.
                self.assertTrue('defer' in theme_tag or text.index(icon_tag) < text.index(theme_tag))

    def test_final_imports_are_screen_only_and_before_rules(self):
        css = (APP / "phase4.css").read_text(encoding="utf-8-sig")
        for asset in ASSETS[2:]:
            self.assertIn(f'@import url("./{asset}?v={VERSION}") screen;', css)
        self.assertIn("@media screen {", css)
        self.assertLess(css.rindex("@import "), css.index("@media screen {"))
        for name in ("phase4-admin.css", "phase4-operations.css"):
            self.assertIn("@media screen {", (APP / name).read_text(encoding="utf-8-sig"))

    def test_offline_assets_are_in_windows_guard(self):
        build = (ROOT / "Setup_CAESAR_OneFile.ps1").read_text(encoding="utf-8-sig")
        for asset in ASSETS:
            self.assertTrue((APP / asset).is_file())
            self.assertIn(f"'{asset}'", build)
        self.assertIn("Get-FileHash", build)
        self.assertIn("$Phase4Assets", build)

    def test_theme_storage_read_and_write_are_guarded(self):
        js = (APP / "design-system.js").read_text(encoding="utf-8-sig")
        self.assertRegex(js, r"try\s*\{\s*savedTheme\s*=\s*localStorage\.getItem\(key\).*?catch")
        self.assertRegex(js, r"try\s*\{\s*localStorage\.setItem\(key,.*?catch")
        self.assertIn("body.classList.remove('light', 'dark')", js)
        self.assertIn("button.setAttribute('aria-pressed'", js)

    def test_new_assets_have_no_remote_dependencies(self):
        for asset in ASSETS:
            with self.subTest(asset=asset):
                text = (APP / asset).read_text(encoding="utf-8-sig")
                self.assertNotRegex(text, r"(?:src|url)\s*[=(]\s*['\"]?https?://")
                self.assertNotIn("cdn.", text.lower())

    def test_layout_files_do_not_redefine_palette(self):
        for path in APP.glob("phase4*.css"):
            self.assertNotRegex(path.read_text(encoding="utf-8-sig"), r"--q-[\w-]+\s*:")

    def baseline(self, path):
        if not shutil.which("git"):
            self.skipTest("git unavailable in source-only distribution")
        result = subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT, capture_output=True)
        if result.returncode:
            self.skipTest("phase-3d baseline unavailable in source-only/shallow checkout")
        return result.stdout

    def test_ids_data_and_api_paths_are_unchanged(self):
        for path in APP.glob("*.html"):
            before = self.baseline(f"app/{path.name}").decode("utf-8-sig")
            after = path.read_text(encoding="utf-8-sig")
            with self.subTest(page=path.name):
                original, current = MarkupContract(before).contract, MarkupContract(after).contract
                allowed = PHASE5_IDS.get(path.name, set())
                additions = [row for row in current if any(k == 'id' and v in allowed for k, v in row[1])]
                self.assertEqual({v for _, attrs in additions for k, v in attrs if k == 'id'}, allowed)
                self.assertEqual(original, [row for row in current if row not in additions])
                self.assertEqual(re.findall(r"/api/[A-Za-z0-9_./{}?=-]+", before),
                                 re.findall(r"/api/[A-Za-z0-9_./{}?=-]+", after))

    def test_business_and_print_modules_are_byte_identical(self):
        for name in ("currency-manager.js", "pos-reprint.js", "pos-retry.js", "factory_data.json"):
            with self.subTest(module=name):
                self.assertEqual(self.baseline(f"app/{name}"), (APP / name).read_bytes())

    def test_all_unaffected_server_functions_are_byte_identical_including_accounting(self):
        before = self.baseline('app/server.py').decode('utf-8-sig')
        after = (APP / 'server.py').read_text(encoding='utf-8-sig')
        functions = lambda source: {n.name: ast.get_source_segment(source, n) for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
        old, new = functions(before), functions(after)
        changed = {name for name in old if old[name] != new.get(name)}
        self.assertEqual(changed, PHASE5_FUNCTIONS)
        for name in old.keys() - PHASE5_FUNCTIONS:
            with self.subTest(function=name):
                self.assertEqual(old[name], new.get(name))
        # Product approval receives only a unit snapshot, not a price/math change.
        self.assertEqual(old['approved_order_items'], new['approved_order_items'].replace("                         'unit': snapshot_unit(product.get('unit')),\n", ''))

    def test_rbac_only_adds_explicit_manager_routes(self):
        before = ast.parse(self.baseline('app/permissions.py').decode('utf-8-sig'))
        after = ast.parse((APP / 'permissions.py').read_text(encoding='utf-8-sig'))
        for node in after.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ROUTE_POLICIES' for t in node.targets):
                extra = [entry for entry in node.value.elts if entry.elts[1].value in PHASE5_ROUTES]
                self.assertEqual({entry.elts[1].value for entry in extra}, PHASE5_ROUTES)
                self.assertTrue(all(entry.elts[2].id == 'MANAGER_ONLY' for entry in extra))
                node.value.elts = [entry for entry in node.value.elts if entry not in extra]
        self.assertEqual(ast.dump(before), ast.dump(after))


if __name__ == "__main__":
    unittest.main()
