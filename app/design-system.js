/* CAESAR Al-CAESAR · Offline UI behavior */
(() => {
  const page = (location.pathname.split('/').pop() || 'welcome.html').replace(/\.html$/i, '').replace(/[^a-z0-9_-]/gi, '') || 'welcome';
  const body = document.body;
  const key = 'caesar-ui-theme';
  let savedTheme = 'light';
  try { savedTheme = localStorage.getItem(key) || 'light'; } catch (_) { /* Storage may be blocked in WebView/private mode. */ }
  // يبدأ النظام بالهوية الفاتحة المناسبة لشاشات المطاعم، مع احترام التفضيل المحفوظ.
  const prefersDark = savedTheme === 'dark';

  window.caesarPrepareImage = async function caesarPrepareImage(file, options = {}) {
    const maxDimension = Number(options.maxDimension || 640);
    const maxBytes = Number(options.maxBytes || 180 * 1024);
    const outputType = options.lossless ? 'image/png' : 'image/webp';
    if (!file || !String(file.type || '').startsWith('image/')) throw new Error('اختر ملف صورة صالحًا');
    const source = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('تعذر قراءة الصورة'));
      reader.readAsDataURL(file);
    });
    const image = await new Promise((resolve, reject) => {
      const element = new Image();
      element.onload = () => resolve(element);
      element.onerror = () => reject(new Error('تعذر فتح الصورة'));
      element.src = source;
    });
    let limit = maxDimension;
    let best = null;
    for (let pass = 0; pass < 5; pass += 1) {
      const scale = Math.min(1, limit / Math.max(image.width, image.height));
      const width = Math.max(1, Math.round(image.width * scale));
      const height = Math.max(1, Math.round(image.height * scale));
      const canvas = document.createElement('canvas');
      canvas.width = width; canvas.height = height;
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0, width, height);
      const qualities = options.lossless ? [undefined] : [0.84, 0.72, 0.6];
      for (const quality of qualities) {
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, outputType, quality));
        if (!blob) continue;
        if (!best || blob.size < best.blob.size) best = { blob, width, height };
        if (blob.size <= maxBytes) {
          const dataUrl = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result || ''));
            reader.onerror = () => reject(new Error('تعذر تجهيز الصورة'));
            reader.readAsDataURL(blob);
          });
          return { dataUrl, bytes: blob.size, width, height };
        }
      }
      limit = Math.max(160, Math.round(limit * 0.78));
    }
    if (!best || best.blob.size > maxBytes) throw new Error('تعذر ضغط الصورة إلى الحجم المناسب؛ اختر صورة أصغر');
    const dataUrl = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('تعذر تجهيز الصورة'));
      reader.readAsDataURL(best.blob);
    });
    return { dataUrl, bytes: best.blob.size, width: best.width, height: best.height };
  };

  body.classList.remove('light', 'dark');
  body.classList.add('caesar-ui', `caesar-page-${page}`, prefersDark ? 'dark' : 'light');

  const updateButton = (button) => {
    const dark = body.classList.contains('dark');
    button.innerHTML = window.CAESARIcons.svg(dark ? 'sun' : 'moon');
    button.setAttribute('aria-pressed', String(dark));
    button.title = dark ? 'تفعيل الوضع الفاتح' : 'تفعيل الوضع الداكن';
    button.setAttribute('aria-label', button.title);
  };

  const themeButton = document.createElement('button');
  themeButton.type = 'button';
  themeButton.className = 'q-theme-toggle';
  updateButton(themeButton);
  themeButton.addEventListener('click', () => {
    const dark = body.classList.toggle('dark');
    body.classList.toggle('light', !dark);
    try { localStorage.setItem(key, dark ? 'dark' : 'light'); } catch (_) { /* Theme still works without persistence. */ }
    updateButton(themeButton);
  });

  const syncChannel = 'BroadcastChannel' in window ? new BroadcastChannel('caesar-menu-sync') : null;
  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const response = await nativeFetch(...args);
    const request = args[0] instanceof Request ? args[0] : new Request(String(args[0] || ''), args[1]);
    const path = new URL(request.url, window.location.href).pathname;
    const changesData = ['/api/category', '/api/product', '/api/settings/restaurant', '/api/settings/currency'];
    if (response.ok && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method) && changesData.some((prefix) => path.startsWith(prefix))) {
      syncChannel?.postMessage({ type: 'menu-or-settings-changed', at: Date.now() });
    }
    return response;
  };

  document.addEventListener('DOMContentLoaded', () => {
    if (!document.querySelector('.q-theme-toggle')) document.body.appendChild(themeButton);
    prepareNavigationIcons();
    applyLineIcons();
    cleanNativeOptionIcons();
    cleanResidualInterfacePictographs();
    watchDynamicIcons();
    loadRestaurantIdentity();
    enforceNavigationPrivileges();
  });

  const iconMap = window.CAESARIcons.paths;

  function prepareNavigationIcons() {
    const types = {index: 'sale', orders_list: 'receipt', kitchen: 'kitchen', tables: 'table', delivery: 'delivery', shift: 'shift', analytics: 'chart', dashboard: 'chart', settings: 'settings', printer_settings: 'printer', menu_manager: 'box', raw_materials: 'box', employees: 'users', attendance: 'shift', customers: 'users', debts: 'cash', manager_ops: 'shield', daily_guide: 'receipt', waiting_screen: 'shift', mobile: 'sale', qr_menu: 'all'};
    const nav = document.querySelector('.q-appbar');
    if (nav) body.classList.add('q-has-appbar');
    document.querySelectorAll('.q-appbar a, .sidebar .nav a').forEach((link) => {
      const target = (link.getAttribute('href') || '').split('#')[0].split('?')[0].split('/').pop().replace(/\.html$/, '');
      const type = types[target] || 'sale';
      const existing = link.querySelector('svg');
      if (existing) { existing.innerHTML = iconMap[type]; existing.setAttribute('aria-hidden', 'true'); }
      else link.insertBefore(buildIcon(type), link.firstChild);
      if (!link.getAttribute('aria-label')) link.setAttribute('aria-label', link.textContent.trim());
      if (!link.title) link.title = link.textContent.trim();
    });
    document.querySelectorAll('.q-appbar-brand-mark').forEach((mark) => {
      if (!mark.querySelector('svg, img')) { mark.textContent = ''; mark.appendChild(buildIcon('sale')); }
    });
  }

  function iconType(text) {
    const label = String(text || '').replace(/\s+/g, ' ').trim();
    if (/حذف|مسح|إعادة ضبط|خروج/.test(label)) return 'delete';
    if (/رجوع|تراجع|إلغاء/.test(label)) return 'back';
    if (/طابعة|طباعة|إيصال/.test(label)) return 'printer';
    if (/درج|نقد|دفع|بطاقة/.test(label)) return 'cash';
    if (/مطبخ/.test(label)) return 'kitchen';
    if (/طاولة|صالة/.test(label)) return 'table';
    if (/سفري|ديليفري|طلب|بيع|فاتورة/.test(label)) return 'receipt';
    if (/قسم|أقسام|مفضلة/.test(label)) return 'box';
    if (/مخزون|مواد خام|منيو|صنف|منتج/.test(label)) return 'box';
    if (/تقارير|مالية|مصروف|دين|جرد/.test(label)) return 'chart';
    if (/موافقة|اعتماد|حساسة|حماية/.test(label)) return 'shield';
    if (/سجل|تدقيق/.test(label)) return 'receipt';
    if (/موظف|مستخدم|وردية|دوام|دعم/.test(label)) return 'users';
    if (/معلومات المطعم|إعداد|نسخ احتياطي|USB|ربط|QR|دليل الإغلاق|تحديث النظام/.test(label)) return 'settings';
    if (/قفل/.test(label)) return 'lock';
    if (/بحث|باركود/.test(label)) return 'search';
    if (/حفظ|تأكيد|إضافة|إنشاء|تصدير|استيراد|تحميل/.test(label)) return 'download';
    return '';
  }

  function buildIcon(type) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('class', 'q-line-icon');
    svg.innerHTML = iconMap[type] || iconMap.sale;
    return svg;
  }

  function pictographIconType(text) {
    const value = String(text || '').toLowerCase();
    if (/طباعة|printer|receipt/.test(value)) return 'printer';
    if (/عرض|عين|eye|preview/.test(value)) return 'eye';
    if (/تحديث|إعادة|refresh|retry/.test(value)) return 'refresh';
    if (/إضافة|plus|add/.test(value)) return 'plus';
    if (/تنزيل|تحميل|download|excel|pdf/.test(value)) return 'download';
    if (/إعداد|ضبط|settings|printer settings/.test(value)) return 'settings';
    if (/قفل|lock|password/.test(value)) return 'lock';
    if (/نقد|بطاقة|cash|card|payment/.test(value)) return 'cash';
    return '';
  }

  function applyLineIcons() {
    document.querySelectorAll('.menu-group summary').forEach((summary) => {
      if (summary.dataset.qLineIconApplied === 'true') return;
      const type = iconType(summary.textContent);
      if (!type) return;
      summary.insertBefore(buildIcon(type), summary.firstChild);
      summary.dataset.qLineIconApplied = 'true';
    });
    document.querySelectorAll('button, a, h1, h2, h3').forEach((element) => {
      if (element.dataset.qLineIconApplied === 'true' || element.querySelector('svg')) return;
      const firstText = Array.from(element.childNodes).find((node) => node.nodeType === Node.TEXT_NODE && /^\s*[\p{Extended_Pictographic}]/u.test(node.textContent || ''));
      const type = iconType(element.textContent) || pictographIconType(firstText?.textContent);
      if (!type) return;
      if (!firstText && !/^(H1|H2|H3)$/.test(element.tagName)) return;
      if (firstText) firstText.textContent = (firstText.textContent || '').replace(/^\s*[\p{Extended_Pictographic}\uFE0F\u200D\s]+/u, '');
      element.insertBefore(buildIcon(type), element.firstChild);
      element.dataset.qLineIconApplied = 'true';
    });
  }

  function cleanNativeOptionIcons(root = document) {
    root.querySelectorAll?.('option').forEach((option) => {
      if (option.dataset.qPictographCleaned === 'true') return;
      option.textContent = String(option.textContent || '')
        .replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, '')
        .replace(/\s{2,}/g, ' ')
        .trim();
      option.dataset.qPictographCleaned = 'true';
    });
  }

  function cleanResidualInterfacePictographs(root = document) {
    root.querySelectorAll?.('button, a, h1, h2, h3, .toast, #toast').forEach((element) => {
      if (element.querySelector('svg') || element.querySelector('img')) return;
      const value = String(element.textContent || '');
      if (!/[\p{Extended_Pictographic}]/u.test(value)) return;
      element.childNodes.forEach((node) => {
        if (node.nodeType !== Node.TEXT_NODE) return;
        node.textContent = String(node.textContent || '').replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, '').replace(/\s{2,}/g, ' ');
      });
    });
  }

  function watchDynamicIcons() {
    const observer = new MutationObserver((changes) => {
      changes.forEach((change) => {
        change.addedNodes.forEach((node) => {
          if (node.nodeType !== Node.ELEMENT_NODE) return;
          cleanNativeOptionIcons(node);
          cleanResidualInterfacePictographs(node);
          if (node.matches?.('option')) cleanNativeOptionIcons(node.parentElement || document);
        });
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  async function loadRestaurantIdentity() {
    try {
      const response = await fetch('/api/restaurant/identity', { cache: 'no-store' });
      if (!response.ok) return;
      const identity = await response.json();
      const name = String(identity.name || '').trim();
      const logo = String(identity.brand_logo_data || '');
      if (name) {
        document.querySelectorAll('.q-appbar-brand').forEach((brand) => {
          const label = brand.querySelector('.q-brand-name') || brand.lastElementChild;
          if (label && label !== brand.querySelector('.q-appbar-brand-mark')) label.textContent = name;
        });
        document.querySelectorAll('[data-restaurant-name]').forEach((node) => { node.textContent = name; });
        document.title = document.title.replace('كاشير قيصر', name);
      }
      if (!logo.startsWith('data:image/')) return;
      document.querySelectorAll('.q-appbar-brand-mark, .brand-mark, .mark, [data-restaurant-logo]').forEach((mark) => {
        if (mark.dataset.restaurantLogoApplied === 'true') return;
        mark.textContent = '';
        const image = document.createElement('img');
        image.src = logo; image.alt = name ? `شعار ${name}` : 'شعار المطعم';
        mark.appendChild(image);
        mark.classList.add('has-restaurant-logo');
        mark.dataset.restaurantLogoApplied = 'true';
      });
    } catch (_) {
      // تبقى علامة النظام الافتراضية ظاهرة عند تعذر تحميل الهوية، كي لا تتعطل أي شاشة.
    }
  }

  async function enforceNavigationPrivileges() {
    const managerOnlyPages = new Set([
      'settings.html', 'printer_settings.html', 'menu_manager.html', 'employees.html',
      'raw_materials.html', 'analytics.html', 'manager_ops.html', 'expenses.html'
    ]);
    try {
      const response = await fetch('/api/auth/me', { cache: 'no-store' });
      if (!response.ok) return;
      const currentUser = await response.json();
      if (currentUser.role === 'manager') return;
      document.querySelectorAll('a[href]').forEach((link) => {
        const pageName = (link.getAttribute('href') || '').split('?')[0].split('/').pop();
        if (!managerOnlyPages.has(pageName)) return;
        link.hidden = true;
        link.setAttribute('aria-hidden', 'true');
        link.setAttribute('tabindex', '-1');
      });
    } catch (_) {
      // يبقى الخادم هو الحاجز النهائي عندما يتعذر التحقق من الدور في الواجهة.
    }
  }
})();

// قائمة يمنى بديلة (نسخ/قص/لصق/تحديد الكل): مع إطفاء DevTools (debug=False في
// caesar_desktop.py) تختفي قائمة الفأرة اليمنى الأصلية من WebView2، فهما
// مرتبطتان معاً في هذا الإصدار من pywebview. هذه القائمة الخفيفة تعوّض ذلك
// بالكامل بجافاسكريبت عادي، وتعمل على أي حقل/نص بكل شاشات التطبيق دون الحاجة
// لأي إذن نظام إضافي. اختصارات الكيبورد (Ctrl+C/V/A/X) تبقى تعمل بشكل طبيعي
// دائماً وبشكل مستقل تماماً عن هذه القائمة.
(function () {
  var menu = null;
  function closeMenu() { if (menu) { menu.remove(); menu = null; } }
  function addItem(label, handler) {
    var btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'ctx-menu-item'; btn.textContent = label;
    btn.addEventListener('mousedown', function (e) { e.preventDefault(); e.stopPropagation(); handler(); closeMenu(); });
    menu.appendChild(btn);
    return btn;
  }
  document.addEventListener('click', closeMenu);
  document.addEventListener('scroll', closeMenu, true);
  document.addEventListener('contextmenu', function (e) {
    e.preventDefault();
    closeMenu();
    var el = e.target;
    var isField = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') && !el.disabled;
    var isEditableText = isField || el.isContentEditable;
    menu = document.createElement('div');
    menu.className = 'ctx-menu';
    if (isEditableText) {
      addItem('قص  /  Cut', function () { try { document.execCommand('cut'); } catch (_) { } });
      addItem('نسخ  /  Copy', function () { try { document.execCommand('copy'); } catch (_) { } });
      addItem('لصق  /  Paste', function () {
        el.focus();
        if (navigator.clipboard && navigator.clipboard.readText) {
          navigator.clipboard.readText().then(function (text) {
            if (!text) return;
            if (typeof el.setRangeText === 'function' && el.selectionStart != null) {
              el.setRangeText(text, el.selectionStart, el.selectionEnd, 'end');
            } else { el.value = text; }
            el.dispatchEvent(new Event('input', { bubbles: true }));
          }).catch(function () { try { document.execCommand('paste'); } catch (_) { } });
        } else { try { document.execCommand('paste'); } catch (_) { } }
      });
      addItem('تحديد الكل  /  Select All', function () {
        el.focus();
        if (typeof el.select === 'function') { el.select(); }
        else { try { document.execCommand('selectAll'); } catch (_) { } }
      });
    } else {
      addItem('نسخ  /  Copy', function () { try { document.execCommand('copy'); } catch (_) { } });
      addItem('تحديد الكل  /  Select All', function () {
        var range = document.createRange();
        range.selectNodeContents(document.body);
        var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
      });
    }
    document.body.appendChild(menu);
    var maxX = window.innerWidth - menu.offsetWidth - 8, maxY = window.innerHeight - menu.offsetHeight - 8;
    menu.style.left = Math.max(4, Math.min(e.clientX, maxX)) + 'px';
    menu.style.top = Math.max(4, Math.min(e.clientY, maxY)) + 'px';
  }, true);
})();
