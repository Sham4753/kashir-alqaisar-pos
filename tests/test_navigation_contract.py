import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'app'


class NavigationContractTests(unittest.TestCase):
    def test_shared_navigation_assets_define_four_centers(self):
        source = (APP / 'navigation.js').read_text(encoding='utf-8')
        self.assertEqual(source.count("id: 'closing'"), 1)
        self.assertEqual(source.count("id: 'accounts'"), 1)
        self.assertEqual(source.count("id: 'staff'"), 1)
        self.assertEqual(source.count("id: 'menu'"), 1)
        self.assertIn("/api/auth/me", source)
        self.assertIn('aria-current="page"', source)
        self.assertIn("label: 'تسليم الوردية'", source)
        self.assertNotIn("label: 'القائمة الرقمية', roles: ['cashier'", source)
        self.assertNotIn("label: 'بوابة الجوال', roles: ['cashier'", source)

    def test_navigation_does_not_change_business_or_api_files(self):
        self.assertTrue((APP / 'navigation.js').exists())
        self.assertTrue((APP / 'navigation.css').exists())
        self.assertFalse((APP / 'permissions.py').read_text(encoding='utf-8').find('CAESARNavigation') >= 0)

    def test_target_pages_load_shared_component(self):
        pages = {
            'dashboard.html', 'shift.html', 'daily_guide.html', 'analytics.html',
            'debts.html', 'expenses.html', 'raw_materials.html', 'employees.html',
            'attendance.html', 'menu_manager.html', 'manager_ops.html'
        }
        for name in pages:
            source = (APP / name).read_text(encoding='utf-8')
            self.assertIn('data-caesar-navigation', source, name)
            self.assertIn('/navigation.js', source, name)
            self.assertIn('/navigation.css', source, name)
        index = (APP / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('data-caesar-navigation', index)
        self.assertNotIn('/navigation.css', index)

    def test_legacy_ids_and_shortcut_script_remain(self):
        index = (APP / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="sidebarNav"', index)
        self.assertIn('class="cashier-rail"', index)
        self.assertIn('data-role="cashier"', index)
        self.assertIn('id="menuToggle"', index)
        self.assertIn('id="navScrim"', index)
        for name in ('shift.html', 'employees.html', 'manager_ops.html'):
            source = (APP / name).read_text(encoding='utf-8')
            self.assertIn('keyboard-shortcuts.js', source, name)

    def test_required_legacy_destinations_are_still_present(self):
        navigation = (APP / 'navigation.js').read_text(encoding='utf-8')
        checks = {
            'navigation.js': ('raw_materials.html', 'settings.html#printing', 'shift.html', 'employees.html'),
            'employees.html': ('id="worker-advances"',),
            'shift.html': ('id="printDailyReportButton"', 'id="printClosingCountButton"'),
        }
        sources = {'navigation.js': navigation}
        sources.update({name: (APP / name).read_text(encoding='utf-8') for name in checks if name != 'navigation.js'})
        for name, needles in checks.items():
            source = sources[name]
            for needle in needles:
                self.assertIn(needle, source, f'{name}: {needle}')

    def test_legacy_sidebar_destinations_remain_reachable(self):
        """Every old sidebar href remains in the POS HTML or management registry."""
        baseline = subprocess.check_output(
            ['git', 'show', 'd4f1c51d166883270f67ddaccac6488b1abaeb59:app/index.html'],
            cwd=ROOT, text=True,
        )
        legacy = set(re.findall(r'<a\b[^>]*\bhref=["\']([^"\']+)', baseline))
        index = (APP / 'index.html').read_text(encoding='utf-8')
        navigation = (APP / 'navigation.js').read_text(encoding='utf-8')
        reachable = set(re.findall(r'\bhref=["\']([^"\']+)', index))
        reachable.update(re.findall(r'\bhref:\s*["\']([^"\']+)', navigation))
        normalize = lambda href: href.lstrip('/')
        missing = sorted(normalize(href) for href in legacy
                         if normalize(href) not in {normalize(item) for item in reachable})
        self.assertEqual([], missing)


if __name__ == '__main__':
    unittest.main()
