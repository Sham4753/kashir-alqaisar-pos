import fs from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const root = new URL('../app/', import.meta.url);
const source = fs.readFileSync(new URL('navigation.js', root), 'utf8');
const css = fs.readFileSync(new URL('navigation.css', root), 'utf8');
assert.match(css, /\.caesar-center-tabs/);
assert.match(css, /\.caesar-page-tabs/);

function attrsFrom(text) {
  const attrs = {};
  for (const match of text.matchAll(/([\w:-]+)(?:="([^"]*)")?/g)) attrs[match[1]] = match[2] ?? null;
  return attrs;
}

class FakeAnchor {
  constructor(raw) {
    this.attrs = attrsFrom(raw);
    this.className = this.attrs.class || '';
  }
  getAttribute(name) { return this.attrs[name] ?? null; }
}

class FakeHost {
  constructor() { this.hidden = false; this.listeners = {}; this.anchors = []; }
  set innerHTML(value) {
    this.html = value;
    this.anchors = [...value.matchAll(/<a\s+([^>]+)>/g)].map(match => new FakeAnchor(match[1]));
  }
  get innerHTML() { return this.html || ''; }
  setAttribute(name, value) { this.attrs = this.attrs || {}; this.attrs[name] = value; }
  querySelector(selector) {
    if (selector === '[data-caesar-more]') return null;
    return null;
  }
}

async function boot(pathname, hash, role) {
  const host = new FakeHost();
  const hashListeners = [];
  const location = { pathname, hash, href: `http://localhost${pathname}${hash}` };
  const document = {
    readyState: 'complete',
    body: { dataset: { role } },
    querySelectorAll: () => [host],
    getElementById: () => null,
    addEventListener: () => {},
  };
  const window = {
    location,
    caesarUser: null,
    addEventListener: (name, fn) => { if (name === 'hashchange') hashListeners.push(fn); },
  };
  const context = {
    window, document,
    URL, console,
    fetch: () => ({ ok: false }),
  };
  vm.runInNewContext(source, context, { filename: 'navigation.js' });
  await Promise.resolve();
  await Promise.resolve();
  return { host, location, hashListeners, navigation: window.CAESARNavigation };
}

function pageTabs(host) {
  return host.anchors.filter(anchor => anchor.getAttribute('class')?.includes('caesar-page-tab'));
}
function activeCenterTabs(host) {
  return host.anchors.filter(anchor => anchor.getAttribute('class')?.includes('caesar-center-tab is-active'));
}
function activePageTabs(host) {
  return pageTabs(host).filter(anchor => anchor.getAttribute('class')?.includes('is-active'));
}
function assertValidAnchors(host) {
  for (const anchor of host.anchors) {
    assert.equal(anchor.attrs[''], undefined, 'no anchor may contain an empty attribute name');
    assert.ok(anchor.getAttribute('href'), 'tab anchor must have href');
  }
}
function assertOneActive(host) {
  assert.equal(activeCenterTabs(host).length, 1);
  assert.equal(activePageTabs(host).length, 1);
}

// manager_ops.html without hash falls back to the first page of the same path.
{
  const state = await boot('/manager_ops.html', '', 'manager');
  assert.equal(activeCenterTabs(state.host)[0].getAttribute('data-center'), 'menu');
  assert.equal(activePageTabs(state.host)[0].getAttribute('href'), 'manager_ops.html');
  assertOneActive(state.host);
  assertValidAnchors(state.host);
}

// employees.html without hash belongs to the staff center and its first page.
{
  const state = await boot('/employees.html', '', 'manager');
  assert.equal(activeCenterTabs(state.host)[0].getAttribute('data-center'), 'staff');
  assert.equal(activePageTabs(state.host)[0].getAttribute('href'), 'employees.html');
  assertOneActive(state.host);
}

// The worker-advances hash selects accounts, not staff.
{
  const state = await boot('/employees.html', '#worker-advances', 'manager');
  assert.equal(activeCenterTabs(state.host)[0].getAttribute('data-center'), 'accounts');
  assert.equal(activePageTabs(state.host)[0].getAttribute('href'), 'employees.html#worker-advances');
  assertOneActive(state.host);
}

// hashchange redraws the same host and keeps exactly one active tab.
{
  const state = await boot('/employees.html', '', 'manager');
  assert.equal(activeCenterTabs(state.host)[0].getAttribute('data-center'), 'staff');
  state.location.hash = '#worker-advances';
  state.location.href = `http://localhost${state.location.pathname}${state.location.hash}`;
  assert.equal(state.hashListeners.length, 1);
  state.hashListeners[0]();
  assert.equal(activeCenterTabs(state.host)[0].getAttribute('data-center'), 'accounts');
  assert.equal(activePageTabs(state.host)[0].getAttribute('href'), 'employees.html#worker-advances');
  assertOneActive(state.host);
}

// Cashier and supervisor cannot see manager-only centers/pages; cashier still sees closing on shift.
for (const role of ['cashier', 'supervisor']) {
  const hidden = await boot('/employees.html', '', role);
  assert.equal(hidden.host.hidden, false);
  assert.deepEqual(activeCenterTabs(hidden.host).map(anchor => anchor.getAttribute('data-center')), ['closing']);
  const visibleCenters = hidden.host.anchors
    .filter(anchor => anchor.getAttribute('data-center'))
    .map(anchor => anchor.getAttribute('data-center'));
    assert.deepEqual([...new Set(visibleCenters)], role === 'cashier' ? ['closing', 'menu', 'customers'] : ['closing', 'accounts', 'menu', 'customers']);
  const operational = await boot('/shift.html', '', role);
  assert.equal(operational.host.hidden, false);
  assert.equal(activeCenterTabs(operational.host)[0].getAttribute('data-center'), 'closing');
  assertOneActive(operational.host);
  assertValidAnchors(operational.host);
}

for (const page of ['dashboard.html', 'shift.html', 'daily_guide.html', 'analytics.html', 'debts.html', 'expenses.html', 'raw_materials.html', 'employees.html', 'attendance.html', 'menu_manager.html', 'manager_ops.html']) {
  const html = fs.readFileSync(new URL(page, root), 'utf8');
  assert.match(html, /data-caesar-navigation/);
  assert.match(html, /navigation\.js/);
  assert.match(html, /navigation\.css/);
}
const posHtml = fs.readFileSync(new URL('index.html', root), 'utf8');
assert.doesNotMatch(posHtml, /data-caesar-navigation/);
assert.doesNotMatch(posHtml, /navigation\.css/);
console.log('navigation DOM contract: ok');
