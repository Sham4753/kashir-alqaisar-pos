"""Exact-source protection outside explicit PR scopes, including accounting."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = 'd4f1c51d166883270f67ddaccac6488b1abaeb59'


class Phase6Boundaries(unittest.TestCase):
    def test_nonfeature_server_statements_retain_exact_source_and_ast(self):
        before = subprocess.check_output(['git', 'show', f'{BASE}:app/server.py'], cwd=ROOT).decode('utf-8-sig')
        after = (ROOT / 'app/server.py').read_text(encoding='utf-8-sig')
        ignored = set()
        old_edits, new_edits = [], []
        for path in (ROOT / 'tests/feature_contracts').glob('pr-*.json'):
            spec = json.loads(path.read_text(encoding='utf-8'))
            module = spec.get('modules', {}).get('server.py', {})
            ignored.update(module.get('changed_definitions', []))
            ignored.update(module.get('added_definitions', []))
            old_edits.extend(module.get('removed_statements', []))
            new_edits.extend(module.get('added_statements', []))
        def protected_nodes(source, edits):
            result = []
            remaining = list(edits)
            for node in ast.parse(source).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in ignored:
                    continue
                fingerprint = hashlib.sha256(ast.dump(node).encode('utf-8')).hexdigest()
                if fingerprint in remaining:
                    remaining.remove(fingerprint)
                    continue
                result.append((ast.dump(node), ast.get_source_segment(source, node)))
            self.assertFalse(remaining)
            return result
        self.assertEqual(protected_nodes(before, old_edits), protected_nodes(after, new_edits))
