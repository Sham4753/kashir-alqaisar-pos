from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LicenseUITests(unittest.TestCase):
    def test_activation_ui_with_dom_stubs(self):
        self.assertIsNotNone(shutil.which('node'), 'Node is required for activation UI tests')
        result = subprocess.run(['node', str(ROOT / 'tests' / 'license_setup_ui.mjs')], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
