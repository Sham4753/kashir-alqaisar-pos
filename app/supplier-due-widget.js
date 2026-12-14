(() => {
  const root = document.getElementById('supplierDueWidget');
  if (!root) return;

  const button = document.getElementById('supplierDueToggle');
  const panel = document.getElementById('supplierDuePanel');
  const badge = document.getElementById('supplierDueCount');
  const total = document.getElementById('supplierDueTotal');
  const list = document.getElementById('supplierDueList');
  let invoices = [];
  let refreshTimer;

  function closePanel() {
    document.body.classList.remove('supplier-due-open');
    button.setAttribute('aria-expanded', 'false');
    panel.setAttribute('aria-hidden', 'true');
  }

  function togglePanel() {
    const open = !document.body.classList.contains('supplier-due-open');
    if (open && document.body.classList.contains('cart-open')) {
      document.body.classList.remove('cart-open');
    }
    document.body.classList.toggle('supplier-due-open', open);
    button.setAttribute('aria-expanded', String(open));
    panel.setAttribute('aria-hidden', String(!open));
    if (open) {
      renderInvoices();
      button.focus();
    }
  }

  function renderInvoices() {
    list.replaceChildren();
    if (!invoices.length) {
      const empty = document.createElement('div');
      empty.className = 'supplier-due-empty';
      empty.textContent = 'لا توجد فواتير موردين مستحقة.';
      list.append(empty);
      return;
    }
    invoices.forEach(invoice => {
      const row = document.createElement('article');
      row.className = 'supplier-due-card';
      const name = document.createElement('strong');
      name.className = 'supplier-due-name';
      name.textContent = invoice.supplier_name || invoice.name || 'مورد';
      const detail = document.createElement('span');
      detail.className = 'supplier-due-detail';
      const parts = [];
      if (invoice.invoice_no) parts.push('فاتورة ' + invoice.invoice_no);
      if (invoice.purchase_date || invoice.date) parts.push(String(invoice.purchase_date || invoice.date).slice(0, 10));
      detail.textContent = parts.join(' · ') || 'فاتورة مستحقة';
      const amount = document.createElement('strong');
      amount.className = 'supplier-due-amount';
      amount.textContent = money(invoice.due_amount || 0);
      row.append(name, detail, amount);
      if (invoice.overdue) {
        const overdue = document.createElement('span');
        overdue.className = 'supplier-due-overdue';
        overdue.textContent = 'متأخرة';
        row.append(overdue);
      }
      list.append(row);
    });
  }

  async function refreshSupplierDueWidget() {
    if (state.user?.role !== 'manager') return;
    try {
      const data = await api('/api/suppliers/due-invoices');
      invoices = Array.isArray(data.invoices) ? data.invoices : [];
      const count = Number(data.count ?? invoices.length);
      badge.textContent = count > 99 ? '99+' : String(count);
      badge.classList.toggle('has-count', count > 0);
      badge.setAttribute('aria-label', count + ' فواتير موردين مستحقة');
      total.textContent = money(data.total || 0);
      if (document.body.classList.contains('supplier-due-open')) renderInvoices();
    } catch (_) {
      // Keep the last successful snapshot visible through temporary network errors.
    }
  }

  button.addEventListener('click', togglePanel);
  document.getElementById('supplierDueClose').addEventListener('click', () => {
    closePanel();
    button.focus();
  });
  document.addEventListener('pointerdown', event => {
    if (document.body.classList.contains('supplier-due-open') && !event.target.closest('#supplierDueWidget')) closePanel();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.body.classList.contains('supplier-due-open')) {
      closePanel();
      button.focus();
    }
  });
  window.addEventListener('caesar:identity-ready', () => {
    if (state.user?.role === 'manager') {
      refreshSupplierDueWidget();
      clearInterval(refreshTimer);
      refreshTimer = setInterval(refreshSupplierDueWidget, 30000);
    } else {
      clearInterval(refreshTimer);
      closePanel();
    }
  });
})();
