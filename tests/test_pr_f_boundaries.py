"""Exact PR-F boundary against the approved main snapshot."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = '96851c59d274e19a91d5ed63a6ea9d90043a730'
CONTRACT = ROOT / 'tests/feature_contracts/pr-f.json'
PR_E_CONTRACT = ROOT / 'tests/feature_contracts/pr-e.json'
PR_P_CONTRACT = ROOT / 'tests/feature_contracts/pr-p.json'
PR_G_CONTRACT = ROOT / 'tests/feature_contracts/pr-g.json'
PR_I_CONTRACT = ROOT / 'tests/feature_contracts/pr-i.json'
PR_S_CONTRACT = ROOT / 'tests/feature_contracts/pr-s.json'
PR_2_CONTRACT = ROOT / 'tests/feature_contracts/pr-2-business-day.json'
PR_A_CONTRACT = ROOT / 'tests/feature_contracts/pr-a.json'
PR_B_CONTRACT = ROOT / 'tests/feature_contracts/pr-b.json'
PR_3_CONTRACT = ROOT / 'tests/feature_contracts/pr-3-purchase-invoice-void.json'
PR_4_CONTRACT = ROOT / 'tests/feature_contracts/pr-4-inventory-center.json'
PR_7_CONTRACT = ROOT / 'tests/feature_contracts/pr-7-material-price-history.json'
PR_K_CONTRACT = ROOT / 'tests/feature_contracts/pr-k-telegram-backup.json'


class PRFBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(CONTRACT.read_text(encoding='utf-8'))
        cls.server_spec = cls.spec['modules']['server.py']
        cls.pr_e_server_spec = json.loads(PR_E_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_p_server_spec = json.loads(PR_P_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_g_server_spec = json.loads(PR_G_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_i_server_spec = json.loads(PR_I_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_s_server_spec = json.loads(PR_S_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_2_server_spec = json.loads(PR_2_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.pr_b_server_spec = json.loads(PR_B_CONTRACT.read_text(encoding='utf-8')).get('modules', {}).get('server.py', {})
        cls.pr_3_server_spec = json.loads(PR_3_CONTRACT.read_text(encoding='utf-8')).get('modules', {}).get('server.py', {})
        cls.pr_4_server_spec = json.loads(PR_4_CONTRACT.read_text(encoding='utf-8')).get('modules', {}).get('server.py', {})
        cls.pr_7_server_spec = json.loads(PR_7_CONTRACT.read_text(encoding='utf-8')).get('modules', {}).get('server.py', {})
        cls.pr_k_server_spec = json.loads(PR_K_CONTRACT.read_text(encoding='utf-8')).get('modules', {}).get('server.py', {})
        cls.pr_a_server_spec = json.loads(PR_A_CONTRACT.read_text(encoding='utf-8'))['modules']['server.py']
        cls.before_source = subprocess.check_output(
            ['git', 'show', f'{BASE}:app/server.py'], cwd=ROOT).decode('utf-8-sig')
        cls.after_source = (ROOT / 'app/server.py').read_text(encoding='utf-8-sig')
        cls.before_tree = ast.parse(cls.before_source)
        cls.after_tree = ast.parse(cls.after_source)
        kind = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        cls.before_defs = {node.name: node for node in cls.before_tree.body if isinstance(node, kind)}
        cls.after_defs = {node.name: node for node in cls.after_tree.body if isinstance(node, kind)}

    def test_only_declared_server_definitions_change_from_main(self):
        changed = {name for name in self.before_defs.keys() & self.after_defs.keys()
                   if ast.dump(self.before_defs[name]) != ast.dump(self.after_defs[name])}
        added = self.after_defs.keys() - self.before_defs.keys()
        expected_changed = (set(self.server_spec['changed_from_main']) |
                            set(self.pr_e_server_spec.get('changed_definitions', [])) |
                            set(self.pr_p_server_spec.get('changed_definitions', [])) |
                            set(self.pr_g_server_spec.get('changed_definitions', [])) |
                            set(self.pr_i_server_spec.get('changed_definitions', [])) |
                            set(self.pr_s_server_spec.get('changed_definitions', [])) |
                            set(self.pr_2_server_spec.get('changed_definitions', [])) |
                            set(self.pr_a_server_spec.get('changed_definitions', [])) |
                            set(self.pr_b_server_spec.get('changed_from_main',
                                                          self.pr_b_server_spec.get('changed_definitions', []))) |
                            set(self.pr_3_server_spec.get('changed_definitions', [])) |
                            set(self.pr_4_server_spec.get('changed_definitions', [])) |
                            {'_a4_render_command'})  # PR-S defers its rendering dependencies.
        expected_changed &= self.before_defs.keys()
        expected_added = (set(self.server_spec['added_from_main']) |
                          set(self.pr_e_server_spec.get('added_definitions', [])) |
                          set(self.pr_p_server_spec.get('added_definitions', [])) |
                          set(self.pr_g_server_spec.get('added_definitions', [])) |
                          set(self.pr_i_server_spec.get('added_definitions', [])) |
                          set(self.pr_s_server_spec.get('added_definitions', [])))
        expected_added |= set(self.pr_2_server_spec.get('added_definitions', []))
        expected_added |= set(self.pr_a_server_spec.get('added_definitions', []))
        expected_added |= set(self.pr_2_server_spec.get('changed_definitions', [])) - self.before_defs.keys()
        expected_added |= set(self.pr_b_server_spec.get('added_definitions', [])) - self.before_defs.keys()
        expected_added |= set(self.pr_3_server_spec.get('added_definitions', [])) - self.before_defs.keys()
        expected_added |= set(self.pr_4_server_spec.get('added_definitions', [])) - self.before_defs.keys()
        expected_added |= set(self.pr_7_server_spec.get('added_definitions', [])) - self.before_defs.keys()
        expected_added |= set(self.pr_k_server_spec.get('added_definitions', [])) - self.before_defs.keys()
        self.assertEqual(changed, expected_changed)
        self.assertEqual(added, expected_added)
        for name in self.before_defs.keys() - changed:
            self.assertEqual(ast.dump(self.before_defs[name]), ast.dump(self.after_defs[name]), name)

    def test_legacy_accounting_and_report_calculations_are_exactly_unchanged(self):
        protected = {
            '_closing_count_category_sales',
        }
        for name in protected:
            with self.subTest(function=name):
                self.assertEqual(ast.dump(self.before_defs[name]), ast.dump(self.after_defs[name]))

    def test_order_approval_changes_only_by_two_explicit_snapshot_fields(self):
        approved = ast.get_source_segment(self.after_source, self.after_defs['approved_order_items'])
        approved = approved.replace(
            "                         'include_in_daily_totals': product.get('include_in_daily_totals') is True,\n", '')
        self.assertEqual(ast.get_source_segment(self.before_source, self.before_defs['approved_order_items']), approved)

    def test_all_non_definition_statements_remain_identical(self):
        ignored = (set(self.server_spec['changed_from_main']) |
                   set(self.server_spec['added_from_main']) |
                   set(self.pr_e_server_spec.get('changed_definitions', [])) |
                   set(self.pr_e_server_spec.get('added_definitions', [])) |
                   set(self.pr_p_server_spec.get('changed_definitions', [])) |
                   set(self.pr_p_server_spec.get('added_definitions', [])) |
                   set(self.pr_g_server_spec.get('changed_definitions', [])) |
                   set(self.pr_g_server_spec.get('added_definitions', [])) |
                   set(self.pr_i_server_spec.get('changed_definitions', [])) |
                   set(self.pr_i_server_spec.get('added_definitions', [])) |
                   set(self.pr_s_server_spec.get('changed_definitions', [])) |
                   set(self.pr_s_server_spec.get('added_definitions', [])) |
                   set(self.pr_2_server_spec.get('changed_definitions', [])) |
                   set(self.pr_2_server_spec.get('added_definitions', [])) |
                   set(self.pr_b_server_spec.get('changed_definitions', [])) |
                   set(self.pr_b_server_spec.get('added_definitions', [])) |
                   set(self.pr_3_server_spec.get('changed_definitions', [])) |
                   set(self.pr_3_server_spec.get('added_definitions', [])) |
                   set(self.pr_4_server_spec.get('changed_definitions', [])) |
                   set(self.pr_4_server_spec.get('added_definitions', [])) |
                   set(self.pr_7_server_spec.get('changed_definitions', [])) |
                   set(self.pr_7_server_spec.get('added_definitions', [])) |
                   set(self.pr_k_server_spec.get('changed_definitions', [])) |
                   set(self.pr_k_server_spec.get('added_definitions', [])) |
                   set(self.pr_a_server_spec.get('changed_definitions', [])) |
                   set(self.pr_a_server_spec.get('added_definitions', [])) |
                   {'_a4_render_command'})
        added_statement_hashes = Counter(self.server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_p_server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_g_server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_s_server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_4_server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_b_server_spec.get('added_statements', []))
        added_statement_hashes.update(self.pr_k_server_spec.get('added_statements', []))
        removed_statement_hashes = Counter(self.pr_g_server_spec.get('removed_statements', []))
        removed_statement_hashes.update(self.pr_s_server_spec.get('removed_statements', []))
        removed_statement_hashes.update(self.pr_4_server_spec.get('removed_statements', []))
        removed_statement_hashes.update(self.server_spec.get('removed_statements', []))
        removed_statement_hashes.update(self.pr_k_server_spec.get('removed_statements', []))
        added_statement_hashes = set(added_statement_hashes - removed_statement_hashes)
        removed_statement_hashes = set(removed_statement_hashes - Counter(
            self.pr_p_server_spec.get('added_statements', []) +
            self.pr_g_server_spec.get('added_statements', []) +
            self.pr_s_server_spec.get('added_statements', []) +
            self.pr_k_server_spec.get('added_statements', [])))
        kind = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

        def fingerprints(tree):
            result = []
            for node in tree.body:
                if isinstance(node, kind) and node.name in ignored:
                    continue
                digest = hashlib.sha256(ast.dump(node).encode('utf-8')).hexdigest()
                if tree is self.after_tree and digest in added_statement_hashes:
                    continue
                if tree is self.before_tree and digest in removed_statement_hashes:
                    continue
                result.append(digest)
            return result

        self.assertEqual(fingerprints(self.before_tree), fingerprints(self.after_tree))


if __name__ == '__main__':
    unittest.main()
