import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class PRSStartupTests(unittest.TestCase):
    def run_child(self, code):
        with tempfile.TemporaryDirectory(prefix='caesar-prs-test-') as vault:
            Path(vault,'data.json').write_text(json.dumps({'menu':{},'orders':[],'orders_archive':[],'settings':{}}),encoding='utf-8')
            env=os.environ.copy(); env.update(CAESAR_VAULT_DIR=vault, PYTHONPATH=os.pathsep.join((str(ROOT), '/tmp/prs-deps')))
            return subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,text=True,capture_output=True,check=True)
    def test_contract_exists_and_startup_is_safe(self):
        contract=json.loads((ROOT/'tests/feature_contracts/pr-s.json').read_text())
        self.assertLess(contract['startup']['target_ms'],3000)
        r=self.run_child("""from app import server\nassert server.Image is None\nassert server.dispatch_routed_job is None\nassert server.submit_a4_windows_print is None\nserver.load(run_maintenance=False)\nprint('ok')""")
        self.assertIn('ok',r.stdout)
    def test_first_response_releases_deferred_maintenance(self):
        r=self.run_child("""from app import server\nserver.installation_license_valid=lambda data: True\nassert server._STARTUP_MAINTENANCE_DEFERRED\nwith server.app.test_client() as c:\n r=c.get('/')\n assert r.status_code in (200, 302)\nassert not server._STARTUP_MAINTENANCE_DEFERRED\nprint('ok')""")
        self.assertIn('ok',r.stdout)
if __name__=='__main__': unittest.main()
