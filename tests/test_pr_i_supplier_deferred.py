import atexit, json, os, sys, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
APP_DIR = Path(__file__).resolve().parents[1] / 'app'; sys.path.insert(0, str(APP_DIR))
V = tempfile.TemporaryDirectory(); atexit.register(V.cleanup); os.environ['CAESAR_VAULT_DIR'] = V.name
import server
class SupplierDeferredTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); v=Path(self.t.name)
  server.VAULT_DIR=str(v); server.DATA_FILE=str(v/'data.json'); server.DATABASE_FILE=str(v/'caesar.sqlite3'); server.FLASH_BACKUP=str(v/'b.json'); server.BACKUP_DIR=str(v/'backups'); server.COLD_ARCHIVE_DIR=str(v/'cold'); Path(server.BACKUP_DIR).mkdir(); Path(server.COLD_ARCHIVE_DIR).mkdir()
  today=date.today(); self.day=today.isoformat(); self.older_day=(today-timedelta(days=1)).isoformat(); self.future_day=(today+timedelta(days=1)).isoformat(); self.too_old_day=(today-timedelta(days=32)).isoformat(); self.old={'id':1,'name':'قديم','quantity':2,'unit':'كغ','price':200,'paid_amount':100,'supplier_id':1,'date':'2025-01-01','purchase_date':'2025-01-01'}
  Path(server.DATA_FILE).write_text(json.dumps({'materials':[self.old.copy()],'suppliers':[{'id':1,'name':'مورد'}],'supplier_payments':[],'expenses':[],'inventory':[],'inventory_movements':[],'cash_movements':[],'audit_log':[],'settings':{'users':[{'username':'manager','role':'manager'},{'username':'cashier','role':'cashier'}], 'commercial':{'setup_completed':True}}},ensure_ascii=False),encoding='utf8')
  server.app.config['TESTING']=True; self.c=server.app.test_client(); self.role('manager')
 def tearDown(self): self.t.cleanup()
 def role(self,r):
  with self.c.session_transaction() as x: x['username']=r;x['role']=r;x['screen_locked']=False
 def req(self,*a,**k):
  with patch.object(server,'installation_license_valid',return_value=True): return self.c.open(*a,**k)
 def test_normal_purchase_without_new_fields_is_received_immediately(self):
  r=self.req('/api/materials',method='POST',json={'name':'فوري','unit':'كغ','quantity':3,'price':300,'paid_amount':300,'supplier_id':1,'payment':'نقدي','purchase_date':self.day})
  self.assertEqual(r.status_code,200); d=server.load(); self.assertEqual(d['inventory'][0]['stock'],3); self.assertEqual(d['cash_movements'][0]['amount'],300)
 def test_explicit_pending_receipt_does_not_touch_inventory(self):
  r=self.req('/api/materials',method='POST',json={'name':'معلق','unit':'كغ','quantity':3,'price':300,'paid_amount':0,'supplier_id':1,'payment':'نقدي','purchase_date':self.day,'pending_receipt':True})
  self.assertEqual(r.status_code,200); d=server.load(); self.assertEqual(d['inventory'],[]); self.assertEqual(d['cash_movements'],[])
  r=self.req('/api/materials/2/receive',method='POST'); self.assertEqual(r.status_code,200); self.assertEqual(server.load()['inventory'][0]['stock'],3)
 def test_manager_only_and_partial_methods_no_double(self):
  self.role('cashier'); r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'نقدي','reference_no':'X'}); self.assertIn(r.status_code,(401,403))
  self.role('manager'); r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','reference_no':'X','payment_date':self.day}); self.assertEqual(r.status_code,201)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','reference_no':'X','payment_date':self.day}); self.assertEqual(r.status_code,409)
  self.assertEqual(server.load()['cash_movements'],[])
 def test_legacy_vault_unchanged(self):
  before=json.dumps(server.load()['materials'],sort_keys=True,ensure_ascii=False); server.supplier_summary(server.load()); after=json.dumps(server.load()['materials'],sort_keys=True,ensure_ascii=False); self.assertEqual(before,after)

 def test_due_invoice_feed_is_manager_only_and_includes_supplier_name(self):
  response=self.req('/api/suppliers/due-invoices')
  self.assertEqual(response.status_code,200)
  body=response.get_json(); self.assertEqual(body['count'],1); self.assertEqual(body['invoices'][0]['supplier_name'],'مورد')
  self.assertEqual(body['invoices'][0]['due_amount'],100)
  self.role('cashier'); response=self.req('/api/suppliers/due-invoices'); self.assertIn(response.status_code,(401,403))

 def test_supplier_payments_are_fifo_and_due_total_matches(self):
  d=server.load(); d['materials']=[
   {'id':2,'name':'ثانية','quantity':1,'unit':'كغ','price':200,'paid_amount':0,'supplier_id':1,'purchase_date':self.day},
   {'id':3,'name':'أولى','quantity':1,'unit':'كغ','price':100,'paid_amount':0,'supplier_id':1,'purchase_date':self.older_day}]
  server.save(d)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':150,'payment':'من جيب المالك','payment_date':self.day,'reference_no':'FIFO-1'}); self.assertEqual(r.status_code,201)
  rows=server.supplier_due_invoices(server.load(),1); self.assertEqual(sum(x['due_amount'] for x in rows),150); self.assertEqual(rows[0]['id'],2); self.assertEqual(rows[0]['due_amount'],150)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':150,'payment':'من جيب المالك','payment_date':self.day,'reference_no':'FIFO-2'}); self.assertEqual(r.status_code,201)
  self.assertEqual(server.supplier_due_invoices(server.load(),1),[])

 def test_supplier_cash_payment_uses_payment_date_and_sham_cash_not_cashbook(self):
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'نقدي','payment_date':self.day,'reference_no':'CASH-1'}); self.assertEqual(r.status_code,201)
  d=server.load(); self.assertEqual(d['cash_movements'][-1]['timestamp'][:10],self.day)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'شام كاش','payment_date':self.day,'reference_no':'SHAM-1'}); self.assertEqual(r.status_code,201)
  d=server.load(); self.assertFalse(any(x.get('reference_id') == d['supplier_payments'][-1]['id'] for x in d['cash_movements']))
  self.assertEqual(d['payment_movements'][-1]['reference_type'],'supplier_payment')

 def test_supplier_payment_rejects_future_old_and_overpay_and_duplicate_without_reference(self):
  today=self.day
  for bad in (self.future_day,self.too_old_day):
   r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':1,'payment':'من جيب المالك','payment_date':bad}); self.assertEqual(r.status_code,400)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10000,'payment':'من جيب المالك','payment_date':today}); self.assertEqual(r.status_code,400)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','payment_date':today}); self.assertEqual(r.status_code,201)
  r=self.req('/api/suppliers/1/payments',method='POST',json={'amount':10,'payment':'من جيب المالك','payment_date':today}); self.assertEqual(r.status_code,409)

if __name__=='__main__': unittest.main()
