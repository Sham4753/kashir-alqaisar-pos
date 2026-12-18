import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { runInNewContext } from 'node:vm';

const indexPath = resolve(process.cwd(), 'app', 'index.html');
const html = readFileSync(indexPath, 'utf8');
const posCssPath = resolve(process.cwd(), 'app', 'pos-modern.css');
const posCss = readFileSync(posCssPath, 'utf8');
const retryPath = resolve(process.cwd(), 'app', 'pos-retry.js');
const retryScript = readFileSync(retryPath, 'utf8');
const reprintPath = resolve(process.cwd(), 'app', 'pos-reprint.js');
const reprintScript = readFileSync(reprintPath, 'utf8');
const supplierDueWidgetPath = resolve(process.cwd(), 'app', 'supplier-due-widget.js');
const supplierDueWidgetScript = readFileSync(supplierDueWidgetPath, 'utf8');
const productImagesPath = resolve(process.cwd(), 'app', 'product-images.js');
const productImagesScript = readFileSync(productImagesPath, 'utf8');
const qrMenuPath = resolve(process.cwd(), 'app', 'qr_menu.html');
const qrMenu = readFileSync(qrMenuPath, 'utf8');
const currencyPath = resolve(process.cwd(), 'app', 'currency-manager.js');
const currencyScript = readFileSync(currencyPath, 'utf8');
const analyticsPath = resolve(process.cwd(), 'app', 'analytics.html');
const analytics = readFileSync(analyticsPath, 'utf8');
const shiftPath = resolve(process.cwd(), 'app', 'shift.html');
const shift = readFileSync(shiftPath, 'utf8');
const analyticsHtml = analytics;
const shiftHtml = shift;
const employeesHtml = readFileSync(resolve(process.cwd(), 'app', 'employees.html'), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/gi)];

function requireText(value, text, message) {
  if (!value.includes(text)) throw new Error(message || `النص أو المسار المطلوب غير موجود: ${text}`);
}

if (!scripts.length) throw new Error('لم يتم العثور على JavaScript لواجهة نقطة البيع');
if (html.includes('window.print') || html.includes('window.open')) {
  throw new Error('لا يجب أن تستدعي واجهة الإيصال نافذة أو مربع طباعة المتصفح');
}

// POS already owns its sidebar; the shared top navigation must remain on internal pages only.
if (html.includes('data-caesar-navigation') || html.includes('/navigation.css')) {
  throw new Error('شاشة البيع يجب ألا تحتوي شريط navigation العلوي المكرر');
}
for (const [name, content] of [['shift.html', shiftHtml], ['employees.html', employeesHtml]]) {
  for (const marker of ['data-caesar-navigation', '/navigation.css', '/navigation.js']) {
    requireText(content, marker, `صفحة ${name} يجب أن تبقي ${marker}`);
  }
}

