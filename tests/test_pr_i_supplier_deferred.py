import atexit, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
APP_DIR = Path(__file__).resolve().parents[1] / 'app'; sys.path.insert(0, str(APP_DIR))
V = tempfile.TemporaryDirectory(); atexit.register(V.cleanup); os.environ['CAESAR_VAULT_DIR'] = V.name
import server
class SupplierDeferredTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); v=Path(self.t.name)
  server.VAULT_DIR=str(v); server.DATA_FILE=str(v/'data.json'); server.DATABASE_FILE=str(v/'caesar.sqlite3'); server.FLASH_BACKUP=str(v/'b.json'); server.BACKUP_DIR=str(v/'backups'); server.COLD_ARCHIVE_DIR=str(v/'cold'); Path(server.BACKUP_DIR).mkdir(); Path(server.COLD_ARCHIVE_DIR).mkdir()
  self.day='2026-12-13'; self.old={'id':1,'name':'قديم','quantity':2,'unit':'كغ','price':100,'paid_amount':100,'supplier_id':1,'date':'2025-01-01','purchase_date':'2025-01-01'}
  Path(server.DATA_FILE).write_text(json.dumps({'materials':[self.old.copy()],'suppliers':[{'id':1,'name':'مورد'}],'supplier_payments':[],'expenses':[],'inventory':[],'inventory_movements':[],'cash_movements':[],'audit_log':[],'settings':{'users':[{'username':'manager','role':'manager'},{'username':'cashier','role':'cashier'}]}},ensure_ascii=False),encoding='utf8')
  server.app.config['TESTING']=True; self.c=server.app.test_client(); self.role('manager')
 def tearDown(self): self.t.cleanup()
 def role(self,r):
  with self.c.session_transaction() as x: x['username']=r;x['role']=r;x['screen_locked']=False
 def req(self,*a,**k):
  with patch.object(server,'installation_license_valid',return_value=True): return self.c.open(*a,**k)
 def test_on_account_does_not_touch_cash_and_received_controls_inventory(self):
  before=server.load(); r=self.req('/api/materials',method='POST',json={'name':'معلق','unit':'كغ','quantity':3,'price':300,'paid_amount':0,'supplier_id':1,'payment':'نقدي','purchase_date':self.day})
  self.assertEqual(r.status_code,200); d=server.load(); self.assertEqual(d['inventory'],[]); self.assertEqual(d['cash_movements'],[]); self.assertEqual(d['materials'][0],before['materials'][0])
 def test_manager_only_and_partial_methods_no_double(self):
  self.role('cashier'); r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'نقدي','reference_no':'X'}); self.assertIn(r.status_code,(401,403))
  self.role('manager'); r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','reference_no':'X','payment_date':self.day}); self.assertEqual(r.status_code,201)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','reference_no':'X','payment_date':self.day}); self.assertEqual(r.status_code,409)
  self.assertEqual(server.load()['cash_movements'],[])
 def test_legacy_vault_unchanged(self):
  before=json.dumps(server.load()['materials'],sort_keys=True,ensure_ascii=False); server.supplier_summary(server.load()); after=json.dumps(server.load()['materials'],sort_keys=True,ensure_ascii=False); self.assertEqual(before,after)
if __name__=='__main__': unittest.main()
