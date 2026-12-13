(function () {
  'use strict';
  const defaults = {
    F1: { label: 'جرد', href: 'shift.html', roles: ['manager', 'supervisor', 'cashier'] },
    F2: { label: 'إدخال مواد', href: 'raw_materials.html', roles: ['manager', 'supervisor'] },
    F3: { label: 'سلف عمال', href: 'expenses.html#worker-advances', roles: ['manager', 'supervisor'] },
    F4: { label: 'فواتير مستحقة', href: 'debts.html', roles: ['manager', 'supervisor', 'cashier'] },
    F6: { label: 'طلبات معلقة', href: 'orders_list.html#pending', roles: ['manager', 'supervisor', 'cashier'] },
    F7: { label: 'ديون الزبائن', href: 'debts.html#customers', roles: ['manager', 'supervisor', 'cashier'] },
    F8: { label: 'شام كاش', href: '#quickShamCashButton', roles: ['manager', 'supervisor', 'cashier'] },
    F9: { label: 'تقرير آخر النهار', href: 'shift.html', roles: ['manager', 'supervisor'] }
  };
  const storageKey = 'caesar.keyboardShortcuts.v1';
  const read = () => { try { return {...defaults, ...(JSON.parse(localStorage.getItem(storageKey) || '{}'))}; } catch (_) { return {...defaults}; } };
  const isTyping = (target) => { const tag = (target?.tagName || '').toLowerCase(); return tag === 'input' || tag === 'textarea' || tag === 'select' || target?.isContentEditable; };
  const role = () => window.caesarUser?.role || document.body.dataset.role || 'cashier';
  const locked = () => document.querySelector('#lockScreen.visible, #lockScreen[aria-hidden="false"]') || document.body.classList.contains('screen-locked');
  const notify = (message) => { if (typeof window.toast === 'function') window.toast(message, 'error'); else { const node = document.querySelector('[role="status"]') || document.querySelector('#status'); if (node) { node.textContent = message; node.classList.add('error'); setTimeout(() => node.classList.remove('error'), 2200); } } };
  function navigate(key) {
    const item = read()[key] || defaults[key];
    if (!item) return;
    if (locked()) return;
    if (!item.roles.includes(role())) { notify('لا تملك صلاحية هذا الاختصار.'); return; }
    if (key === 'F8' && item.href === '#quickShamCashButton') {
      const button = document.getElementById('quickShamCashButton');
      if (!button || button.disabled) { notify('أضف أصنافاً إلى السلة أولاً.'); return; }
      button.click(); return;
    }
    window.location.href = item.href;
  }
  function render(container) {
    if (!container) return;
    container.replaceChildren();
    Object.entries(read()).filter(([key]) => /^F[1-9]$/.test(key) && key !== 'F5').forEach(([key, item]) => {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'shortcut-link'; button.dataset.shortcutKey = key; button.textContent = `${key} — ${item.label}`; button.title = `${item.label} (${key})`; button.addEventListener('click', () => navigate(key)); container.append(button);
    });
  }
  function init() {
    const container = document.querySelector('[data-shortcuts-list]'); render(container);
    document.addEventListener('keydown', (event) => {
      if (isTyping(event.target) || event.ctrlKey || event.altKey || event.metaKey) return;
      const key = event.key.toUpperCase();
      if (!['F1','F2','F3','F4','F6','F7','F8','F9'].includes(key)) return;
      event.preventDefault();
      navigate(key);
    }, { capture: true });
    window.CAESARKeyboardShortcuts = { defaults, read, save(config) { localStorage.setItem(storageKey, JSON.stringify(config)); render(container); } };
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}());
