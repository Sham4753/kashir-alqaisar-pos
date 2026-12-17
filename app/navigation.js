/* CAESAR POS — تنقل المراكز، واجهة فقط ولا يستبدل حماية الخادم. */
(function () {
  'use strict';

  const ROLE_ORDER = { waiter: 1, cashier: 2, supervisor: 3, manager: 4 };
  const centers = [
    {
      id: 'closing', label: 'الإغلاق والتقارير', pages: [
        { href: 'dashboard.html', label: 'لوحة المتابعة', roles: ['supervisor', 'manager'] },
        { href: 'shift.html', label: 'الوردية والتسليم والجرد', roles: ['cashier', 'supervisor', 'manager'] },
        { href: 'daily_guide.html', label: 'الدليل اليومي', roles: ['cashier', 'supervisor', 'manager'] },
        { href: 'analytics.html', label: 'التحليلات', roles: ['manager'] }
      ]
    },
    {
      id: 'accounts', label: 'الحسابات', pages: [
        { href: 'debts.html', label: 'ديون الزبائن', roles: ['supervisor', 'manager'] },
        { href: 'expenses.html', label: 'المصروفات', roles: ['manager'] },
        { href: 'raw_materials.html', label: 'الموردون والمشتريات', roles: ['supervisor', 'manager'] },
        { href: 'employees.html#worker-advances', label: 'سلف العمال', roles: ['manager'] }
      ]
    },
    {
      id: 'staff', label: 'الموظفون', pages: [
        { href: 'employees.html', label: 'الموظفون والسلف', roles: ['manager'] },
        { href: 'attendance.html', label: 'الحضور والانصراف', roles: ['manager'] }
      ]
    },
    {
      id: 'menu', label: 'المنيو والعروض', pages: [
        { href: 'menu_manager.html', label: 'إدارة المنيو', roles: ['manager'] },
        { href: 'manager_ops.html#offers', label: 'العروض والموديفاير', roles: ['manager'] },
        { href: 'manager_ops.html#gifts', label: 'بطاقات الهدية', roles: ['manager'] }
      ]
    }
  ];

  function roleAllowed(item, role) {
    if (!item.roles || !item.roles.length) return true;
    return item.roles.includes(role);
  }

  function currentPage() {
    const path = (window.location.pathname.split('/').pop() || 'index.html').toLowerCase();
    const hash = window.location.hash || '';
    return { path, hash };
  }

  function isCurrent(href) {
    const url = new URL(href, window.location.href);
    const current = currentPage();
    const path = (url.pathname.split('/').pop() || 'index.html').toLowerCase();
    if (path !== current.path) return false;
    return !url.hash || url.hash === current.hash;
  }

  function getRole() {
    const bodyRole = document.body && document.body.dataset.role;
    const user = window.caesarUser || window.currentUser || {};
    return String(bodyRole || user.role || 'cashier').toLowerCase();
  }

  function icon(label) {
    const first = label.trim().charAt(0);
    return '<span class="caesar-center-icon" aria-hidden="true">' + first + '</span>';
  }

  function render(host, role) {
    const visible = centers.map(center => ({
      ...center,
      pages: center.pages.filter(page => roleAllowed(page, role))
    })).filter(center => center.pages.length);
    if (!visible.length) { host.hidden = true; return; }

    const active = visible.find(center => center.pages.some(page => isCurrent(page.href))) || visible[0];
    host.className = 'caesar-center-navigation';
    host.setAttribute('aria-label', 'مراكز النظام');
    host.innerHTML = '<div class="caesar-center-tabs" role="tablist" aria-label="المراكز الأربعة">' +
      visible.map(center => '<a class="caesar-center-tab ' + (center.id === active.id ? 'is-active' : '') + '" href="' + center.pages[0].href + '" role="tab" aria-selected="' + (center.id === active.id) + '" data-center="' + center.id + '">' + icon(center.label) + '<span>' + center.label + '</span></a>').join('') +
      (window.location.pathname.endsWith('/index.html') || window.location.pathname === '/' ? '<button class="caesar-center-more" type="button" data-caesar-more aria-controls="sidebarNav">المزيد</button>' : '') +
      '</div><div class="caesar-page-tabs" role="navigation" aria-label="تبويبات المركز ' + active.label + '">' +
      active.pages.map(page => '<a class="caesar-page-tab ' + (isCurrent(page.href) ? 'is-active' : '') + '" href="' + page.href + '"' + (isCurrent(page.href) ? ' aria-current="page"' : '') + '" data-center-page="' + page.href + '">' + page.label + '</a>').join('') +
      '</div>';
    const more = host.querySelector('[data-caesar-more]');
    if (more) more.addEventListener('click', () => document.getElementById('menuToggle')?.click());
  }

  async function init() {
    const hosts = document.querySelectorAll('[data-caesar-navigation]');
    if (!hosts.length) return;
    let role = getRole();
    try {
      const response = await fetch('/api/auth/me', { credentials: 'same-origin', cache: 'no-store' });
      if (response.ok) {
        const user = await response.json();
        if (user && user.role) role = String(user.role).toLowerCase();
      }
    } catch (_) { /* الواجهة لا تمنع الصفحة عند تعذر فحص الجلسة */ }
    hosts.forEach(host => render(host, role));
  }

  window.CAESARNavigation = { centers, render, init };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
