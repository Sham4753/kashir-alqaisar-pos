#!/usr/bin/env python3
"""Reproducible, offline, synthetic phase-4 UI QA (no Flask/Vault/printing).

Fixture and audit tests:
  python3 tests/phase4_visual_qa.py --self-test
Baseline fixture smoke, no screenshots (safe while CSS is changing):
  python3 tests/phase4_visual_qa.py --smoke --output /tmp/phase4-smoke
Full requested capture, ONLY after the CSS-ready signal:
  python3 tests/phase4_visual_qa.py --capture

Default output: docs/screenshots/phase-4-orange-design. Each app/*.html is
inventoried dynamically, light/dark, 1366x768 and 390x844. POS is cashier;
other pages are manager. Extra POS states include manager, cart, payment,
mixed tender, wallet tender, pending delivery and settlement. Desktop cart
is explicitly skipped because it is a fixed panel, not a mobile drawer.

Only this file and phase4_fixtures.py are source artifacts. Runtime outputs
include manifest.json/.md, contrast-results.json/.md and storage-regression.json.
Exit 1 = genuine QA findings, 2 = harness/dependency failure, 0 = no automated
failure (NOT WCAG certification; manual-review limitations remain explicit).
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import sys
from threading import Thread
import unittest
from urllib.parse import unquote, urlsplit

from phase4_fixtures import (
    FIXED_ISO, FIXTURE_VERSION, FixtureContractTests, RECEIPT_HTML, SyntheticAPI,
)

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
DEFAULT_OUTPUT = ROOT / "docs/screenshots/phase-4-orange-design"
VIEWPORTS = {"1366x768": {"width": 1366, "height": 768}, "390x844": {"width": 390, "height": 844}}
POS_STATES = ("manager", "cart-mobile", "payment", "payment-mixed", "payment-wallet", "pending-delivery", "delivery-settlement")
# Readiness is a populated DOM assertion, not a generic network-idle sleep.
READY = {
    "index.html": "#products .product-card", "analytics.html": "#productSales > div",
    "attendance.html": "#rows tr", "customers.html": "#customersGrid article",
    "dashboard.html": "#kpis > div, #kpis > article", "debts.html": "#debtsList > div",
    "delivery.html": "#orders article", "employees.html": "#employeesList > div",
    "expenses.html": "#rows tr", "kitchen.html": "#kitchenGrid article",
    "menu_manager.html": "#categoriesList > *, #categoryTabs > *, #menuContainer > *, #menuGrid > *, #productsList > *, #menuList > *",
    "orders_list.html": "#ordersList > div", "printer_settings.html": "#receiptRasterPreview",
    "qr_menu.html": "#menu article", "raw_materials.html": "#materialsList > div",
    "settings.html": "#restaurantName", "shift.html": "#cashierRows tr",
    "tables.html": "#tablesGrid article", "waiting_screen.html": "#readyGrid article",
    "welcome.html": "#cashierSelect option, #userSelect option, #usersList > *, #username option",
}

# Browser-side visibility and geometry are shared by layout and contrast tests.
JS_COMMON = r"""
const cssPath = el => {
  if (!el || el.nodeType !== 1) return '';
  if (el.id) return '#' + CSS.escape(el.id);
  const parts=[];
  for(let e=el;e&&e.nodeType===1&&parts.length<5;e=e.parentElement){
    let p=e.tagName.toLowerCase();
    if(e.id){parts.unshift('#'+CSS.escape(e.id));break;}
    if(e.classList.length)p+='.'+[...e.classList].slice(0,2).map(CSS.escape).join('.');
    if(e.parentElement){const siblings=[...e.parentElement.children].filter(s=>s.tagName===e.tagName);if(siblings.length>1)p+=':nth-of-type('+(siblings.indexOf(e)+1)+')';}
    parts.unshift(p);
  }
  return parts.join(' > ');
};
const box = r => ({x:+r.x.toFixed(2),y:+r.y.toFixed(2),width:+r.width.toFixed(2),height:+r.height.toFixed(2),right:+r.right.toFixed(2),bottom:+r.bottom.toFixed(2)});
const visible = (el,rect=el?.getBoundingClientRect(),hit=true) => {
  if(!el||!rect||rect.width<0.5||rect.height<0.5)return false;
  for(let p=el;p;p=p.parentElement){const s=getComputedStyle(p);if(s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||+s.opacity===0)return false;}
  let l=Math.max(0,rect.left),t=Math.max(0,rect.top),r=Math.min(innerWidth,rect.right),b=Math.min(innerHeight,rect.bottom);
  let fixedOwner=null;for(let p=el;p;p=p.parentElement){if(getComputedStyle(p).position==='fixed'){fixedOwner=p;break;}}
  let aboveFixed=fixedOwner===el;
  for(let p=el.parentElement;p;p=p.parentElement){if(aboveFixed)continue;const s=getComputedStyle(p),q=p.getBoundingClientRect();if(/hidden|clip|auto|scroll/.test(s.overflowX)){l=Math.max(l,q.left);r=Math.min(r,q.right);}if(/hidden|clip|auto|scroll/.test(s.overflowY)){t=Math.max(t,q.top);b=Math.min(b,q.bottom);}if(p===fixedOwner)aboveFixed=true;}
  if(r<=l||b<=t)return false;
  if(!hit)return true;
  return [[(l+r)/2,(t+b)/2],[l+Math.min(2,(r-l)/2),(t+b)/2],[r-Math.min(2,(r-l)/2),(t+b)/2]].some(([x,y])=>{const top=document.elementFromPoint(x,y);return top&&(el===top||el.contains(top)||(el instanceof SVGElement&&el.ownerSVGElement===top));});
};
"""

LAYOUT_JS = "() => {" + JS_COMMON + r"""
const overlap=(a,b)=>{if(!a||!b||!visible(a,undefined,false)||!visible(b,undefined,false))return null;const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();const w=Math.min(x.right,y.right)-Math.max(x.left,y.left),h=Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top);return w>1&&h>1?{first:cssPath(a),second:cssPath(b),intersection:{width:+w.toFixed(2),height:+h.toFixed(2)}}:null;};
const theme=document.querySelector('.q-theme-toggle');
const rail=document.body.classList.contains('q-has-appbar')?document.querySelector('.q-appbar'):null;
const navigation=rail?{background:getComputedStyle(rail).backgroundColor,rect:box(rail.getBoundingClientRect())}:null;
const overlaps=[...document.querySelectorAll('#connectionStatus,.q-appbar-status,#menuSyncStatus,.menu-sync-status,[data-menu-status]')].map(e=>overlap(e,theme)).filter(Boolean);
const overflow=[];
for(const e of document.body.querySelectorAll('*')){const r=e.getBoundingClientRect();if(visible(e,r,false)&&(r.right>innerWidth+1||r.left < -1)){overflow.push({selector:cssPath(e),rect:box(r),scrollWidth:e.scrollWidth,clientWidth:e.clientWidth});}}
const controls={};
for(const id of ['searchInput','categoryBar','clearButton','undoButton','holdButton','heldOrdersButton','checkoutButton','openCartButton','closeCartButton','pendingDeliveryToggle','pendingDeliveryClose','paymentMethod','paymentAdjustment','cashReceived','cashAmount','cardAmount','shamCashAmount','shamCashReference','confirmPaymentButton','paymentCancelButton','cashierLockButton','lockButton','cashierReprintButton']){
 const e=document.getElementById(id);if(!e)continue;const r=e.getBoundingClientRect();controls[id]={exists:true,visible:visible(e,r),rendered:visible(e,r,false),fully_in_viewport:r.x>=-1&&r.y>=-1&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1,disabled:!!e.disabled,rect:box(r),accessible_name:e.getAttribute('aria-label')||e.innerText||e.title||''};
}
const hidden_element_leaks=[...document.querySelectorAll('[hidden]')].filter(e=>visible(e,undefined,false)).map(cssPath);
const role_visibility=[...document.querySelectorAll('[data-role]')].map(e=>({selector:cssPath(e),requirement:e.dataset.role,hidden:e.hidden,aria_hidden:e.getAttribute('aria-hidden'),display:getComputedStyle(e).display,rendered:visible(e,undefined,false)}));
return {navigation,viewport:{width:innerWidth,height:innerHeight},document:{scrollWidth:document.documentElement.scrollWidth,clientWidth:document.documentElement.clientWidth,bodyScrollWidth:document.body.scrollWidth},horizontal_overflow:document.documentElement.scrollWidth>innerWidth+1,overflow_elements:overflow,menu_status_theme_overlap:overlaps,hidden_element_leaks,role_visibility,controls,theme:{class:document.body.classList.contains('dark')?'dark':document.body.classList.contains('light')?'light':'missing',button:theme?{visible:visible(theme),title:theme.title,rect:box(theme.getBoundingClientRect())}:null},body_text_length:document.body.innerText.trim().length};
}"""

CONTRAST_JS = "() => {" + JS_COMMON + r"""
const parseColor=v=>{
 if(!v||v==='none'||v==='transparent')return [0,0,0,0];
 const n=v.match(/[+-]?(?:\d*\.?\d+)(?:e[+-]?\d+)?/gi)?.map(Number);if(!n||n.length<3)return null;
 if(/^rgba?\(/i.test(v))return [n[0],n[1],n[2],n.length>3?n[3]:1];
 if(/^color\(srgb\s/i.test(v))return [n[0]*255,n[1]*255,n[2]*255,n.length>3?n[3]:1];
 if(/^color\(srgb-linear\s/i.test(v)){const gamma=x=>255*(x<=0.0031308?12.92*x:1.055*x**(1/2.4)-0.055);return [gamma(n[0]),gamma(n[1]),gamma(n[2]),n.length>3?n[3]:1];}
 return null; // Other color spaces require manual review, never guessed RGB.
};
const blend=(f,b)=>{const a=f[3]+b[3]*(1-f[3]);return a?[(f[0]*f[3]+b[0]*b[3]*(1-f[3]))/a,(f[1]*f[3]+b[1]*b[3]*(1-f[3]))/a,(f[2]*f[3]+b[2]*b[3]*(1-f[3]))/a,a]:[0,0,0,0];};
const luminance=c=>c.slice(0,3).map(x=>{x/=255;return x<=0.04045?x/12.92:((x+0.055)/1.055)**2.4;}).reduce((a,v,i)=>a+v*[0.2126,0.7152,0.0722][i],0);
const ratio=(a,b)=>{const x=luminance(a),y=luminance(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);};
const format=c=>c?'rgba('+c.slice(0,3).map(x=>Math.round(x)).join(',')+','+c[3].toFixed(3)+')':null;
const background=el=>{
 const chain=[];for(let e=el;e;e=e.parentElement)chain.unshift(e);
 let bg=[255,255,255,1],reasons=[];
 for(const e of chain){const s=getComputedStyle(e),c=parseColor(s.backgroundColor);if(c)bg=blend(c,bg);else reasons.push('unsupported background color '+s.backgroundColor);
   if(s.backgroundImage!=='none')reasons.push('background image/gradient on '+cssPath(e));
   if(+s.opacity<0.999)reasons.push('group opacity '+s.opacity+' on '+cssPath(e));
   if(s.filter!=='none'||(s.backdropFilter&&s.backdropFilter!=='none'))reasons.push('filter/backdrop-filter on '+cssPath(e));
   if(s.mixBlendMode!=='normal')reasons.push('mix-blend-mode on '+cssPath(e));
   for(const pseudo of ['::before','::after']){const p=getComputedStyle(e,pseudo);if(p.content&&p.content!=='none'&&p.content!=='normal'&&p.display!=='none'&&(+parseColor(p.backgroundColor)?.[3]>0||p.backgroundImage!=='none'))reasons.push('painted pseudo-element '+pseudo+' on '+cssPath(e));}
 }
 return {color:bg,reasons:[...new Set(reasons)]};
};
const results=[],seen=new Set();
const record=(el,text,kind,color,threshold,extra={})=>{
 const s=getComputedStyle(el),bg=background(el),fg=parseColor(color),control=el.closest('button,input,select,textarea,[role="button"],a'),disabled=!!el.closest(':disabled,[aria-disabled="true"],[inert]');
 const item={selector:cssPath(el),control:control?cssPath(control):null,accessible_name:control?(control.getAttribute('aria-label')||control.title||control.innerText||'').trim():null,text:text.slice(0,180),kind,font_size_px:parseFloat(s.fontSize),font_weight:s.fontWeight,threshold,foreground:color,background:format(bg.color),...extra};
 if(disabled){item.status='exempt-disabled';item.reason='Inactive UI component: WCAG 1.4.3/1.4.11 exemption';}
 else if(!fg){item.status='manual-review';item.reasons=['unsupported foreground '+color,...bg.reasons];}
 else if(bg.reasons.length){item.status='manual-review';item.reasons=bg.reasons;item.flat_color_estimate_only=+ratio(blend(fg,bg.color),bg.color).toFixed(3);}
 else{const n=ratio(blend(fg,bg.color),bg.color);item.ratio=+n.toFixed(3);item.status=n+1e-9>=threshold?'pass':'fail';}
 const key=JSON.stringify([item.selector,item.kind,item.text,item.foreground,item.threshold]);if(!seen.has(key)){seen.add(key);results.push(item);}
};
const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(walker.nextNode()){
 const n=walker.currentNode,e=n.parentElement,text=n.textContent.replace(/\s+/g,' ').trim();if(!e||!text||e.closest('script,style,noscript,svg,option'))continue;
 const range=document.createRange();range.selectNodeContents(n);if(![...range.getClientRects()].some(r=>visible(e,r)))continue;
 const s=getComputedStyle(e),size=parseFloat(s.fontSize),weight=Number.parseInt(s.fontWeight)||400,large=size>=24||(size>=18.6666667&&weight>=700);
 record(e,text,'text',s.color,large?3:4.5,{large_text:large,standard:'WCAG 2.2 AA 1.4.3'});
}
for(const e of document.querySelectorAll('input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]),textarea,select')){
 if(!visible(e))continue;const s=getComputedStyle(e),text=e.tagName==='SELECT'?e.selectedOptions?.[0]?.textContent:(e.type==='password'?'•'.repeat(e.value.length):e.value);
 const large=parseFloat(s.fontSize)>=24||(parseFloat(s.fontSize)>=18.6666667&&parseInt(s.fontWeight)>=700);
 if(text)record(e,String(text),'control-value',s.color,large?3:4.5,{large_text:large,standard:'WCAG 2.2 AA 1.4.3'});
 else if(e.placeholder){const p=getComputedStyle(e,'::placeholder');if(+p.opacity!==1){const b=background(e),fg=parseColor(p.color);if(fg)fg[3]*=+p.opacity;record(e,e.placeholder,'placeholder',fg?format(fg):p.color,4.5,{standard:'WCAG 2.2 AA 1.4.3'});}else record(e,e.placeholder,'placeholder',p.color,4.5,{standard:'WCAG 2.2 AA 1.4.3'});}
}
for(const svg of document.querySelectorAll('button svg,a[href] svg,[role="button"] svg')){
 if(!visible(svg))continue;
 const parent=svg.closest('button,a,[role="button"]'),isIconOnly=!parent.innerText?.trim();
 const shapes=svg.querySelectorAll('path,circle,rect,line,polyline,polygon,ellipse,use');
 if(!shapes.length){results.push({selector:cssPath(svg),kind:'svg-icon',status:'manual-review',reason:'No auditable SVG geometry'});continue;}
 for(const shape of shapes){const s=getComputedStyle(shape);if(s.display==='none'||s.visibility==='hidden')continue;for(const property of ['stroke','fill']){if(property==='stroke'&&parseFloat(s.strokeWidth)===0)continue;const c=parseColor(s[property]);if(!c||c[3]===0)continue;const alpha=property==='stroke'?+s.strokeOpacity:+s.fillOpacity;c[3]*=alpha;if(+s.opacity<0.999)c[3]*=+s.opacity;record(shape,parent.getAttribute('aria-label')||parent.title||'SVG control icon','svg-'+property,format(c),3,{icon_only:isIconOnly,standard:'WCAG 2.2 AA 1.4.11'});}}
}
const summary={};for(const row of results)summary[row.status]=(summary[row.status]||0)+1;
return {summary,results,scope:'Rendered, viewport-intersecting, non-occluded text/control values/placeholders and actionable SVG fill/stroke; disabled controls are exempt.',limitations:['Not a complete WCAG accessibility conformance test.','Images/gradients, group opacity, painted pseudo-elements, blend modes and filters require manual review, never automatic pass.','No hover/focus/pressed state or raster-image glyph analysis; checkbox borders and generic component boundary contrast are not certified.','Computed backgrounds are alpha-composited through ancestors onto the browser white canvas; overlapping sibling backgrounds and complex glyph clipping need manual review.']};
}"""


class StaticOnlyHandler(SimpleHTTPRequestHandler):
    """Defense in depth: even a missing browser route cannot hit a live API."""
    extensions = {".html", ".css", ".js", ".json", ".webmanifest", ".woff", ".woff2", ".ttf", ".otf", ".ico", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}

    def log_message(self, *_):
        pass

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        candidate = (APP / path.lstrip('/')).resolve()
        if path.startswith('/api/') or not candidate.is_relative_to(APP) or candidate.suffix.lower() not in self.extensions:
            self.send_error(403, "QA static-only server")
            return
        super().do_GET()

    def do_POST(self):
        self.send_error(405, "QA server rejects mutations")
    do_DELETE = do_PUT = do_PATCH = do_POST


@contextmanager
def static_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticOnlyHandler, directory=str(APP)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def init_script(theme="light", storage_mode="normal"):
    return r"""(() => {
 const NativeDate=Date,fixed=NativeDate.parse(FIXED_ISO);
 class FixedDate extends NativeDate{constructor(...a){super(...(a.length?a:[fixed]));}static now(){return fixed;}}
 window.Date=FixedDate;
 const seed=THEME,mode=STORAGE_MODE,nativeGet=Storage.prototype.getItem,nativeSet=Storage.prototype.setItem;
 if(nativeGet.call(localStorage,'caesar-ui-theme')===null)nativeSet.call(localStorage,'caesar-ui-theme',seed);
 window.__qaStorage={mode,reads:[],writes:[]};
 Storage.prototype.getItem=function(key){window.__qaStorage.reads.push(key);if(mode==='read-blocked'||mode==='both-blocked')throw new DOMException('Synthetic storage read blocked','SecurityError');return nativeGet.call(this,key);};
 Storage.prototype.setItem=function(key,value){window.__qaStorage.writes.push(key);if(mode==='write-blocked'||mode==='both-blocked')throw new DOMException('Synthetic storage write blocked','SecurityError');return nativeSet.call(this,key,value);};
 window.__qaPrintAttempts=[];window.print=()=>{window.__qaPrintAttempts.push('window.print');throw Error('Actual printing forbidden in QA');};
 window.open=(...args)=>{window.__qaPrintAttempts.push('window.open '+args[0]);return null;};
 })();""".replace("FIXED_ISO", json.dumps(FIXED_ISO)).replace("THEME", json.dumps(theme)).replace("STORAGE_MODE", json.dumps(storage_mode))


def chromium_path(playwright, explicit=None):
    choices = [explicit, "/usr/bin/chromium", playwright.chromium.executable_path]
    for path in choices:
        if path and Path(path).is_file():
            return path
    raise RuntimeError("Chromium not found; pass --chromium /absolute/path (python playwright is required).")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_receipt_png(browser):
    """Only synthetic image asset: test-browser raster of a test-only receipt."""
    page = browser.new_page(viewport={"width": 320, "height": 460}, device_scale_factor=1)
    try:
        page.set_content(RECEIPT_HTML)
        return page.screenshot(type="png", full_page=True, animations="disabled")
    finally:
        page.close()


def create_context(browser, base, page_name, theme, viewport, role, receipt_png, storage_mode="normal"):
    context = browser.new_context(viewport=viewport, device_scale_factor=1, locale="ar-SY", timezone_id="Asia/Damascus", color_scheme=theme, reduced_motion="reduce", service_workers="block", accept_downloads=False)
    context.add_init_script(init_script(theme, storage_mode))
    api = SyntheticAPI(role=role, page=page_name, receipt_png=receipt_png)
    events = {"api_requests": [], "unhandled_api": [], "blocked_mutations": [], "blocked_external": [], "replaced_images": [], "http_errors": [], "console_errors": [], "page_errors": [], "dialogs": []}

    def route_request(route):
        request = route.request
        parsed = urlsplit(request.url)
        if parsed.scheme in {"data", "blob", "about"}:
            route.continue_()
            return
        if f"{parsed.scheme}://{parsed.netloc}" != base:
            events["blocked_external"].append({"url": request.url, "method": request.method})
            route.abort("blockedbyclient")
            return
        if parsed.path.startswith('/api/'):
            response = api.response(request.url, request.method)
            events["api_requests"].append({"path": parsed.path, "query": parsed.query, "method": request.method, "status": response.status})
            if response.status == 501:
                events["unhandled_api"].append(events["api_requests"][-1])
            if response.status == 405:
                events["blocked_mutations"].append(events["api_requests"][-1])
            route.fulfill(status=response.status, body=response.body(), content_type=response.content_type, headers={"Cache-Control": "no-store"})
            return
        if request.method not in {"GET", "HEAD"}:
            events["blocked_mutations"].append({"path": parsed.path, "method": request.method})
            route.fulfill(status=405, body="QA blocks all network mutations")
            return
        # No repository/customer logos or real product photographs in artifacts.
        if request.resource_type == "image" or Path(parsed.path).suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp"}:
            events["replaced_images"].append(parsed.path)
            route.fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><rect width="64" height="64" fill="#f4f4f5"/><path d="M12 16h40M12 32h40M12 48h40" stroke="#71717a" stroke-width="4"/></svg>')
            return
        route.continue_()

    context.route("**/*", route_request)
    page = context.new_page()
    page.set_default_timeout(4500)
    page.on("pageerror", lambda error: events["page_errors"].append(str(error)))
    page.on("console", lambda msg: events["console_errors"].append(msg.text) if msg.type == "error" else None)
    page.on("response", lambda response: events["http_errors"].append({"url": response.url, "status": response.status}) if response.status >= 400 else None)
    def dismiss(dialog):
        events["dialogs"].append({"type": dialog.type, "message": dialog.message})
        dialog.dismiss()
    page.on("dialog", dismiss)
    return context, page, events


def settle(page):
    # Runtime clocks/timestamps are frozen, but real timers and polling remain.
    page.evaluate("async () => { await document.fonts.ready; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }")
    page.wait_for_timeout(180)


def ready_page(page, name, events):
    notes = []
    if name == "analytics.html":
        page.locator('button[onclick="loadReport()"]').click()
    if name == "qr_menu.html":
        page.wait_for_timeout(180)
        if page.locator("#menu article").count() == 0:
            # Existing public page defines but may not invoke its loader. Populate
            # via its real page function, clearly record this application issue.
            page.evaluate("async () => { if(typeof load === 'function') await load(); }")
            notes.append("qr_menu required explicit real load() invocation; automatic page initialization did not populate menu")
    if name == "menu_manager.html":
        page.wait_for_function("document.querySelectorAll('#prodCatSelect option').length>1")
        page.locator('#prodCatSelect').select_option('وجبات')
        page.locator('#prodSelect').select_option('101')
        page.wait_for_function("document.getElementById('prodName').value.includes('وجبة اختبار أ')")
    elif name == "welcome.html":
        page.wait_for_function("document.body.innerText.includes('كاشير تجريبي أ')")
    elif name in READY:
        page.wait_for_selector(READY[name], state="attached")
    else:
        page.wait_for_selector("body.caesar-ui", state="attached")
    if name == "settings.html":
        page.wait_for_function("document.getElementById('restaurantName').value.includes('اصطناعي')")
    if name == "printer_settings.html":
        page.wait_for_function("document.getElementById('receiptRasterPreview').complete && document.getElementById('receiptRasterPreview').naturalWidth>0")
    settle(page)
    return notes


def seed_cart(page, viewport):
    page.locator("#products .product-card").nth(0).click()
    page.locator("#products .product-card").nth(2).click()
    page.locator("#products .product-card").nth(4).click()
    if viewport["width"] <= 1080:
        page.locator("#openCartButton").click()
        page.wait_for_function("document.body.classList.contains('cart-open')")
    page.locator("#customerName").fill("زبون سلة اصطناعي")


def activate_state(page, state, viewport):
    if state in {"default", "manager"}:
        return
    if state == "pending-delivery":
        if viewport["width"] <= 600:
            page.locator("#pendingDeliveryToggle").click()
            page.wait_for_function("document.body.classList.contains('pending-delivery-open')")
        page.wait_for_selector("#pendingDeliveryList .pending-delivery-card", state="visible")
        return
    if state == "delivery-settlement":
        if viewport["width"] <= 600:
            page.locator("#pendingDeliveryToggle").click()
        page.locator(".pending-delivery-settle").first.click()
    else:
        seed_cart(page, viewport)
        if state == "cart-mobile":
            return
        page.locator("#checkoutButton").click()
    page.wait_for_selector("#paymentOverlay.show", state="visible")
    if state == "payment-mixed":
        total = float(page.locator("#cashReceived").input_value())
        page.locator("#paymentMethod").select_option("مختلط")
        page.locator("#cashAmount").fill(str(total // 2))
        page.locator("#cardAmount").fill("0")
        page.locator("#shamCashAmount").fill(str(total - total // 2))
        page.locator("#shamCashReference").fill("QA-MIXED-REFERENCE")
    elif state == "payment-wallet":
        page.locator("#paymentMethod").select_option("شام كاش")
        page.locator("#shamCashReference").fill("QA-WALLET-REFERENCE")
    settle(page)


def control_findings(layout, name, state, viewport, reachability=None):
    if name != "index.html":
        return []
    c = layout["controls"]
    if state.startswith("payment") or state == "delivery-settlement":
        expected = ["paymentMethod", "confirmPaymentButton", "paymentCancelButton"]
        if state in {"payment", "delivery-settlement"}:
            expected += ["paymentAdjustment", "cashReceived"]
        elif state == "payment-mixed":
            expected += ["cashAmount", "cardAmount", "shamCashAmount", "shamCashReference"]
        elif state == "payment-wallet":
            expected += ["shamCashReference"]
    elif state == "pending-delivery":
        expected = ["pendingDeliveryClose"] if viewport["width"] <= 600 else []
    elif state == "cart-mobile" or viewport["width"] > 1080:
        expected = ["clearButton", "checkoutButton"]
    else:
        expected = ["searchInput", "categoryBar", "openCartButton"]
        if state != "manager":
            expected.append("pendingDeliveryToggle")
    findings = []
    for key in expected:
        if c.get(key, {}).get("visible"):
            continue
        # Scrollable modal fields need not all share one small viewport. Sticky
        # confirm/cancel must remain visible; each other field must be reachable
        # by actual focus/scroll without occlusion, measured separately below.
        if reachability and key not in {"confirmPaymentButton", "paymentCancelButton"} and reachability.get(key, {}).get("visible_after_focus"):
            continue
        findings.append({"kind": "pos-control-not-visible", "control": key, "detail": c.get(key), "reachability": (reachability or {}).get(key)})
    return findings


def payment_reachability(page):
    """Exercise real browser focus/scroll; don't hide an occluded control."""
    saved = page.evaluate("() => [...document.querySelectorAll('*')].filter(e=>e.scrollHeight>e.clientHeight||e.scrollWidth>e.clientWidth).map(e=>({id:e.id,tag:e.tagName,index:[...document.querySelectorAll('*')].indexOf(e),top:e.scrollTop,left:e.scrollLeft}))")
    result = {}
    try:
        for key in ("paymentAdjustment", "paymentMethod", "cashAmount", "cardAmount", "shamCashAmount", "shamCashReference", "cashReceived", "confirmPaymentButton", "paymentCancelButton"):
            locator = page.locator('#' + key)
            if not locator.is_visible():
                continue
            try:
                page.evaluate("() => document.activeElement?.blur()")
                locator.focus()
                settle(page)
                metrics = page.evaluate(LAYOUT_JS)["controls"].get(key, {})
                result[key] = {"visible_after_focus": metrics.get("visible", False), "rect_after_focus": metrics.get("rect"), "disabled": metrics.get("disabled"), "payment_scroll_top": page.locator('.payment-card').evaluate('(e)=>e.scrollTop')}
            except Exception as error:
                result[key] = {"visible_after_focus": False, "error": str(error)}
    finally:
        page.evaluate("saved => { const elements=[...document.querySelectorAll('*')];for(const item of saved){const e=elements[item.index];if(e){e.scrollTop=item.top;e.scrollLeft=item.left;}}}", saved)
    return result


def capture_case(browser, base, output, name, theme, size, state, receipt_png, args):
    viewport = VIEWPORTS[size]
    role = "cashier" if name == "index.html" and state != "manager" else "manager"
    case_id = f"{Path(name).stem}--{state}--{theme}--{size}"
    record = {"id": case_id, "page": name, "theme": theme, "viewport": size, "state": state, "role": role, "status": "pending", "screenshot": None, "findings": []}
    context, page, events = create_context(browser, base, name, theme, viewport, role, receipt_png)
    contrast = None
    try:
        page.goto(f"{base}/{name}", wait_until="load", timeout=20000)
        notes = ready_page(page, name, events)
        record["readiness_notes"] = notes
        if notes:
            record["findings"].append({"kind": "manual-page-initialization", "notes": notes})
        activate_state(page, state, viewport)
        settle(page)
        reachability = None
        if name == "index.html" and (state.startswith("payment") or state == "delivery-settlement"):
            reachability = payment_reachability(page)
            record["payment_control_reachability"] = reachability
            if state == "payment-mixed":
                page.evaluate("() => document.activeElement?.blur()")
                page.locator('#shamCashReference').focus()
                settle(page)
        record["layout"] = page.evaluate(LAYOUT_JS)
        if record["layout"].get("navigation") and record["layout"]["navigation"]["background"] != "rgb(16, 16, 16)":
            record["findings"].append({"kind": "navigation-not-black", "actual": record["layout"]["navigation"]["background"]})
        if record["layout"]["horizontal_overflow"]:
            record["findings"].append({"kind": "horizontal-overflow"})
        if record["layout"]["menu_status_theme_overlap"]:
            record["findings"].append({"kind": "menu-status-theme-overlap"})
        if record["layout"]["theme"]["class"] != theme:
            record["findings"].append({"kind": "incorrect-theme", "actual": record["layout"]["theme"]["class"]})
        if record["layout"]["hidden_element_leaks"]:
            record["findings"].append({"kind": "hidden-element-visible", "selectors": record["layout"]["hidden_element_leaks"]})
        if name == "index.html":
            for node in record["layout"]["role_visibility"]:
                requirement = node["requirement"]
                allowed = requirement == "manager" and role == "manager" or requirement == "management" and role in {"manager", "supervisor"} or requirement == "cashier" and role == "cashier"
                if not allowed and (not node["hidden"] or node["aria_hidden"] != "true" or node["display"] != "none"):
                    record["findings"].append({"kind": "unauthorized-role-control-visible", "detail": node})
        record["findings"] += control_findings(record["layout"], name, state, viewport, reachability)
        if not args.no_contrast:
            contrast = {"id": case_id, "page": name, "theme": theme, "viewport": size, "state": state, **page.evaluate(CONTRAST_JS)}
        if args.capture:
            target = output / f"{case_id}.png"
            page.screenshot(path=str(target), full_page=args.full_page, animations="disabled", caret="hide", timeout=20000)
            record["screenshot"] = target.name
        record["status"] = "captured" if args.capture else "smoke-checked"
    except Exception as error:
        record["status"] = "failed"
        record["reason"] = str(error)
        # Evidence is not omitted just because readiness or interaction failed.
        if args.capture:
            try:
                target = output / f"{case_id}--FAILED.png"
                page.screenshot(path=str(target), full_page=False, animations="disabled", timeout=7000)
                record["screenshot"] = target.name
            except Exception as screenshot_error:
                record["screenshot_error"] = str(screenshot_error)
    finally:
        record["events"] = events
        try:
            record["print_attempts"] = page.evaluate("window.__qaPrintAttempts||[]")
        except Exception:
            record["print_attempts"] = []
        context.close()
    for key in ("page_errors", "unhandled_api", "blocked_mutations", "http_errors"):
        if events[key]:
            record["findings"].append({"kind": key, "count": len(events[key])})
    if record["print_attempts"]:
        record["findings"].append({"kind": "print-attempt", "details": record["print_attempts"]})
    return record, contrast


def storage_regression(browser, base, pages, receipt_png, args):
    results=[]
    for name in pages:
        for mode in ("normal", "read-blocked", "write-blocked", "both-blocked"):
            for seed in ("light", "dark"):
                role="cashier" if name == "index.html" else "manager"
                context,page,events=create_context(browser,base,name,seed,VIEWPORTS["1366x768"],role,receipt_png,mode)
                row={"page":name,"mode":mode,"seed_theme":seed,"status":"pending","errors":[]}
                try:
                    page.goto(f"{base}/{name}",wait_until="load",timeout=20000)
                    page.wait_for_timeout(120)
                    button=page.locator(".q-theme-toggle")
                    if button.count()!=1:
                        raise AssertionError(f"Expected one theme toggle, found {button.count()}")
                    get_theme=lambda:page.evaluate("document.body.classList.contains('dark')?'dark':document.body.classList.contains('light')?'light':'missing'")
                    initial=get_theme()
                    # With all storage reads blocked, product default is light;
                    # OS preference is deliberately NOT substituted for storage.
                    expected="light" if mode in {"read-blocked","both-blocked"} else seed
                    row["initial_theme"]=initial
                    if initial!=expected:
                        row["errors"].append(f"Initial theme {initial!r}; expected {expected!r}")
                    observed=[]
                    for _ in range(2):
                        button.click(force=False)
                        observed.append({"theme":get_theme(),"title":button.get_attribute("title"),"label":button.get_attribute("aria-label")})
                    row["toggles"]=observed
                    expected_first="dark" if expected=="light" else "light"
                    if [o["theme"] for o in observed] != [expected_first,expected]:
                        row["errors"].append("Theme did not toggle twice despite blocked storage")
                    for item in observed:
                        expected_word="الفاتح" if item["theme"]=="dark" else "الداكن"
                        if expected_word not in (item["title"] or "") or item["label"] != item["title"]:
                            row["errors"].append("Theme toggle accessible name/title stale after toggle")
                    row["storage_access"]=page.evaluate("window.__qaStorage")
                    if not row["storage_access"]["reads"]:
                        row["errors"].append("No storage read was exercised")
                    if not row["storage_access"]["writes"]:
                        row["errors"].append("No storage write was exercised")
                    if mode=="normal":
                        button.click()
                        page.reload(wait_until="load")
                        page.wait_for_timeout(100)
                        if get_theme()!=expected_first:
                            row["errors"].append("Normal theme preference did not persist across reload")
                    row["page_errors"]=events["page_errors"]
                    if row["page_errors"]:
                        row["errors"].append("Page errors occurred during storage regression")
                    row["status"]="fail" if row["errors"] else "pass"
                except Exception as error:
                    row["status"]="fail"
                    row["errors"].append(str(error))
                    row["page_errors"]=events["page_errors"]
                finally:
                    context.close()
                results.append(row)
        print(f"storage: {name} ({sum(r['status']=='fail' for r in results if r['page']==name)}/8 failures)",flush=True)
    return results


def manifest_markdown(manifest, contrast_summary):
    lines=["# Phase 4 — orange design: reproducible UI QA", "", f"- Mode: **{manifest['mode']}**; fixture version: `{FIXTURE_VERSION}`.", "- Static stdlib HTTP server bound to 127.0.0.1 on a temporary port. No Flask/server import, Vault, live API, network writes, actual printing or production data.", "- POS: cashier by default; manager POS is a separate state. Other pages: manager. Viewport screenshots use DPR 1, Arabic locale, Asia/Damascus timezone, fixed fixture clock and reduced motion.", "- All local image requests are replaced by synthetic geometry. Printer-preview POST is fulfilled in memory with an explicitly synthetic test receipt; this does not validate server raster output or printer fidelity.", "- Rendered contrast audits are in [contrast-results.md](contrast-results.md) and [contrast-results.json](contrast-results.json). Storage cases are in [storage-regression.json](storage-regression.json).", "- Findings are evidence, not hidden/auto-corrected by the harness. A failed readiness case retains an evidence screenshot when possible. No screenshots are taken in smoke mode.", "", "## Summary", "", f"- Cases: {dict(Counter(r['status'] for r in manifest['cases']))}", f"- Cases with UI/runtime findings: {sum(bool(r.get('findings')) for r in manifest['cases'])}", f"- Storage: {dict(Counter(r['status'] for r in manifest['storage_regression']))}", f"- Contrast nodes: {contrast_summary}", "", "## Capture inventory", "", "| Page / state | Theme / viewport | Evidence | Errors / overflow / overlap / controls |", "|---|---|---|---|"]
    for r in manifest["cases"]:
        link=f"[{r['screenshot']}]({r['screenshot']})" if r.get("screenshot") else r["status"]
        detail=r.get("reason","").replace("\n"," ")
        if r.get("findings"):
            detail+=" "+", ".join(x["kind"] for x in r["findings"])
        lines.append(f"| `{r['page']}` / {r['state']} | {r['theme']} / {r['viewport']} | {link} | {detail.replace('|','/')} |")
    lines += ["", "## Reproduce", "", "```bash", "python3 tests/phase4_visual_qa.py --self-test", "python3 tests/phase4_visual_qa.py --smoke --output /tmp/phase4-smoke", "# Only after CSS-ready signal:", "python3 tests/phase4_visual_qa.py --capture", "```", "", "`--pages index.html,analytics.html`, `--themes light,dark`, `--viewports 390x844`, `--states default,payment`, `--skip-storage`, and `--chromium /absolute/path` are optional filters. Filtered pages are inventoried as skipped, not silently omitted. `--full-page` is optional; default evidence retains the exact requested viewport dimensions. Exit 1 denotes real QA findings, not necessarily a harness malfunction.", ""]
    return "\n".join(lines)


def contrast_markdown(audits, summary):
    lines=["# Rendered WCAG AA contrast audit", "", f"Aggregate node results: **{summary}**", "", "Normal text: **4.5:1**. Large text: **3:1** (at least 24 CSS px normal, or 18⅔ CSS px and weight ≥700). Actionable SVG fills/strokes: **3:1**. Inactive/disabled controls are explicitly exempt, not counted as passes. Transparent foreground/background colors are alpha-composited through computed ancestor backgrounds onto the browser canvas.", "", "The audit checks viewport-intersecting text ranges/control values/placeholders and actionable SVG icon shapes, using hit testing to exclude occluded text. Unsupported background images/gradients, filters, group opacity, blend modes or painted pseudo-elements are **manual-review**, never pass. It is not a complete WCAG certification and does not certify raster glyphs, generic control boundaries, hover/focus states or overlapping sibling paint.", "", "| Capture | Pass | Fail | Disabled exempt | Manual review |", "|---|---:|---:|---:|---:|"]
    for a in audits:
        s=a["summary"]
        lines.append(f"| `{a['id']}` | {s.get('pass',0)} | {s.get('fail',0)} | {s.get('exempt-disabled',0)} | {s.get('manual-review',0)} |")
    lines += ["", "## Failing samples", "", "All results, including passes/exemptions/manual-review reasons, are preserved in JSON.", ""]
    for a in audits:
        failures=[r for r in a["results"] if r["status"]=="fail"]
        if not failures:
            continue
        lines += [f"### {a['id']}", "", "| Element | Text/icon | Ratio | Required | Foreground / background |", "|---|---|---:|---:|---|"]
        for r in failures:
            text=r["text"].replace("|","/").replace("\n"," ")
            lines.append(f"| `{r['selector']}` | {text} | {r['ratio']:.3f} | {r['threshold']} | `{r['foreground']}` / `{r['background']}` |")
        lines.append("")
    return "\n".join(lines)+"\n"


def self_test(browser):
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(FixtureContractTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        return False
    page=browser.new_page(viewport={"width":800,"height":600})
    try:
        page.set_content('''<!doctype html><html><body style="margin:0;background:white;color:black"><div id="inherited" style="background:rgb(0,0,0)"><span id="white" style="color:white">Inherited background pass</span><span id="bad" style="color:#555">Low contrast fail</span></div><p id="large" style="color:#888;font-size:24px">Large text</p><p id="normal" style="color:#888;font-size:16px">Normal text</p><button id="disabled" disabled style="color:#aaa;background:white">Disabled exempt</button><div style="background:#000"><p id="alpha" style="background:rgba(255,255,255,.5);color:#000">Alpha composite</p></div><button aria-label="Synthetic icon" style="color:#aaa;background:white"><svg width="24" height="24" viewBox="0 0 24 24"><path id="icon" d="M2 12h20" fill="none" stroke="currentColor" stroke-width="2"/></svg></button><p id="gradient" style="background:linear-gradient(white,black)">Manual gradient</p><p id="hidden" hidden>Must not be audited</p><div style="position:absolute;left:9999px">Off viewport</div></body></html>''')
        audit=page.evaluate(CONTRAST_JS)
        by_id={r["selector"]:r for r in audit["results"]}
        assert by_id["#white"]["status"]=="pass",by_id
        assert by_id["#bad"]["status"]=="fail",by_id
        assert by_id["#large"]["threshold"]==3 and by_id["#large"]["status"]=="pass",by_id
        assert by_id["#normal"]["threshold"]==4.5 and by_id["#normal"]["status"]=="fail",by_id
        assert by_id["#disabled"]["status"]=="exempt-disabled",by_id
        assert by_id["#alpha"]["background"]=="rgba(128,128,128,1.000)",by_id
        assert by_id["#icon"]["status"]=="fail" and by_id["#icon"]["threshold"]==3,by_id
        assert by_id["#gradient"]["status"]=="manual-review",by_id
        assert "#hidden" not in by_id,by_id
        assert page.evaluate(LAYOUT_JS)["horizontal_overflow"] is True
        page.set_content('''<!doctype html><body style="background:white;color:black"><p id="modern" style="background:color(srgb 1 1 1 / .55)">Modern alpha</p><p id="equivalent" style="background:rgba(255,255,255,.55)">Equivalent alpha</p><p id="linear" style="background:color(srgb-linear 1 1 1)">Linear white</p><p id="unsupported" style="color:oklch(70% .1 120)">Manual color space</p></body>''')
        modern={r["selector"]:r for r in page.evaluate(CONTRAST_JS)["results"]}
        assert modern["#modern"]["background"]==modern["#equivalent"]["background"]=="rgba(255,255,255,1.000)",modern
        assert modern["#linear"]["ratio"]==21 and modern["#linear"]["status"]=="pass",modern
        assert modern["#unsupported"]["status"]=="manual-review",modern
        page.set_content('''<!doctype html><body><main style="width:100px;height:100px;overflow:hidden"><button id="fixed" style="position:fixed;right:0;top:0;background:black;color:white">Fixed rail control</button><span id="clipped" style="display:block;margin-left:200px">Clipped text</span></main></body>''')
        fixed={r["selector"]:r for r in page.evaluate(CONTRAST_JS)["results"]}
        assert fixed["#fixed"]["status"]=="pass" and "#clipped" not in fixed,fixed
        print("PASS: browser contrast unit tests (inherited backgrounds, alpha, modern/linear sRGB, unsupported spaces, large/normal, disabled exemption, SVG, gradient, hidden/clipped content, fixed rails, overflow)",flush=True)
        return True
    finally:
        page.close()


def parse_args():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    modes=p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--capture",action="store_true",help="Write full screenshot matrix (wait for CSS ready first)")
    modes.add_argument("--smoke",action="store_true",help="One light desktop populated check per selected page, no PNGs")
    modes.add_argument("--self-test",action="store_true",help="Fixture tests and browser audit unit tests, no app captures")
    p.add_argument("--output",type=Path,default=DEFAULT_OUTPUT)
    p.add_argument("--pages",help="Comma separated HTML filenames")
    p.add_argument("--themes",default="light,dark")
    p.add_argument("--viewports",default="1366x768,390x844")
    p.add_argument("--states",default="default,"+",".join(POS_STATES))
    p.add_argument("--skip-storage",action="store_true")
    p.add_argument("--no-contrast",action="store_true")
    p.add_argument("--full-page",action="store_true")
    p.add_argument("--chromium")
    args=p.parse_args()
    for value,valid in ((args.themes.split(','),{"light","dark"}),(args.viewports.split(','),set(VIEWPORTS)),(args.states.split(','),{"default",*POS_STATES})):
        if not set(value)<=valid:
            p.error(f"Invalid selection {value}; expected {sorted(valid)}")
    return args


def main():
    args=parse_args()
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            executable=chromium_path(pw,args.chromium)
            browser=pw.chromium.launch(executable_path=executable,headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--font-render-hinting=none"])
            try:
                if args.self_test:
                    return 0 if self_test(browser) else 2
                pages=sorted(p.name for p in APP.glob('*.html'))
                selected=set(args.pages.split(',')) if args.pages else set(pages)
                unknown=selected-set(pages)
                if unknown:
                    raise ValueError(f"Unknown HTML pages: {sorted(unknown)}")
                output=args.output.resolve()
                output.mkdir(parents=True,exist_ok=True)
                themes=["light"] if args.smoke else args.themes.split(',')
                sizes=["1366x768"] if args.smoke else args.viewports.split(',')
                states=["default"] if args.smoke else args.states.split(',')
                receipt_png=make_receipt_png(browser)
                manifest={"schema_version":1,"fixture_version":FIXTURE_VERSION,"mode":"smoke-no-screenshots" if args.smoke else "capture","started_utc":datetime.now(timezone.utc).isoformat(),"fixed_browser_clock":FIXED_ISO,"browser_version":browser.version,"chromium":executable,"all_app_pages":pages,"command":sys.argv,"screenshot_mode":"full-page" if args.full_page else "viewport","cases":[],"storage_regression":[],"safety":{"flask_started":False,"server_imported":False,"vault_accessed":False,"live_api_used":False,"mutations_allowed":False,"printing_allowed":False,"image_assets":"synthetic only; repository image requests replaced","printer_preview":"test-only synthetic PNG, not server/printer fidelity"}}
                audits=[]
                with static_server() as base:
                    for name in pages:
                        for theme in themes:
                            for size in sizes:
                                page_states=states if name=='index.html' else ["default"]
                                for state in page_states:
                                    if name not in selected or state=="cart-mobile" and VIEWPORTS[size]["width"]>1080:
                                        manifest["cases"].append({"page":name,"theme":theme,"viewport":size,"state":state,"status":"skipped","screenshot":None,"reason":"Excluded by --pages filter" if name not in selected else "Desktop uses a fixed cart panel; mobile drawer is not applicable"})
                                        continue
                                    print(f"{manifest['mode']}: {name} / {state} / {theme} / {size}",flush=True)
                                    record,audit=capture_case(browser,base,output,name,theme,size,state,receipt_png,args)
                                    manifest["cases"].append(record)
                                    if audit:
                                        audits.append(audit)
                                    # Incremental manifest survives an interrupted capture.
                                    write_json(output/'manifest.json',manifest)
                                    if record['status']=='failed':
                                        print('  READINESS/INTERACTION FAILED: '+record.get('reason','').splitlines()[0],flush=True)
                    if not args.skip_storage:
                        storage_pages=sorted(selected) if not args.smoke else [name for name in ('index.html','settings.html') if name in selected]
                        manifest['storage_regression']=storage_regression(browser,base,storage_pages,receipt_png,args)
                summary=dict(sum((Counter(a['summary']) for a in audits),Counter()))
                manifest['finished_utc']=datetime.now(timezone.utc).isoformat()
                manifest['contrast_summary']=summary
                manifest['summary']={"case_statuses":dict(Counter(r['status'] for r in manifest['cases'])),"cases_with_findings":sum(bool(r.get('findings')) for r in manifest['cases']),"storage_statuses":dict(Counter(r['status'] for r in manifest['storage_regression']))}
                write_json(output/'manifest.json',manifest)
                write_json(output/'contrast-results.json',{"schema_version":1,"summary":summary,"audits":audits})
                write_json(output/'storage-regression.json',manifest['storage_regression'])
                (output/'manifest.md').write_text(manifest_markdown(manifest,summary),encoding='utf-8')
                (output/'contrast-results.md').write_text(contrast_markdown(audits,summary),encoding='utf-8')
                print(json.dumps(manifest['summary'],ensure_ascii=False),flush=True)
                print('Artifacts: '+str(output),flush=True)
                bad=any(r['status']=='failed' or r.get('findings') for r in manifest['cases']) or any(r['status']=='fail' for r in manifest['storage_regression']) or summary.get('fail',0)>0
                return 1 if bad else 0
            finally:
                browser.close()
    except Exception as error:
        print(f"Harness error: {error}",file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