// Cache-busted visual layers: POS reads colors only from the shared palette.
for (const stylesheet of ['design-system.css', 'palette-v3.css', 'pos-modern.css']) {
  requireText(html, `/${stylesheet}?v=20261125-pos-v1`, `ملف التنسيق ${stylesheet} أو إصداره غير موجود`);
}
if (/href=["'][^"']*theme\.css/.test(html)) {
  throw new Error('طبقة theme.css القديمة ما زالت محمّلة فوق شاشة POS');
}
if (/--q-(?:bg|surface|ink|brand|success|warning|danger)\s*:/.test(posCss)) {
  throw new Error('يجب أن تأتي tokens اللونية من palette-v3.css فقط');
}

// Responsive cashier workspace, drawer, single total, note, and unified icons.
for (const required of [
  'class="cashier-rail"',
  'data-role="cashier"',
  'id="deliveryOpenCount"',
  'id="categoryBar"',
  'id="mobileCartBar"',
  'id="openCartButton"',
  'aria-controls="orderPanel"',
  'id="cartScrim"',
  'id="closeCartButton"',
  'id="mobileCartTotal"',
  'id="mobileCartCount"',
  'id="paymentOverlay"',
  'id="paymentAdjustment"',
  'id="paymentTotal"',
  'id="cashReceived"',
  'id="paymentMethod"',
  'id="mixedPaymentFields"',
  'id="changeDue"',
  'id="customerName"',
  'id="customerPhone"',
  'id="pendingDeliveryList"',
  'id="pendingDeliveryToggle"',
  'id="pendingDeliveryCount"',
  'id="pendingDeliveryToggleCount"',
  'id="supplierDueWidget" data-role="manager"',
  'id="supplierDueToggle"',
  'id="supplierDueCount"',
  'id="supplierDueList"',
  '/supplier-due-widget.js?v=20261214-pr-i-widget',
  'window.dispatchEvent(new Event(\'caesar:identity-ready\'))',
  'id="managerApprovalFields"',
  'id="confirmPaymentButton"',
  'id="printState" aria-live="polite"',
  'id="cashierReprintButton"',
  'id="quickShamCashButton"',
  'id="reprintOrdersList"',
  'id="reprintSearch"',
  "noteToggle.innerHTML=svgIcon('note')",
  'function syncCartAccessibility()',
  'function svgIcon(name)',
  'aria-hidden="true"'
]) requireText(html, required);
for (const label of ['بيع', 'طلبات', 'مطبخ', 'طاولات', 'توصيل', 'وردية', 'قفل']) {
  requireText(html, label, `اختصار الكاشير ${label} غير موجود`);
}
if (html.split('id="total"').length - 1 !== 1 || html.includes('id="subtotal"')) {
  throw new Error('يجب عرض إجمالي واحد فقط في السلة');
}
if (!posCss.includes('height: 100dvh') || !posCss.includes('min-height: 0') || !posCss.includes('overflow: auto') || !posCss.includes('position: sticky')) {
  throw new Error('تخطيط لوحة الطلب والسلة والإجمالي الثابت غير مكتمل');
}
if (!posCss.includes('@media (max-width: 1080px)') ||
    !posCss.includes('body.caesar-page-index.cart-open .order-panel') ||
    !posCss.includes('body.caesar-page-index .mobile-cart-bar')) {
  throw new Error('الدرج السفلي أو الشريط الثابت للجوال والتابلت غير مكتمل');
}
if (!posCss.includes('width: 48px; height: 48px;') || !posCss.includes('min-height: 88px;')) {
  throw new Error('أهداف اللمس لبلاطات الأصناف يجب أن تكون 48px على الأقل');
}
if (/>(?:دليفري|ديليفري|التوصيل)</.test(html)) {
  throw new Error('تسمية التوصيل الظاهرة غير موحدة');
}

// Preserve order creation, currency formatting, roles, lock, and printer outcomes.
for (const route of [
  '/api/auth/me',
  '/api/auth/lock',
  '/api/auth/unlock',
  '/api/menu',
  '/api/restaurant/identity',
  '/api/settings/features',
  '/api/settings/cashier-rounding-limit',
  '/api/dashboard/counters',
  '/api/dashboard/daily',
  '/api/delivery/orders',
  '/api/delivery/orders/',
  '/api/printer/orders/',
  '/api/orders',
  '/api/held-orders'
]) requireText(html, route, `مسار API أساسي مفقود: ${route}`);
for (const source of [
  "payment:'نقدي'",
  "kitchen_release:'now'",
  'rounding_adjustment:adjustment',
  "payment:method",
  'cash_received:cashShareBase>0?cashReceived:0',
  "payload.cash_amount=Number(paymentEl.cashAmount.value||0)",
  'const walletDisplay=Number(paymentEl.shamCashAmount.value||0)',
  'payload.sham_cash_amount=0',
  'payload.sham_cash_amount_base=',
  'const displaySplitValid=',
  'const hasWalletTender=method===\'شام كاش\'||(method===\'مختلط\'&&Number(paymentEl.shamCashAmount.value||0)>0)',
  'if(hasWalletTender)payload.sham_cash_reference=',
  'id="shamCashReference"',
  'id="shamCashAmount"',
  "type:'ديليفري'",
  "payment_status==='pending_delivery'",
  "state.settlingOrder",
  "openDeliverySettlement(order)",
  "createPendingDelivery()",
  'function updatePaymentPreview(clearError=true)',
  "function openPayment(paymentMethod='نقدي')",
  "openPayment('شام كاش')",
  'paymentEl.method.value=paymentMethod',
  'paymentMoney(total)',
  'updatePaymentPreview(false)',
  "paymentEl.approval.hidden=!needsManager",
  'state.cashierRoundingLimit',
  "api('/api/settings/cashier-rounding-limit')",
  "event.stopImmediatePropagation()",
  'paymentEl.overlay.addEventListener(\'keydown\'',
  'event.stopImmediatePropagation(); closePayment();',
  'payload.manager_approval={username:',
  'product_id:item.id',
  'note:item.note||',
  "api('/api/auth/lock'",
  "api('/api/auth/unlock'",
  "node.hidden=!allowed",
  "state.currency=identity.currency",
  "currency:'SYP'",
  "printed.status",
  "displayPrintState('تمت الطباعة الصامتة: '+message",
  "تعذر التحقق من حالة الطباعة",
  "راجع حالة الطابعة"
]) requireText(html, source, `سلوك تجاري أو عملة أو طباعة مفقود: ${source}`);
if (html.includes("if(method==='شام كاش')payload.sham_cash_amount=")) {
  throw new Error('الدفع الكامل بشام كاش يجب أن يطابق إجمالي الخادم دون تحويل عكسي من عملة العرض');
}
for (const source of [
  'id="pendingDeliveryPanel"',
  'aria-controls="pendingDeliveryPanel"',
  'data-role="pos-operations"',
  "requirement==='pos-operations'?['cashier','supervisor','manager'].includes(role)",
  "event.key==='Escape'",
  "event.target.closest('#pendingDeliveryDropdown')",
  "textContent='طباعة'",
  "textContent='تسوية'",
  "order.daily_no||order.display_no||order.id",
  "result.print?.receipt",
  "['cashier','supervisor','manager'].includes(state.user?.role)",
  'state.settlingOrder?\'تأكيد التسوية\':\'تأكيد الدفع\'',
  "result.print?.kitchen",
  'فاتورة الزبون: ',
  'تذكرة المطبخ: '
]) requireText(html, source, `واجهة التوصيل المعلقة أو الطباعة غير مكتملة: ${source}`);
for (const source of [
  "state.user?.role !== 'manager'",
  "api('/api/suppliers/due-invoices')",
  "invoice.supplier_name || invoice.name || 'مورد'",
  "invoice.overdue",
  "event.key === 'Escape'",
  "textContent = 'متأخرة'",
  "setInterval(refreshSupplierDueWidget, 30000)"
]) requireText(supplierDueWidgetScript, source, `تذكير مستحقات الموردين غير مكتمل: ${source}`);
requireText(supplierDueWidgetScript, '/api/suppliers/due-invoices', 'مسار API لفواتير الموردين المستحقة غير موجود');
for (const selector of ['.supplier-due-toggle', '.supplier-due-badge', '.supplier-due-panel', '.supplier-due-open .supplier-due-panel', '.supplier-due-card']) {
  requireText(posCss, selector, `تنسيق قائمة المستحقات مفقود: ${selector}`);
}
for (const [source, content] of [
  ['id="pendingDeliveryReportBody"', analyticsHtml],
  ['data.pending_delivery_orders || []', analyticsHtml],
  ['id="pendingDeliveryShiftRows"', shiftHtml],
  ['current.pending_delivery_orders||[]', shiftHtml],
  ['مستبعدة من مبيعات الفترة والصندوق', analyticsHtml],
  ['مستبعدة من مبيعات الوردية والنقد', shiftHtml]
]) requireText(content, source, `قائمة المعلّق المنفصلة مفقودة: ${source}`);
for (const [source, content] of [
  ['id="totalShamCash"', analyticsHtml],
  ['${formatPrice(row.sham_cash)}', analyticsHtml],
  ["summary.sham_cash_sales || 0", analyticsHtml],
  ['current.sham_cash', shiftHtml],
  ['<option value="شام كاش">', html]
]) requireText(content, source, `عرض قناة شام كاش مفقود: ${source}`);
if ((analyticsHtml.match(/\['شام كاش', d\.total_sham_cash \|\| 0\]/g) || []).length !== 1) {
  throw new Error('يجب أن يظهر صف شام كاش مرة واحدة فقط في تصدير التحليلات');
}
for (const css of ['.payment-overlay.show', '.payment-adjustment-field', '.payment-change-row', '.manager-approval-fields', '.payment-confirm:disabled', '.payment-actions { position: sticky;', 'max-height: calc(100dvh - 16px)']) {
  requireText(posCss, css, `تنسيق نافذة التحصيل مفقود: ${css}`);
}
if (!html.includes("data-type=\"ديليفري\"") || !html.includes("order.type==='ديليفري'?'توصيل'")) {
  throw new Error('يجب أن تظل قيمة النوع الداخلية المتوافقة مع الخادم محفوظة مع تسمية محلية موحدة');
}
for (const counterId of ['counterOrders', 'counterReady', 'counterSales']) {
  requireText(html, `id="${counterId}"`, `عداد نقطة البيع ${counterId} غير موجود`);
}
if (!html.includes('/pos-retry.js') || !retryScript.includes('/api/printer/orders/')) {
  throw new Error('تدفق إعادة محاولة الإيصال غير مرتبط بالواجهة');
}
if (!html.includes('/pos-reprint.js') ||
    !reprintScript.includes("scope: 'today', limit: String(pageSize)") ||
    !reprintScript.includes("offset: String(offset), include_voided: '1'") ||
    !reprintScript.includes('Boolean(result.has_more)') ||
    !reprintScript.includes("badge.textContent = 'ملغاة'") ||
    !reprintScript.includes('action.disabled = isVoided') ||
    !reprintScript.includes("JSON.stringify({ type: kind })") ||
    !reprintScript.includes('/api/printer/orders/')) {
  throw new Error('الترقيم الكامل للفواتير أو منع إعادة طباعة الملغاة غير مكتمل');
}
if ((html.match(/class="action-main"/g) || []).length !== 1 || html.includes('class="action-secondary"')) {
  throw new Error('يجب أن تحتوي شاشة الكاشير على زر إجراء أساسي واحد دون أزرار دفع مكررة');
}

requireText(analytics, 'id="printDailyItems80" onclick="printDailyItems80Report()"', 'زر تقرير آخر النهار غير مربوط بمعالج التقرير المختصر');
requireText(analytics, "fetch('/api/printer/daily-report/print'", 'زر التحليلات لا يستدعي مسار طباعة التقرير المختصر');
requireText(analytics, 'id="dailyItemsTotals"', 'معاينة الملخص المالي النهائي غير موجودة');
requireText(analytics, 'id="printClosingCount80" onclick="printClosingCount80Report()"', 'زر طباعة الجرد المستقل غير موجود');
requireText(analytics, "fetch('/api/printer/closing-count/print'", 'زر الجرد لا يستدعي مسار الطباعة المستقل');
requireText(analytics, 'id="closingCountPreview"', 'معاينة الجرد المستقل غير موجودة');
const dailyPreview = analytics.split('id="dailyItemsPreview"')[1]?.split('</section>')[0] || '';
if (!dailyPreview || dailyPreview.includes('<table') || dailyPreview.includes('سعر الوحدة')) {
  throw new Error('يجب أن تكون معاينة التقرير سطور أصناف وملخصًا بلا جدول أسعار');
}
for (const label of ['المبيع', 'المشتريات', 'الرواتب', 'مصاريف أخرى', 'الصافي']) {
  requireText(analytics, `['${label}'`, `سطر ${label} غير موجود في ملخص التحليلات`);
}
if ((analytics.match(/\/api\/printer\/daily-report\/print/g) || []).length !== 1 ||
    analytics.includes('window.print') || analytics.includes('printReport()')) {
  throw new Error('يجب ألا توفر التحليلات طباعة عامة أو مسارًا بديلًا يطبع قائمة الفواتير');
}
requireText(shift, 'id="printDailyReportButton"', 'زر تقرير آخر النهار غير موجود في صفحة الوردية');
requireText(shift, "$('printDailyReportButton').hidden=me.role!=='manager'", 'زر تقرير الوردية يجب أن يظهر للمدير فقط');
requireText(shift, "if(me?.role!=='manager')return", 'معالج تقرير الوردية لا يتحقق من دور المدير');
requireText(shift, "json('/api/printer/daily-report/print'", 'زر الوردية لا يستدعي مسار طباعة التقرير المختصر');
requireText(shift, 'id="printClosingCountButton"', 'زر طباعة الجرد المستقل غير موجود في صفحة الوردية');
requireText(shift, 'id="reportDate" type="date"', 'اختيار تاريخ تقارير الوردية غير موجود');
requireText(shift, 'id="reportDateToday"', 'اختصار اليوم لتقارير الوردية غير موجود');
requireText(shift, 'id="reportDateYesterday"', 'اختصار أمس لتقارير الوردية غير موجود');
requireText(shift, "json('/api/business-date')", 'تاريخ التقرير الافتراضي لا يأتي من تاريخ العمل لدى الخادم');
requireText(shift, "button.hidden=!response.ok||user.role!=='manager'", 'زر الجرد في الوردية يجب أن يظهر للمدير فقط');
requireText(shift, "json('/api/printer/closing-count/print'", 'زر الجرد في الوردية لا يستدعي مسار الطباعة الجديد');
if ((shift.match(/\/api\/printer\/daily-report\/print/g) || []).length !== 1 || shift.includes('window.print')) {
  throw new Error('صفحة الوردية يجب أن تستخدم مسار التقرير المختصر دون طباعة عامة');
}
if ((analytics.match(/\/api\/printer\/closing-count\/print/g) || []).length !== 1 ||
    (shift.match(/\/api\/printer\/closing-count\/print/g) || []).length !== 1) {
  throw new Error('يجب أن تستدعي كل واجهة مسار طباعة الجرد المستقل مرة واحدة');
}

for (const [, script] of scripts) new Function(script);
new Function(retryScript);
new Function(supplierDueWidgetScript);
new Function(productImagesScript);
for (const [, script] of qrMenu.matchAll(/<script>([\s\S]*?)<\/script>/gi)) new Function(script);
for (const [, script] of shift.matchAll(/<script>([\s\S]*?)<\/script>/gi)) new Function(script);
new Function(reprintScript);
class FakeElement {
  constructor(tagName = 'div') {
    this.tagName = tagName;
    this.children = [];
    this.childNodes = this.children;
    this.listeners = {};
    this.dataset = {};
    this.className = '';
    this.textContent = '';
    this.value = '';
    this.disabled = false;
    this.hidden = false;
    this.attributes = {};
    this.classList = {
      add: (name) => { if (!this.className.split(/\s+/).includes(name)) this.className = `${this.className} ${name}`.trim(); },
      remove: (name) => { this.className = this.className.split(/\s+/).filter((part) => part !== name).join(' '); },
      toggle: (name, force) => {
        const enabled = force === undefined ? !this.className.split(/\s+/).includes(name) : Boolean(force);
        if (enabled) this.classList.add(name); else this.classList.remove(name);
        return enabled;
      }
    };
  }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children.splice(0, this.children.length, ...nodes); }
  setAttribute(name, value) { this.attributes[name] = value; }
  focus() {}
}

