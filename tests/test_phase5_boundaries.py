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
    '/api/materials/price-history', '/api/materials/price-history/<name>',
    '/api/purchases/defaults', '/api/purchases/invoices',
    '/api/purchases/invoices/<invoice_id>/void',
    '/api/settings/telegram', '/api/settings/telegram/initialize',
    '/api/settings/telegram/qr.svg', '/api/settings/telegram/pair-candidates',
    '/api/settings/telegram/recipients', '/api/settings/telegram/recipients/<chat_id>',
    '/api/settings/telegram/test', '/api/settings/telegram/backup',
    '/api/inventory-center', '/api/inventory-center/count',
    '/api/inventory-center/movements', '/api/inventory-center/report',
    '/api/materials/suggestions', '/api/purchases/quick',
    '/api/materials/merge/preview', '/api/materials/merge', '/api/materials/merge/rollback',
}
PR_B_PERMISSION_ROUTES = {
    '/api/menu/profitability': 'MANAGER_ONLY',
    '/api/suppliers/summary': 'MANAGEMENT_ROLES',
}
PURCHASE_ROUTE_ROLES = {
    ('GET', '/api/purchases/defaults'): 'OPERATIONAL_ROLES',
    ('POST', '/api/purchases/invoices'): 'CASHIER_PURCHASE_ROLES',
    ('POST', '/api/materials'): 'CASHIER_PURCHASE_ROLES',
    ('GET', '/api/materials/suggestions'): 'OPERATIONAL_ROLES',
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
        for tree in (before, after):
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PUBLIC_API_PATHS'
                                                         for t in node.targets):
                    node.value.elts = [item for item in node.value.elts
                                       if not (isinstance(item, ast.Constant)
                                               and item.value == '/api/settings/support-info')]
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PUBLIC_API_READ_PATHS'
                                                         for t in node.targets):
                    node.value.elts = []
        for node in after.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ROUTE_POLICIES' for t in node.targets):
                additions = [entry for entry in node.value.elts
                             if entry.elts[1].value in PHASE5_ROUTES | {'/api/business-date'} | set(PR_B_PERMISSION_ROUTES)]
                phase5 = [entry for entry in additions if entry.elts[1].value in PHASE5_ROUTES]
                self.assertEqual({entry.elts[1].value for entry in phase5}, PHASE5_ROUTES)
                for entry in phase5:
                    method, path, roles = entry.elts
                    if (method.value, path.value) == ('POST', '/api/purchases/quick'):
                        self.assertEqual(ast.dump(roles), ast.dump(ast.parse("frozenset({'cashier'})").body[0].value))
                    elif (method.value, path.value) in PURCHASE_ROUTE_ROLES:
                        self.assertEqual(roles.id, PURCHASE_ROUTE_ROLES[(method.value, path.value)])
                    else:
                        self.assertEqual(roles.id, 'MANAGER_ONLY')
                business_date = [entry for entry in additions if entry.elts[1].value == '/api/business-date']
                self.assertEqual(len(business_date), 1)
                self.assertEqual(ast.dump(business_date[0].elts[2]),
                                 ast.dump(ast.parse("frozenset({'cashier', 'manager'})").body[0].value))
                permission_routes = [entry for entry in additions if entry.elts[1].value in PR_B_PERMISSION_ROUTES]
                self.assertEqual({entry.elts[1].value for entry in permission_routes}, set(PR_B_PERMISSION_ROUTES))
                for entry in permission_routes:
                    self.assertEqual(entry.elts[2].id, PR_B_PERMISSION_ROUTES[entry.elts[1].value])
                node.value.elts = [entry for entry in node.value.elts if entry not in additions]
                node.value.elts = [entry for entry in node.value.elts
                                   if not (entry.elts[0].value == 'GET'
                                           and entry.elts[1].value == '/api/materials/cashier-options')]
                node.value.elts = [entry for entry in node.value.elts
                                   if not (entry.elts[0].value == 'GET'
                                           and entry.elts[1].value == '/api/suppliers/<sid>/statement')]
                for entry in node.value.elts:
                    method, path, roles = entry.elts
                    route = (method.value, path.value)
                    if route == ('GET', '/api/materials/suggestions'):
                        self.assertEqual(ast.dump(roles), ast.dump(ast.parse('OPERATIONAL_ROLES').body[0].value))
                    elif route == ('POST', '/api/purchases/quick'):
                        self.assertEqual(ast.dump(roles), ast.dump(ast.parse("frozenset({'cashier'})").body[0].value))
                    elif route in {('POST', '/api/materials/merge/preview'), ('POST', '/api/materials/merge'), ('POST', '/api/materials/merge/rollback')}:
                        self.assertEqual(roles.id, 'MANAGER_ONLY')
                    elif route == ('POST', '/api/materials'):
                        entry.elts[2] = ast.Name(id='MANAGER_ONLY', ctx=ast.Load())
                    elif route == ('POST', '/api/expenses'):
                        entry.elts[2] = ast.Name(id='MANAGER_ONLY', ctx=ast.Load())
                    elif route == ('GET', '/api/suppliers/<sid>/payments'):
                        entry.elts[2] = ast.Name(id='MANAGEMENT_ROLES', ctx=ast.Load())
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ROLE_PAGE_ACCESS' for t in node.targets):
                for key, value in zip(node.value.keys, node.value.values):
                    if isinstance(key, ast.Constant) and key.value == 'raw_materials.html':
                        node.value.values[node.value.keys.index(key)] = ast.Call(
                            func=ast.Name(id='set', ctx=ast.Load()),
                            args=[ast.Name(id='MANAGEMENT_ROLES', ctx=ast.Load())], keywords=[])
                    elif isinstance(key, ast.Constant) and key.value == 'mobile.html':
                        node.value.values[node.value.keys.index(key)] = ast.Call(
                            func=ast.Name(id='set', ctx=ast.Load()),
                            args=[ast.Name(id='OPERATIONAL_ROLES', ctx=ast.Load())], keywords=[])
                pairs = [(key, value) for key, value in zip(node.value.keys, node.value.values)
                         if not (isinstance(key, ast.Constant) and key.value in {'inventory_center.html', 'qr_menu.html'})]
                node.value.keys, node.value.values = zip(*pairs)
                node.value.keys, node.value.values = list(node.value.keys), list(node.value.values)
        after.body = [node for node in after.body if not (
            isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'CASHIER_PURCHASE_ROLES' for t in node.targets)
        )]
        after.body = [node for node in after.body if not (
            isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PUBLIC_API_READ_PATHS' for t in node.targets)
        )]
        for node in after.body:
            if isinstance(node, ast.FunctionDef) and node.name == 'allowed_roles_for_request':
                node.body = [statement for statement in node.body if not any(
                    isinstance(child, ast.Name) and child.id == 'PUBLIC_API_READ_PATHS'
                    for child in ast.walk(statement)
                )]
        self.assertEqual(ast.dump(before), ast.dump(after))
