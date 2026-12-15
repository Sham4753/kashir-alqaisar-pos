(function () {
  'use strict';
  const defaults = {
    F1: { label: 'جرد الوردية', href: 'shift.html#cashier-inventory', roles: ['manager', 'supervisor', 'cashier'] },
    F2: { label: 'إدخال مواد', href: 'raw_materials.html', roles: ['manager', 'supervisor'] },
    F3: { label: 'سلف عمال', href: 'employees.html#worker-advances', roles: ['manager', 'supervisor'] },
    F4: { label: 'فواتير الموردين المستحقة', href: '#supplierDueToggle', roles: ['manager'] },
    F6: { label: 'طلبات معلقة', href: '#pendingDeliveryToggle', roles: ['manager', 'supervisor', 'cashier'] },
    F7: { label: 'ديون الزبائن', href: 'debts.html#customers', roles: ['manager', 'supervisor', 'cashier'] },
    F8: { label: 'شام كاش', href: '#quickShamCashButton', roles: ['manager', 'supervisor', 'cashier'] },
    F9: { label: 'تقرير آخر النهار', href: 'shift.html#printDailyReportButton', roles: ['manager'] }
  };
  const storageKey = 'caesar.keyboardShortcuts.v1';
  // F5, F11 and F12 are intentionally reserved and never intercepted.
  const editable = target => {
    if (!target) return false;
    const tag = (target.tagName || '').toLowerCase();
    return ['input', 'textarea', 'select'].includes(tag) || target.isContentEditable || !!target.closest?.('[contenteditable=""], [contenteditable="true"], [contenteditable="plaintext-only"]') || target.getAttribute?.('role') === 'textbox';
  };
  const read = () => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || '{}');
      return Object.fromEntries(Object.entries(defaults).map(([key, base]) => [key, {
        ...base, href: typeof saved[key]?.href === 'string' ? saved[key].href : base.href
      }]));
    } catch (_) { return { ...defaults }; }
  };
  const role = () => window.caesarUser?.role || document.body.dataset.role || null;
  const locked = () => !!(document.querySelector('#lockScreen.visible, #lockScreen[aria-hidden="false"]') || document.body.classList.contains('screen-locked'));
  const notify = message => {
    if (typeof window.toast === 'function') window.toast(message, 'error');
    else {
      const node = document.querySelector('[role="status"]') || document.querySelector('#status');
      if (node) { node.textContent = message; node.classList.add('error'); setTimeout(() => node.classList.remove('error'), 2200); }
    }
  };
  function navigate(key) {
    const item = read()[key] || defaults[key];
    if (!item || locked()) return;
    if (!role() || !item.roles.includes(role())) { notify('لا تملك صلاحية هذا الاختصار.'); return; }
    if (item.href.startsWith('#')) {
      const target = document.getElementById(item.href.slice(1));
      if (target) { target.click(); return; }
    }
    const destination = new URL(item.href, window.location.href);
    const current = new URL(window.location.href);
    if (destination.pathname === current.pathname && destination.hash) {
      const target = document.getElementById(decodeURIComponent(destination.hash.slice(1)));
      if (target) { target.click(); target.scrollIntoView?.({ block: 'center' }); return; }
    }
    const event = new CustomEvent('caesar:shortcut-navigate', { detail: { key, href: item.href, url: destination.href }, cancelable: true });
    window.dispatchEvent(event);
    if (!event.defaultPrevented) window.location.href = item.href;
  }
  function render(container) {
    if (!container) return;
    container.replaceChildren();
    Object.entries(read()).forEach(([key, item]) => {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'shortcut-link'; button.dataset.shortcutKey = key;
      button.textContent = `${key} — ${item.label}`; button.title = `${item.label} (${key})`;
      button.addEventListener('click', () => navigate(key)); container.append(button);
    });
  }
  function init() {
    const container = document.querySelector('[data-shortcuts-list]');
    render(container);
    document.addEventListener('keydown', event => {
      if (editable(event.target) || event.ctrlKey || event.altKey || event.metaKey) return;
      const key = event.key.toUpperCase();
      if (!['F1', 'F2', 'F3', 'F4', 'F6', 'F7', 'F8', 'F9'].includes(key)) return;
      event.preventDefault();
      navigate(key);
    }, { capture: true });
    window.CAESARKeyboardShortcuts = {
      defaults, read,
      save(config) { localStorage.setItem(storageKey, JSON.stringify(config)); render(container); },
      render: () => render(container)
    };
    window.dispatchEvent(new Event('caesar:shortcuts-ready'));
  }
  let started = false;
  function startWhenAuthenticated() {
    if (started || !role()) return;
    started = true;
    init();
  }
  window.addEventListener('caesar:identity-ready', startWhenAuthenticated);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startWhenAuthenticated, { once: true });
  else startWhenAuthenticated();
  if (!role() && !/(^|\/)index\.html$/.test(window.location.pathname)) {
    fetch('/api/auth/me', { credentials: 'same-origin' }).then(response => response.ok ? response.json() : null)
      .then(identity => { if (identity?.role) { window.caesarUser = identity; startWhenAuthenticated(); } })
      .catch(() => {});
  }
}());