const reprintElements = Object.fromEntries(
  ['cashierReprintButton', 'reprintOverlay', 'reprintCloseButton', 'reprintSearch', 'reprintOrdersList', 'reprintStatus']
    .map((id) => [id, new FakeElement()])
);
const paginationRequests = [];
const pages = [
  { offset: 0, has_more: true, orders: [{ id: 'LIVE-1', display_no: '41', total: 10 }] },
  { offset: 1, has_more: false, orders: [{ id: 'VOID-1', display_no: '42', total: 5, voided: true }] }
];
const reprintContext = {
  document: {
    getElementById: (id) => reprintElements[id],
    createElement: (tagName) => new FakeElement(tagName),
    addEventListener() {}
  },
  URLSearchParams,
  fetch: async (url) => {
    paginationRequests.push(String(url));
    const parsed = new URL(String(url), 'http://pos.test');
    const offset = Number(parsed.searchParams.get('offset'));
    const result = pages[offset === 0 ? 0 : 1];
    return { ok: true, json: async () => result };
  }
};
runInNewContext(reprintScript, reprintContext);
reprintElements.cashierReprintButton.listeners.click();
await new Promise((resolve) => setTimeout(resolve, 10));
if (paginationRequests.length !== 2 ||
    !paginationRequests[0].includes('include_voided=1') ||
    !paginationRequests[0].includes('offset=0') ||
    !paginationRequests[1].includes('offset=1')) {
  throw new Error('قائمة إعادة الطباعة لم تجلب جميع الصفحات بما فيها الفواتير الملغاة');
}
const renderedVoidRow = reprintElements.reprintOrdersList.children.find((row) => row.className.includes('is-voided'));
const badgeRow = renderedVoidRow && renderedVoidRow.children[0].children.find((node) => node.className === 'reprint-order-badges');
if (!renderedVoidRow || !badgeRow || !badgeRow.children.some((node) => node.textContent === 'ملغاة')) {
  throw new Error('الفاتورة الملغاة لا تحمل شارة واضحة في قائمة إعادة الطباعة');
}
const voidButtons = renderedVoidRow.children[1].children;
if (voidButtons.length !== 2 || voidButtons.some((button) => !button.disabled)) {
  throw new Error('أزرار إعادة طباعة الفاتورة الملغاة غير معطلة');
}
reprintElements.reprintOrdersList.listeners.click({ target: { closest: () => voidButtons[0] } });
if (paginationRequests.length !== 2) throw new Error('حاولت الواجهة إرسال طلب طباعة لفاتورة ملغاة');

