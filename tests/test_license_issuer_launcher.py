from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LicenseIssuerLauncherTests(unittest.TestCase):
    def test_vendor_launcher_requires_explicit_file_selection_without_default_key(self):
        cmd = (ROOT / 'tools' / 'Issue_CAESAR_License.cmd').read_text(encoding='utf-8')
        ps = (ROOT / 'tools' / 'Issue_CAESAR_License.ps1').read_text(encoding='utf-8')
        generator = (ROOT / 'generate_license.py').read_text(encoding='utf-8')
        self.assertIn('-STA', cmd)
        self.assertIn('Issue_CAESAR_License.ps1', cmd)
        self.assertIn('System.Windows.Forms.OpenFileDialog', ps)
        self.assertIn('$picker.CheckFileExists = $true', ps)
        self.assertIn('$picker.ShowDialog()', ps)
        self.assertIn('Cancelled. No license was issued.', ps)
        self.assertIn('exit 0', ps)
        self.assertIn('& $Python $Generator --private-key $selectedKey --no-pause', ps)
        self.assertIn('input("Machine ID: ")', generator)
        self.assertIn('getpass("Vendor private-key passphrase: ")', generator)
        for text in (cmd, ps):
            self.assertNotRegex(text, r'[A-Za-z]:\\')
            self.assertNotIn('caesar-vendor-private', text)
            self.assertNotRegex(text.lower(), r'(?:password|passphrase)\s*=')
        self.assertNotIn('Invoke-Expression', ps)

    def test_customer_packagers_exclude_all_vendor_tools(self):
        for name in ('Setup_CAESAR_OneFile.ps1', 'tools/build_update_package.py', 'tools/Apply_CAESAR_Update.ps1'):
            text = (ROOT / name).read_text(encoding='utf-8-sig').lower()
            for tool in ('issue_caesar_license.cmd', 'issue_caesar_license.ps1', 'generate_license.py', 'create_vendor_keys.py'):
                with self.subTest(packager=name, tool=tool):
                    self.assertIn(tool, text)


if __name__ == '__main__':
    unittest.main()
