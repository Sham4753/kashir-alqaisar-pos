"""Preserve approved main contracts; explicit per-PR scopes compose after review.

Unchanged modules, functions, imports, constants and HTML contracts remain guarded.
Source-only ZIPs without Git history may skip baseline comparisons; CI fetches all history.
"""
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
        self.assertEqual(len(pages), 26)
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
        repo_path = path[7:] if path.startswith("app/../") else path
        result = subprocess.run(["git", "show", f"{BASE}:{repo_path}"], cwd=ROOT, capture_output=True)
        if result.returncode:
            self.skipTest("approved main baseline unavailable in source-only/shallow checkout")
        return result.stdout

    def feature_contracts(self):
        import json
        manifests = sorted((ROOT / 'tests' / 'feature_contracts').glob('pr-*.json'))
        self.assertTrue(manifests, 'Explicit per-PR contracts must be present')
        return [json.loads(path.read_text(encoding='utf-8')) for path in manifests]

    def test_settings_telegram_tab_contract_is_explicit(self):
        text = (APP / 'settings.html').read_text(encoding='utf-8-sig')
        self.assertIn('data-tab="telegram"', text)
        self.assertIn('id="telegram"', text)
        for route in ('/api/settings/telegram', '/api/settings/telegram/initialize',
                      '/api/settings/telegram/pair-candidates', '/api/settings/telegram/recipients',
                      '/api/settings/telegram/backup'):
            self.assertIn(route, text)

    def test_ids_data_and_api_paths_are_unchanged(self):
        from collections import Counter
        specs = self.feature_contracts()
        for path in APP.glob('*.html'):
            before = self.baseline(f'app/{path.name}').decode('utf-8-sig')
            after = path.read_text(encoding='utf-8-sig')
            with self.subTest(page=path.name):
                before_contract = MarkupContract(before).contract
                after_contract = MarkupContract(after).contract
                for spec in specs:
                    for key, target in (('markup_removed', before_contract), ('markup_added', after_contract)):
                        for tag, attrs in spec.get(key, {}).get(path.name, []):
                            entry = (tag, tuple(tuple(pair) for pair in attrs))
                            self.assertIn(entry, target, f'{spec["feature"]}: {key}')
                            target.remove(entry)
                if path.name == 'index.html':
                    # PR-1 intentionally relocates the old sidebar destinations into
                    # navigation.js. Compare the POS controls and data contracts, but
                    # not the navigation anchors whose data-zone is being relocated.
                    def is_relocated_navigation(entry):
                        tag, attrs = entry
                        return tag == 'a' and any(key == 'data-zone' for key, _ in attrs)

                    before_contract[:] = [
                        entry for entry in before_contract
                        if not is_relocated_navigation(entry)
                    ]
                    after_contract[:] = [
                        entry for entry in after_contract
                        if not is_relocated_navigation(entry)
                    ]
                    # The POS has its own sidebar; the duplicated shared navigation
                    # host is intentionally removed by the current UI-only change.
                    removed_navigation = ('div', (('data-caesar-navigation', None),))
                    if removed_navigation in before_contract:
                        before_contract.remove(removed_navigation)
                # Preserve all unmodified IDs/data attributes and their order.
                self.assertEqual(before_contract, after_contract)
                pattern = r'/api/[A-Za-z0-9_./{}?=-]+'
                before_routes = Counter(re.findall(pattern, before))
                after_routes = Counter(re.findall(pattern, after))
                for spec in specs:
                    for key, target in (('api_removed', before_routes), ('api_added', after_routes)):
                        for route, count in spec.get(key, {}).get(path.name, {}).items():
                            self.assertGreaterEqual(target[route], count)
                            target[route] -= count
                self.assertEqual(+before_routes, +after_routes)

    def test_business_and_print_modules_are_byte_identical(self):
        import ast
        import hashlib
        from collections import Counter
        specs = self.feature_contracts()
        modules = {'server.py', 'permissions.py', 'currency-manager.js', 'pos-reprint.js', 'pos-retry.js', 'factory_data.json'}
        modules.update(name for spec in specs for name in spec.get('modules', {}))
        for name in sorted(modules):
            with self.subTest(module=name):
                before = self.baseline(f'app/{name}')
                after_path = ROOT / name[3:] if name.startswith("../") else APP / name
                after = after_path.read_bytes()
                edits = [spec['modules'][name] for spec in specs if name in spec.get('modules', {})]
                if not edits:
                    # Git for Windows may check text out with CRLF. Normalize
                    # that transport-only difference, never source statements.
                    self.assertEqual(before.replace(b'\r\n', b'\n'), after.replace(b'\r\n', b'\n'))
                    continue
                # Feature scopes are explicit. Every other existing function,
                # including accounting, must retain its exact logical AST.
                old_tree = ast.parse(before.decode('utf-8-sig'))
                new_tree = ast.parse(after.decode('utf-8-sig'))
                definition = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                old_defs = {node.name: ast.dump(node) for node in old_tree.body if isinstance(node, definition)}
                new_defs = {node.name: ast.dump(node) for node in new_tree.body if isinstance(node, definition)}
                changed = {key for key in old_defs.keys() & new_defs.keys() if old_defs[key] != new_defs[key]}
                allowed_changed = {key for edit in edits for key in edit.get('changed_definitions', [])}
                allowed_added = {key for edit in edits for key in edit.get('added_definitions', [])}
                # A function declared as changed by a feature may have been
                # introduced after this older shared baseline. In that case
                # its original introduction contract owns the add; it is not a
                # changed definition relative to this baseline.
                allowed_changed &= old_defs.keys() & new_defs.keys()
                self.assertEqual(changed, allowed_changed)
                self.assertEqual(new_defs.keys() - old_defs.keys(), allowed_added)
                self.assertFalse(old_defs.keys() - new_defs.keys(), 'Existing definitions may not disappear')
                ignored = allowed_changed | allowed_added
                def fingerprint(node):
                    return hashlib.sha256(ast.dump(node).encode('utf-8')).hexdigest()
                def statements(tree):
                    return [fingerprint(node) for node in tree.body
                            if not (isinstance(node, definition) and node.name in ignored)]
                old_statements, new_statements = statements(old_tree), statements(new_tree)
                removed_statements = Counter(digest for edit in edits for digest in edit.get('removed_statements', []))
                added_statements = Counter(digest for edit in edits for digest in edit.get('added_statements', []))
                net_removed = removed_statements - added_statements
                net_added = added_statements - removed_statements
                for digest in net_removed:
                    self.assertIn(digest, old_statements)
                    old_statements.remove(digest)
                for digest in net_added:
                    self.assertIn(digest, new_statements)
                    new_statements.remove(digest)
                # Hashes cover imports/constants/registration statements as well
                # as unchanged definitions, without ignoring their ordering.
                self.assertEqual(old_statements, new_statements)


if __name__ == "__main__":
    unittest.main()
