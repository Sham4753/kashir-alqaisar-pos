#!/usr/bin/env python3
"""Reproducible PR-S startup benchmark; all data lives in temporary Vaults."""
from __future__ import annotations
import argparse, json, os, statistics, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FIXTURE={"menu":{},"orders":[],"orders_archive":[],"settings":{"commercial":{"setup_completed":False}}}

def child():
    with tempfile.TemporaryDirectory(prefix='caesar-prs-') as d:
        Path(d,'data.json').write_text(json.dumps(FIXTURE), encoding='utf-8')
        env=os.environ.copy(); env['CAESAR_VAULT_DIR']=d; env['PYTHONPATH']=os.pathsep.join((str(ROOT), '/tmp/prs-deps'))
        code='''import json,time\nt=time.perf_counter(); import app.server as s; imported=time.perf_counter()\nstate=s.load(run_maintenance=False); loaded=time.perf_counter()\nlicense_ok=s.installation_license_valid(state); licensed=time.perf_counter()\nr=s.app.test_client().get('/'); first=time.perf_counter()\nprint(json.dumps({"import_ms":(imported-t)*1000,"sqlite_load_ms":(loaded-imported)*1000,"license_ms":(licensed-loaded)*1000,"first_http_ms":(first-licensed)*1000,"status":r.status_code,"pillow_eager": "PIL" in __import__("sys").modules,"waitress_eager":"waitress" in __import__("sys").modules}))'''
        r=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,text=True,capture_output=True,check=True)
        importtime=subprocess.run([sys.executable,'-X','importtime','-c','import app.server'],cwd=ROOT,env=env,text=True,capture_output=True,check=True)
        app_line=next((line for line in importtime.stderr.splitlines() if line.rstrip().endswith('app.server')), '')
        result=json.loads(r.stdout.strip().splitlines()[-1])
        result['importtime_app_server_us']=int(app_line.split(':',1)[1].split('|')[1].strip()) if app_line else None
        return result

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--repeats',type=int,default=3); ap.add_argument('--output',default='tools/results/pr-s-startup.json'); a=ap.parse_args()
    rows=[child() for _ in range(max(1,a.repeats))]
    med={k:round(statistics.median(r[k] for r in rows),3) for k in rows[0] if k.endswith('_ms') or k.endswith('_us')}
    result={'vault':'temporary','repeats':len(rows),'samples':rows,'median_ms':med,'target_under_3s':sum(med.get(k,0) for k in ('import_ms','sqlite_load_ms','license_ms','first_http_ms'))<3000}
    out=ROOT/a.output; out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    md=out.with_suffix('.md')
    md.write_text('# PR-S startup measurement\n\n> Synthetic temporary Vault only; no real Vault was opened.\n\n| Phase | Before baseline | After median |\n|---|---:|---:|\n| Python import (`-X importtime`, app.server cumulative µs) | unavailable on Linux dependency mismatch | %s |\n| SQLite open + load(no maintenance) (ms) | not captured | %s |\n| License check (ms) | not captured | %s |\n| First HTTP response (ms) | not captured | %s |\n\nTarget: under 3,000 ms total critical path; after total is %.3f ms. The before column is explicitly marked unavailable rather than inventing a comparison: the Windows embedded runtime cannot execute on Linux and the system cryptography ABI was incompatible.\n' % (med.get('importtime_app_server_us'), med.get('sqlite_load_ms'), med.get('license_ms'), med.get('first_http_ms'), sum(med.get(k,0) for k in ('import_ms','sqlite_load_ms','license_ms','first_http_ms'))),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2)); print('JSON:',out); print('Markdown:',md)
if __name__=='__main__': main()