for (const page of [analyticsHtml, shiftHtml]) {
  for (const [, script] of page.matchAll(/<script>([\s\S]*?)<\/script>/gi)) new Function(script);
}

if (!currencyScript.includes('if (el.textContent !== targetSymbol)') ||
    !currencyScript.includes('if (el.textContent !== labels[config.currency])')) {
  throw new Error('مراقب العملة يجب ألا يعيد إنشاء تغييرات DOM عندما لا تتغير قيمة الرمز أو التسمية');
}

const currencyContext = {
  window: { dispatchEvent() {} },
  document: {
    addEventListener() {},
    documentElement: { dataset: {} },
    querySelectorAll: () => [],
    createTreeWalker: () => ({ nextNode: () => null }),
    body: {}
  },
  NodeFilter: { SHOW_TEXT: 4, FILTER_REJECT: 2, FILTER_ACCEPT: 1 },
  localStorage: { setItem() {} },
  CustomEvent: class CustomEvent {},
  fetch: async () => ({ ok: true, json: async () => ({ ok: true, currency: 'USD', usd_rate: 15000, eur_rate: 17000 }) })
};
runInNewContext(currencyScript, currencyContext);
await currencyContext.window.CAESARCurrency.set('USD', { usd_rate: 15000, eur_rate: 17000 });
const converted = currencyContext.window.CAESARCurrency.money(150000);
if (!converted.includes('$') || !converted.includes('١٠')) {
  throw new Error(`تحويل العملة في لوحة المدير غير صحيح: ${converted}`);
}

console.log('الواجهة سليمة؛ التخطيط المتجاوب والقفل والطباعة ومسارات API وتحويل العملة تحققت.');
