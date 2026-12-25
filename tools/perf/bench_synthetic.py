#!/usr/bin/env python3
"""Synthetic-only performance benchmark; never opens a real CAESAR_Vault."""
import os,sys,json,time,statistics,tempfile,base64,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def product(i):
    raw=bytes([82,73,70,70])+bytes((i%251 for _ in range(12000)))
    img='data:image/webp;base64,'+base64.b64encode(raw).decode()
    return {'id':i,'name':f'صنف تجريبي {i:03d}','price':1000+i,'image':img,'image_url':'','barcode':f'880000{i:06d}','modifiers':[],'combo_items':[],'kitchen_station':'main','unit':'قطعة','offer_id':None,'include_in_daily_totals':True}
def order(i):
    pid=(i%300)+1
    return {'id':f'ORD-{i+1:06d}','daily_no':i+1,'timestamp':f'2026-12-{1+(i%20):02d}T12:00:00','items':[{'id':pid,'product_id':pid,'name':f'صنف تجريبي {pid:03d}','price':1000+pid,'quantity':1,'modifiers':[]}],'subtotal':1000,'discount_pct':0,'discount_amount':0,'discount_total':0,'rounding_adjustment':0,'total':1000,'type':'سفري','note':'','customer':'','customer_phone':'','table':'','cashier_name':'bench','kitchen_status':'new','kitchen_release':'now','payment':'نقدي','cash_amount':1000,'card_amount':0,'sham_cash_amount':0,'sham_cash_reference':'','cash_received':1000,'change_due':0,'currency':'SYP','exchange_rate':1}
def seed(vault,n=50000):
    mats=[{'id':i,'name':f'مادة تجريبية {i:02d}','unit':'كغ','stock':1000+i,'low_stock_threshold':50} for i in range(1,26)]
    purchases=[{'id':f'PUR-{i:04d}','date':'2026-12-10','material_id':(i%25)+1,'amount':50000+i,'paid_amount':25000,'quantity':100,'unit':'كغ'} for i in range(1,101)]
    moves=[{'id':f'MOV-{i:05d}','material':f'مادة تجريبية {(i%25)+1:02d}','quantity':(-1 if i%2 else 1)*i,'movement_type':'purchase' if i%2==0 else 'consumption','timestamp':'2026-12-10T12:00:00','unit':'كغ'} for i in range(1,501)]
    data={'menu':{'قسم تجريبي':[product(i) for i in range(1,301)]},'orders':[order(i) for i in range(n)],'orders_archive':[],'shifts':[],'log':[],'cash_movements':[],'payment_movements':[],'print_log':[],'materials':mats,'inventory':copy.deepcopy(mats),'inventory_movements':moves,'purchases':purchases,'expenses':purchases,'settings':{'currency':'SYP','restaurant':{'name':'مطعم تجريبي فقط'},'commercial':{'setup_completed':True,'machine_id':'SYNTHETIC','license_id':'SYNTHETIC','license_key':'SYNTHETIC'},'features':{'reports':True},'printer':{'auto_print_receipt':False,'auto_print_kitchen':False},'telegram_backup':{'enabled':False}},'users':[{'username':'bench','role':'manager','password_hash':''}]}
    vault.mkdir(parents=True,exist_ok=True); (vault/'backups').mkdir(); (vault/'data.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
def timed(fn,reps=3):
    vals=[]; last=None
    for _ in range(reps):
        t=time.perf_counter(); last=fn(); vals.append((time.perf_counter()-t)*1000)
    return {'samples_ms':[round(x,2) for x in vals],'median_ms':round(statistics.median(vals),2),'response_bytes':last if isinstance(last,int) else None}
with tempfile.TemporaryDirectory(prefix='caesar-synthetic-') as td:
    vault=Path(td); seed(vault); os.environ['CAESAR_VAULT_DIR']=td; sys.path.insert(0,'/tmp/caesar-deps'); sys.path.insert(0,str(ROOT))
    from app import server
    server.installation_license_valid=lambda data: True
    c=server.app.test_client()
    with c.session_transaction() as s: s.update(username='bench',role='manager',screen_locked=False)
    server.load()
    def req(path,method='get',**kw):
        r=getattr(c,method)(path,**kw); return len(r.data)
    out={'load':timed(lambda:len(json.dumps(server.load(),ensure_ascii=False)),3)}
    def save_once():
        d=server.load(); d.setdefault('settings',{})['bench_marker']=str(time.time_ns()); server.save(d); return 0
    out['save']=timed(save_once,3)
    for name,path in [('menu','/api/menu'),('settings','/api/settings/features'),('inventory','/api/inventory'),('inventory_center','/api/inventory-center'),('reports','/api/analytics?period=daily'),('orders_page','/api/orders?limit=200&offset=0'),('orders_full','/api/orders')]: out[name]=timed(lambda p=path:req(p),1 if name=='orders_full' else 3)
    out['save_order']=timed(lambda:req('/api/orders','post',json={'items':[{'product_id':1,'quantity':1}],'payment':'نقدي','cash_received':1001,'type':'سفري'}),3)
    out['close_shift']=timed(lambda:req('/api/shifts/close','post',json={}),1)
    sizes={'data_json_bytes':(vault/'data.json').stat().st_size,'sqlite_bytes':(vault/'caesar.sqlite3').stat().st_size if (vault/'caesar.sqlite3').exists() else 0}
    print(json.dumps({'orders':50000,'products':300,'materials':25,'purchases':100,'movements':500,'measurements':out,'sizes':sizes},ensure_ascii=False,indent=2))
