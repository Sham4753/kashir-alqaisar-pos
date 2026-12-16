import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { JSDOM, VirtualConsole } from 'jsdom';

const script = await readFile(new URL('../app/keyboard-shortcuts.js', import.meta.url), 'utf8');
const errors = new VirtualConsole();
const dom = new JSDOM(`<!doctype html><html><body>
  <div id="status" role="status"></div>
  <button id="supplierDueToggle"></button><button id="pendingDeliveryToggle"></button>
  <button id="quickShamCashButton"></button>
  <div id="supplierDuePanel" hidden></div><div id="pendingDeliveryPanel" hidden></div>
  <div id="lockScreen"></div><input id="typing"><textarea id="notes"></textarea><select id="choice"><option>x</option></select>
  <div id="editable" contenteditable="true"></div>
</body></html>`, {
  url: 'http://localhost/index.html', runScripts: 'outside-only', virtualConsole: errors
});
const { window } = dom;
const { document } = window;
window.caesarUser = { role: 'manager' };
const supplier = document.getElementById('supplierDueToggle');
const pending = document.getElementById('pendingDeliveryToggle');
let supplierOpened = 0;
let pendingOpened = 0;
let shamCashOpened = 0;
supplier.addEventListener('click', () => { supplierOpened += 1; document.getElementById('supplierDuePanel').hidden = false; });
pending.addEventListener('click', () => { pendingOpened += 1; document.getElementById('pendingDeliveryPanel').hidden = false; });
document.getElementById('quickShamCashButton').addEventListener('click', () => { shamCashOpened += 1; });
const navigations = [];
window.addEventListener('caesar:shortcut-navigate', event => { navigations.push({ key: event.detail.key, href: event.detail.href }); event.preventDefault(); });
window.eval(script);
window.dispatchEvent(new window.Event('caesar:identity-ready'));
assert.ok(window.CAESARKeyboardShortcuts, 'keyboard controls initialize only after identity is available');
window.CAESARKeyboardShortcuts.render();
assert.equal(document.querySelector('.ops-shortcuts'), null, 'the visible shortcut toolbar is removed from the POS');
assert.equal(document.querySelector('[data-shortcuts-list]'), null, 'no shortcut-list container is required');
assert.equal(document.querySelectorAll('.shortcut-link, [data-shortcut-key]').length, 0, 'no visible shortcut buttons are rendered');

function press(key, target = document.body) {
  const event = new window.KeyboardEvent('keydown', { key, bubbles: true, cancelable: true });
  target.dispatchEvent(event);
  return event;
}
const expected = {
  F1: 'shift.html#cashier-inventory',
  F2: 'raw_materials.html',
  F3: 'employees.html#worker-advances',
  F7: 'debts.html#customers',
  F9: 'shift.html#printDailyReportButton'
};
for (const [key, href] of Object.entries(expected)) {
  const before = navigations.length;
  const event = press(key);
  assert.equal(event.defaultPrevented, true, `${key} is consumed`);
  assert.deepEqual(navigations.at(-1), { key, href }, `${key} routes to ${href}`);
  assert.equal(navigations.length, before + 1);
}
press('F4');
assert.equal(supplierOpened, 1, 'F4 clicks the real supplier due widget toggle');
assert.equal(document.getElementById('supplierDuePanel').hidden, false);
press('F6');
assert.equal(pendingOpened, 1, 'F6 clicks the real pending delivery toggle');
assert.equal(document.getElementById('pendingDeliveryPanel').hidden, false);
press('F8');
assert.equal(shamCashOpened, 1, 'F8 invokes the real quick payment button');

for (const field of ['typing', 'notes', 'choice', 'editable']) {
  const before = navigations.length;
  const event = press('F1', document.getElementById(field));
  assert.equal(event.defaultPrevented, false, `F1 does not steal focus from ${field}`);
  assert.equal(navigations.length, before, `no navigation while editing ${field}`);
}

const beforeLocked = navigations.length;
document.getElementById('lockScreen').classList.add('visible');
press('F1');
assert.equal(navigations.length, beforeLocked, 'locked POS does not navigate');
document.getElementById('lockScreen').classList.remove('visible');

window.caesarUser = { role: 'cashier' };
window.localStorage.setItem('caesar.keyboardShortcuts.v1', JSON.stringify({ F3: { href: 'employees.html#worker-advances', roles: ['manager', 'supervisor', 'cashier'] } }));
const beforeDenied = navigations.length;
press('F3');
assert.equal(navigations.length, beforeDenied, 'cashier cannot invoke supervisor-only worker advances');
assert.match(document.getElementById('status').textContent, /صلاحية/);
const beforeManagerOnly = supplierOpened;
press('F4');
assert.equal(supplierOpened, beforeManagerOnly, 'cashier cannot open the manager-only supplier due widget');

const reserved = press('F5');
assert.equal(reserved.defaultPrevented, false, 'reserved F5 is not intercepted');
console.log('Keyboard-only shortcut behavior: all checks passed; no visible shortcut buttons');
dom.window.close();

const unauthenticated = new JSDOM('<!doctype html><body></body>', { url: 'http://localhost/index.html', runScripts: 'outside-only' });
unauthenticated.window.eval(script);
unauthenticated.window.document.dispatchEvent(new unauthenticated.window.Event('DOMContentLoaded'));
const unverifiedKey = new unauthenticated.window.KeyboardEvent('keydown', { key: 'F1', bubbles: true, cancelable: true });
unauthenticated.window.document.body.dispatchEvent(unverifiedKey);
assert.equal(unverifiedKey.defaultPrevented, false, 'shortcuts remain inactive until a session identity exists');
assert.equal(unauthenticated.window.CAESARKeyboardShortcuts, undefined);
unauthenticated.window.caesarUser = { role: 'cashier' };
unauthenticated.window.dispatchEvent(new unauthenticated.window.Event('caesar:identity-ready'));
assert.ok(unauthenticated.window.CAESARKeyboardShortcuts, 'identity-ready activates the shortcut layer');
unauthenticated.window.close();
