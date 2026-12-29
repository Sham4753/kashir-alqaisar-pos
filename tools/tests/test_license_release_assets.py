from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from build_update_package import is_sensitive_or_nonpayload
from validate_license_assets import validate_assets


class LicenseReleaseAssetsTests(unittest.TestCase):
    def test_release_gate_validates_full_list_and_refuses_private_trailer(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = Path(temporary)
            first, second = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
            public = lambda key: key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            (app / 'license_public_key.pem').write_bytes(public(first))
            ring = app / 'license_public_keys.pem'
            ring.write_bytes(public(first) + public(second))
            self.assertEqual(len(validate_assets(app)), 2)
            result = subprocess.run([sys.executable, str(ROOT / 'tools' / 'validate_license_assets.py'), str(app)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0)
            self.assertIn(b'2 trusted key(s)', result.stdout)
            ring.write_bytes(ring.read_bytes() + second.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            with self.assertRaisesRegex(ValueError, 'LICENSE_PUBLIC_KEY_INVALID'):
                validate_assets(app)
            result = subprocess.run([sys.executable, str(ROOT / 'tools' / 'validate_license_assets.py'), str(app)], capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b'PRIVATE KEY', result.stderr)
            ring.unlink()
            with self.assertRaisesRegex(ValueError, 'LICENSE_PUBLIC_KEY_MISSING'):
                validate_assets(app)

    def test_update_builder_cli_works_without_tools_on_interpreter_search_path(self):
        # Embedded Windows _pth does not add the invoked script directory.
        # A disposable cwd keeps the tools directory off the search path while
        # retaining the native cryptography dependency used by the validator.
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            source = folder / 'OneFolder'
            app = source / 'app'
            app.mkdir(parents=True)
            (source / 'CAESAR_POS.exe').write_bytes(b'synthetic executable')
            for name in ('license_public_key.pem', 'license_public_keys.pem'):
                (app / name).write_bytes((ROOT / 'app' / name).read_bytes())
            output = folder / 'update.zip'
            launcher = "import runpy, sys; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
            result = subprocess.run(
                [sys.executable, '-c', launcher,
                 str(ROOT / 'tools' / 'build_update_package.py'),
                 '--source', str(source), '--version', 'ci-isolated-cli',
                 '--output', str(output)],
                cwd=folder, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', errors='replace'))
            self.assertTrue(output.is_file())
            self.assertIn(b'Created:', result.stdout)

    def test_exact_public_asset_allowlists_agree_across_build_and_apply(self):
        for prefix in ('app', '_internal/app', 'runtime/_internal/app'):
            for name in ('license_public_key.pem', 'license_public_keys.pem'):
                relative = f'{prefix}/{name}'
                self.assertFalse(is_sensitive_or_nonpayload(PurePosixPath(relative)))
                windows_path = relative.replace('/', '\\')
                for script in ('Setup_CAESAR_OneFile.ps1', 'tools/Apply_CAESAR_Update.ps1'):
                    self.assertIn("'" + windows_path + "'", (ROOT / script).read_text(encoding='utf-8-sig'))
        for relative in ('app/rogue.pem', 'misc/app/license_public_keys.pem', 'app/license_public_keys.json', 'app/private.pem', 'Issue_CAESAR_License.ps1', 'Issue_CAESAR_License.cmd', 'create_vendor_keys.py'):
            self.assertTrue(is_sensitive_or_nonpayload(PurePosixPath(relative)), relative)

    def test_build_validates_and_hash_checks_both_public_assets(self):
        build = (ROOT / 'Setup_CAESAR_OneFile.ps1').read_text(encoding='utf-8-sig')
        self.assertIn("$LicensePublicAssets = @('license_public_key.pem', 'license_public_keys.pem')", build)
        self.assertIn('validate_license_assets.py', build)
        self.assertIn('Get-FileHash -LiteralPath $SourceTrustAsset', build)
        self.assertIn('Get-FileHash -LiteralPath $BundledTrustAsset', build)
        workflow = (ROOT / '.github/workflows/windows-ci.yml').read_text(encoding='utf-8')
        self.assertIn('found_trust != trust_names', workflow)
        self.assertIn('ring.read_bytes() +', workflow)

    def test_embedded_windows_ci_python_scripts_compile(self):
        workflow = (ROOT / '.github/workflows/windows-ci.yml').read_text(encoding='utf-8')
        scripts = re.findall(r"(?ms)^\s*\$(\w+Script) = @'\n(.*?)^\s*'@", workflow)
        self.assertEqual({name for name, _ in scripts}, {'keyScript', 'verifyZipScript'})
        for name, script in scripts:
            compile(textwrap.dedent(script), name, 'exec')


if __name__ == '__main__':
    unittest.main()
