/* CAESAR POS — تنقل المراكز، واجهة فقط ولا يستبدل حماية الخادم. */
(function () {
  'use strict';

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
    return { path, hash: window.location.hash || '' };
  }

  function pageUrl(href) {
    const url = new URL(href, window.location.href);
    return {
      path: (url.pathname.split('/').pop() || 'index.html').toLowerCase(),
      hash: url.hash || ''
    };
  }

  function samePage(page, current) {
    const target = pageUrl(page.href);
    return target.path === current.path && target.hash === current.hash;
  }

  function samePath(page, current) {
    return pageUrl(page.href).path === current.path;
  }

  function icon(label) {
    const first = label.trim().charAt(0);
    return '<span class="caesar-center-icon" aria-hidden="true">' + first + '</span>';
  }

  function activeCenter(visible, current) {
    const exact = visible.find(center => center.pages.some(page => samePage(page, current)));
    if (exact) return exact;
    if (!current.hash) {
      const pageWithoutHash = visible.find(center => center.pages.some(page => {
        const target = pageUrl(page.href);
        return target.path === current.path && !target.hash;
      }));
      if (pageWithoutHash) return pageWithoutHash;
    }
    return visible.find(center => center.pages.some(page => samePath(page, current))) || visible[0];
  }

  function activePage(page, index, center, current) {
    if (samePage(page, current)) return true;
    if (!current.hash) {
      const firstSamePath = center.pages.findIndex(item => samePath(item, current));
      return firstSamePath !== -1 && index === firstSamePath;
    }
    return false;
  }

  function getRole() {
    const bodyRole = document.body && document.body.dataset.role;
    const user = window.caesarUser || window.currentUser || {};
    return String(bodyRole || user.role || 'cashier').toLowerCase();
  }

  function render(host, role) {
    const visible = centers.map(center => ({
      ...center,
      pages: center.pages.filter(page => roleAllowed(page, role))
    })).filter(center => center.pages.length);
    if (!visible.length) { host.hidden = true; return; }

    const current = currentPage();
    const active = activeCenter(visible, current);
    host.hidden = false;
    host.className = 'caesar-center-navigation';
    host.setAttribute('aria-label', 'مراكز النظام');
    host.innerHTML = '<div class="caesar-center-tabs" role="tablist" aria-label="المراكز الأربعة">' +
      visible.map(center => '<a class="caesar-center-tab ' + (center.id === active.id ? 'is-active' : '') + '" href="' + center.pages[0].href + '" role="tab" aria-selected="' + (center.id === active.id) + '" data-center="' + center.id + '">' + icon(center.label) + '<span>' + center.label + '</span></a>').join('') +
      (window.location.pathname.endsWith('/index.html') || window.location.pathname === '/' ? '<button class="caesar-center-more" type="button" data-caesar-more aria-controls="sidebarNav">المزيد</button>' : '') +
      '</div><div class="caesar-page-tabs" role="navigation" aria-label="تبويبات المركز ' + active.label + '">' +
      active.pages.map((page, index) => '<a class="caesar-page-tab ' + (activePage(page, index, active, current) ? 'is-active' : '') + '" href="' + page.href + '"' + (activePage(page, index, active, current) ? ' aria-current="page"' : '') + ' data-center-page="' + page.href + '">' + page.label + '</a>').join('') +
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
    const redraw = () => hosts.forEach(host => render(host, role));
    redraw();
    window.addEventListener('hashchange', redraw);
  }

  window.CAESARNavigation = { centers, render, init, activeCenter, activePage };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
