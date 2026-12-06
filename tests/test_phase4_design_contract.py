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
            self.skipTest("approved-main baseline unavailable in source-only/shallow checkout")
        return result.stdout

    def test_ids_data_and_api_paths_are_unchanged(self):
        for path in APP.glob("*.html"):
            before = self.baseline(f"app/{path.name}").decode("utf-8-sig")
            after = path.read_text(encoding="utf-8-sig")
            with self.subTest(page=path.name):
                contract = MarkupContract(after).contract
                if path.name == 'setup.html':
                    additions = {
                        ('button', (('id', 'copyMachineId'),)),
                        ('p', (('id', 'copyMachineIdStatus'),)),
                        ('button', (('id', 'copyReactivationMachineId'),)),
                        ('p', (('id', 'copyReactivationMachineIdStatus'),)),
                    }
                    self.assertEqual(set(contract) - set(MarkupContract(before).contract), additions)
                    contract = [item for item in contract if item not in additions]
                self.assertEqual(MarkupContract(before).contract, contract)
                self.assertEqual(re.findall(r"/api/[A-Za-z0-9_./{}?=-]+", before),
                                 re.findall(r"/api/[A-Za-z0-9_./{}?=-]+", after))

    def test_business_and_print_modules_are_byte_identical(self):
        for name in ("permissions.py", "currency-manager.js", "pos-reprint.js", "pos-retry.js", "factory_data.json"):
            with self.subTest(module=name):
                self.assertEqual(self.baseline(f"app/{name}"), (APP / name).read_bytes())

    def test_only_explicit_license_functions_change_in_server(self):
        before = self.baseline('app/server.py').decode('utf-8-sig')
        after = (APP / 'server.py').read_text(encoding='utf-8-sig')
        changed = {'installation_license_valid', 'setup_status', 'setup_initialize', 'reactivate_license'}
        added = {'installation_license_error', 'license_error_response'}
        old_tree, new_tree = ast.parse(before), ast.parse(after)
        old_functions = {node.name for node in old_tree.body if isinstance(node, ast.FunctionDef)}
        new_functions = {node.name for node in new_tree.body if isinstance(node, ast.FunctionDef)}
        self.assertEqual(new_functions - old_functions, added)
        self.assertFalse(old_functions - new_functions)
        new_import = ast.dump(ast.parse('from license_crypto import license_error, LICENSE_MACHINE_MISMATCH').body[0])

        def protected_nodes(tree, source):
            result = []
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name in changed | added:
                    continue
                if ast.dump(node) == new_import:
                    continue
                # Exact bodies AND AST for every other function/statement, including all accounting.
                result.append((ast.dump(node), ast.get_source_segment(source, node)))
            return result

        self.assertEqual(protected_nodes(old_tree, before), protected_nodes(new_tree, after))


if __name__ == "__main__":
    unittest.main()
