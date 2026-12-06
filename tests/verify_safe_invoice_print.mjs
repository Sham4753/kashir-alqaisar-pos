import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const html = readFileSync('app/orders_list.html', 'utf8');
const source = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]).join('\n')
  .replace(/^\s*initializeOrdersPage\(\);\s*$/m, '');
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    value: '', textContent: '', hidden: false, disabled: false,
    addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} }
  });
  return elements.get(id);
}
let role = 'manager', authOk = true, authThrows = false, accepted = true;
let prints = 0, confirmations = 0, reportOk = true, reportError = '';
const classes = new Set(), requests = [];
const context = createContext({
  document: {
    getElementById: element,
    body: { classList: { add: c => classes.add(c), remove: c => classes.delete(c) } }
  },
  window: { print() { assert(classes.has('manager-invoice-print')); prints++; } },
  confirm(message) { assert.match(message, /A4/); assert.match(message, /الحرارية/); confirmations++; return accepted; },
  setTimeout() {}, console, Date,
  fetch: async (url, options) => {
    requests.push({ url, options });
    if (url === '/api/auth/me') {
      if (authThrows) throw Error('offline');
      return { ok: authOk, json: async () => ({ role }) };
    }
    assert.equal(url, '/api/printer/daily-report/print');
    return { ok: reportOk, json: async () => ({ ok: reportOk, error: reportError }) };
  }
});
runInContext(source, context);
function reset(localRole = 'manager') {
  requests.length = 0; prints = 0; confirmations = 0; accepted = true;
  role = 'manager'; authOk = true; authThrows = false; reportOk = true; reportError = '';
  element('dateFrom').value = ''; element('dateTo').value = '';
  element('dailySummaryPrintStatus').textContent = '';
  runInContext(`currentRole = ${JSON.stringify(localRole)}; lastFilteredOrders = [{id: 'TEST-1'}]; syncPrintPermissions();`, context);
}
for (const deniedRole of ['', 'cashier', 'supervisor', 'waiter']) {
  reset(deniedRole);
  assert.equal(element('invoiceListPrintButton').hidden, true);
  assert.equal(element('dailySummaryPrintButton').hidden, true);
  await context.printOrders(); await context.printDailySummary();
  assert.equal(prints, 0); assert.equal(confirmations, 0); assert.equal(requests.length, 0);
}
reset();
assert.equal(element('invoiceListPrintButton').hidden, false);
accepted = false;
await context.printOrders();
assert.equal(confirmations, 1); assert.equal(prints, 0);
accepted = true;
await context.printOrders();
assert.equal(prints, 1); assert.equal(classes.size, 0);
reset(); role = 'cashier';
await context.printOrders();
assert.equal(prints, 0); assert.equal(confirmations, 0);
assert.equal(element('invoiceListPrintButton').hidden, true);
reset(); authThrows = true;
await context.printOrders();
assert.equal(prints, 0); assert.equal(element('invoiceListPrintButton').hidden, true);
reset();
runInContext('lastFilteredOrders = [];', context);
await context.printOrders();
assert.equal(confirmations, 0); assert.equal(prints, 0);
for (const [from, to] of [['2026-12-01', '2026-12-01'], ['2026-12-01', ''], ['', '2026-12-01']]) {
  reset(); element('dateFrom').value = from; element('dateTo').value = to;
  await context.printDailySummary();
  const reportRequests = requests.filter(r => r.url.includes('/daily-report/'));
  assert.equal(reportRequests.length, 1);
  assert.deepEqual(JSON.parse(reportRequests[0].options.body), { date: '2026-12-01' });
  assert.equal(reportRequests[0].options.method, 'POST');
  assert.equal(prints, 0); assert.match(element('dailySummaryPrintStatus').textContent, /دون فواتير منفردة/);
}
reset();
await context.printDailySummary();
const today = new Date();
const localDay = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
assert.equal(JSON.parse(requests.find(r => r.url.includes('/daily-report/')).options.body).date, localDay);
reset(); element('dateFrom').value = '2026-12-01'; element('dateTo').value = '2026-12-02';
await context.printDailySummary();
assert.equal(requests.filter(r => r.url.includes('/daily-report/')).length, 0);
assert.match(element('dailySummaryPrintStatus').textContent, /اختر يومًا واحدًا/);
reset(); reportOk = false; reportError = 'الطابعة غير متصلة';
await context.printDailySummary();
assert.equal(element('dailySummaryPrintStatus').textContent, reportError);
assert.equal(element('dailySummaryPrintButton').disabled, false);
reset();
await Promise.all([context.printDailySummary(), context.printDailySummary()]);
assert.equal(requests.filter(r => r.url.includes('/daily-report/')).length, 1);
assert.equal(prints, 0);
console.log('Safe invoice printing: manager/authentication, confirmation, A4-only class, dates, failure and double-click checks passed.');
