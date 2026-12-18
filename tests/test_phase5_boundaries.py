"""Exact-source boundaries for phase5, composable with the other reviewed PRs."""
import ast
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = 'd4f1c51d166883270f67ddaccac6488b1abaeb59'
PHASE5_ROUTES = {
    '/api/printer/profiles', '/api/printer/profiles/<profile_id>/test',
    '/api/reports/daily-items/v2', '/api/reports/closing-count/v2',
    '/api/printer/daily-report/v2/print', '/api/printer/closing-count/v2/print',
    '/api/suppliers/due-invoices', '/api/materials/<mid>/receive',
    '/api/purchases/defaults', '/api/purchases/invoices',
}


class Phase5Boundaries(unittest.TestCase):
    def baseline(self, path):
        return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT).decode('utf-8-sig')

    def test_unaffected_functions_and_explicit_order_snapshot_fields(self):
        before = self.baseline('app/server.py')
        after = (ROOT / 'app/server.py').read_text(encoding='utf-8-sig')
        def functions(source):
            return {node.name: ast.get_source_segment(source, node) for node in ast.parse(source).body
                    if isinstance(node, ast.FunctionDef)}
        old, new = functions(before), functions(after)
        allowed = set()
        for path in (ROOT / 'tests/feature_contracts').glob('pr-*.json'):
            spec = json.loads(path.read_text(encoding='utf-8'))
            allowed.update(spec.get('modules', {}).get('server.py', {}).get('changed_definitions', []))
        allowed &= old.keys()
        self.assertEqual({name for name in old if old[name] != new.get(name)}, allowed)
        for name in old.keys() - allowed:
            self.assertEqual(old[name], new.get(name), name)
        approved = new['approved_order_items']
        approved = approved.replace("                         'unit': snapshot_unit(product.get('unit')),\n", '')
        approved = approved.replace("                         'include_in_daily_totals': product.get('include_in_daily_totals') is True,\n", '')
        self.assertEqual(old['approved_order_items'], approved)

    def test_rbac_only_adds_explicit_manager_routes(self):
        before = ast.parse(self.baseline('app/permissions.py'))
        after = ast.parse((ROOT / 'app/permissions.py').read_text(encoding='utf-8-sig'))
        for node in after.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ROUTE_POLICIES' for t in node.targets):
                additions = [entry for entry in node.value.elts
                             if entry.elts[1].value in PHASE5_ROUTES | {'/api/business-date'}]
                phase5 = [entry for entry in additions if entry.elts[1].value in PHASE5_ROUTES]
                self.assertEqual({entry.elts[1].value for entry in phase5}, PHASE5_ROUTES)
                self.assertTrue(all(entry.elts[2].id == ('MANAGEMENT_ROLES' if entry.elts[1].value == '/api/purchases/defaults' else 'MANAGER_ONLY') for entry in phase5))
                business_date = [entry for entry in additions if entry.elts[1].value == '/api/business-date']
                self.assertEqual(len(business_date), 1)
                self.assertEqual(ast.dump(business_date[0].elts[2]),
                                 ast.dump(ast.parse("frozenset({'cashier', 'manager'})").body[0].value))
                node.value.elts = [entry for entry in node.value.elts if entry not in additions]
        self.assertEqual(ast.dump(before), ast.dump(after))
