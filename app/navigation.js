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
        { href: 'employees.html#worker-advances', label: 'سلف العمال', roles: ['manager'] }
      ]
    },
    {
      id: 'staff', label: 'الموظفون والحضور', pages: [
        { href: 'employees.html', label: 'الموظفون والسلف', roles: ['manager'] },
        { href: 'attendance.html', label: 'الحضور والانصراف', roles: ['manager'] }
      ]
    },
    {
      id: 'menu', label: 'المنيو والمخزون', pages: [
        { href: 'menu_manager.html', label: 'إدارة المنيو', roles: ['manager'] },
        { href: 'manager_ops.html', label: 'مركز المدير', roles: ['manager'] },
        { href: 'manager_ops.html#offers', label: 'العروض والموديفاير', roles: ['manager'] },
        { href: 'manager_ops.html#gifts', label: 'بطاقات الهدية', roles: ['manager'] },
        { href: 'raw_materials.html', label: 'المواد الأولية والمشتريات', roles: ['supervisor', 'manager'] },
        { href: 'inventory_center.html', label: 'الجرد', roles: ['manager'] },
        { href: 'qr_menu.html', label: 'القائمة الرقمية', roles: ['cashier', 'supervisor', 'manager'] },
        { href: 'mobile.html', label: 'بوابة الجوال', roles: ['cashier', 'supervisor', 'manager'] },
        { href: 'settings.html', label: 'الإعدادات العامة', roles: ['manager'] },
        { href: 'settings.html#printing', label: 'إعدادات الطابعة', roles: ['manager'] }
      ]
    },
    {
      id: 'customers', label: 'العملاء', pages: [
        { href: 'customers.html', label: 'العملاء والولاء', roles: ['cashier', 'supervisor', 'manager'] }
      ]
    }
  ];

  function roleAllowed(item, role) {
    if (!item.roles || !item.roles.length) return true;
    return item.roles.includes(role);
  }

  function visibleCenters(role) {
    return centers.map(center => ({
      ...center,
      pages: center.pages.filter(page => roleAllowed(page, role))
    })).filter(center => center.pages.length);
  }

  function currentPage() {
    const path = (window.location.pathname.split('/').pop() || 'index.html').toLowerCase();
    return { path, hash: window.location.hash || '' };
  }

  function pageUrl(href) {
    const url = new URL(href, window.location.href);
    return { path: (url.pathname.split('/').pop() || 'index.html').toLowerCase(), hash: url.hash || '' };
  }

  function samePage(page, current) {
    const target = pageUrl(page.href);
    return target.path === current.path && target.hash === current.hash;
  }

  function samePath(page, current) { return pageUrl(page.href).path === current.path; }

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

  function renderManagementMenu(host, role) {
    if (!host) return false;
    const toggle = document.getElementById('managementMenuToggle');
    const visible = visibleCenters(role);
    host.replaceChildren();
    if (!visible.length) {
      host.hidden = true;
      if (toggle) { toggle.hidden = true; toggle.setAttribute('aria-expanded', 'false'); }
      return false;
    }
    const current = currentPage();
    const active = activeCenter(visible, current);
    const fragment = document.createDocumentFragment();
    visible.forEach(center => {
      const group = document.createElement('section');
      group.className = 'management-menu-group';
      group.setAttribute('aria-labelledby', 'management-menu-' + center.id);
      const title = document.createElement('h3');
      title.id = 'management-menu-' + center.id;
      title.textContent = center.label;
      group.append(title);
      center.pages.forEach((page, index) => {
        const link = document.createElement('a');
        link.href = '/' + page.href;
        link.textContent = page.label;
        if (activePage(page, index, center, current)) {
          link.className = 'is-active';
          link.setAttribute('aria-current', 'page');
        }
        group.append(link);
      });
      fragment.append(group);
    });
    host.append(fragment);
    host.hidden = true;
    if (toggle) { toggle.hidden = false; toggle.setAttribute('aria-expanded', 'false'); }
    return true;
  }

  function render(host, role) {
    const visible = visibleCenters(role);
    if (!visible.length) { host.hidden = true; return; }
    const current = currentPage();
    const active = activeCenter(visible, current);
    host.hidden = false;
    host.className = 'caesar-center-navigation';
    host.setAttribute('aria-label', 'مراكز النظام');
    host.innerHTML = '<div class="caesar-center-tabs" role="tablist" aria-label="مراكز النظام">' +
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
    const managementHost = document.querySelector ? document.querySelector('[data-management-menu]') : null;
    if (!hosts.length && !managementHost) return;
    let role = getRole();
    try {
      const response = await fetch('/api/auth/me', { credentials: 'same-origin', cache: 'no-store' });
      if (response.ok) {
        const user = await response.json();
        if (user && user.role) role = String(user.role).toLowerCase();
      }
    } catch (_) { /* الواجهة لا تمنع الصفحة عند تعذر فحص الجلسة */ }
    const redraw = () => {
      hosts.forEach(host => render(host, role));
      renderManagementMenu(managementHost, role);
      if (document.dispatchEvent && typeof CustomEvent === 'function') {
        document.dispatchEvent(new CustomEvent('caesar:navigation-ready', { detail: { role } }));
      }
    };
    redraw();
    if (managementHost && !managementHost.dataset.bound) {
      const toggle = document.getElementById('managementMenuToggle');
      const close = () => {
        managementHost.hidden = true;
        toggle?.setAttribute('aria-expanded', 'false');
      };
      toggle?.addEventListener('click', () => {
        const open = managementHost.hidden;
        managementHost.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
        if (open) managementHost.querySelector('a')?.focus();
      });
      document.addEventListener('click', event => {
        if (!event.target.closest('#managementMenu, #managementMenuToggle')) close();
      });
      document.addEventListener('keydown', event => {
        if (event.altKey && event.key.toLowerCase() === 'm' && !event.ctrlKey && !event.metaKey) {
          const active = document.activeElement;
          if (active && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName)) return;
          event.preventDefault();
          toggle?.click();
        }
        if (event.key === 'Escape' && !managementHost.hidden) { close(); toggle?.focus(); }
      });
      managementHost.addEventListener('click', event => {
        if (event.target.closest('a[href]')) close();
      });
      managementHost.dataset.bound = 'true';
    }
    window.addEventListener('hashchange', redraw);
    window.addEventListener('caesar:identity-ready', event => {
      role = String(event.detail?.role || window.caesarUser?.role || role).toLowerCase();
      redraw();
    });
  }

  window.CAESARNavigation = { centers, render, renderManagementMenu, init, activeCenter, activePage, visibleCenters };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
