# Phase 4 — orange design: reproducible UI QA

- Mode: **capture**; fixture version: `phase4-synthetic-v1`.
- Static stdlib HTTP server bound to 127.0.0.1 on a temporary port. No Flask/server import, Vault, live API, network writes, actual printing or production data.
- POS: cashier by default; manager POS is a separate state. Other pages: manager. Viewport screenshots use DPR 1, Arabic locale, Asia/Damascus timezone, fixed fixture clock and reduced motion.
- All local image requests are replaced by synthetic geometry. Printer-preview POST is fulfilled in memory with an explicitly synthetic test receipt; this does not validate server raster output or printer fidelity.
- Rendered contrast audits are in [contrast-results.md](contrast-results.md) and [contrast-results.json](contrast-results.json). Storage cases are in [storage-regression.json](storage-regression.json).
- Findings are evidence, not hidden/auto-corrected by the harness. A failed readiness case retains an evidence screenshot when possible. No screenshots are taken in smoke mode.

## Summary

- Cases: {'captured': 126, 'skipped': 2}
- Cases with UI/runtime findings: 4
- Storage: {'pass': 188, 'fail': 12}
- Contrast nodes: {'pass': 3817, 'manual-review': 272, 'exempt-disabled': 12}

## Capture inventory

| Page / state | Theme / viewport | Evidence | Errors / overflow / overlap / controls |
|---|---|---|---|
| `analytics.html` / default | light / 1366x768 | [analytics--default--light--1366x768.png](analytics--default--light--1366x768.png) |  |
| `analytics.html` / default | light / 390x844 | [analytics--default--light--390x844.png](analytics--default--light--390x844.png) |  |
| `analytics.html` / default | dark / 1366x768 | [analytics--default--dark--1366x768.png](analytics--default--dark--1366x768.png) |  |
| `analytics.html` / default | dark / 390x844 | [analytics--default--dark--390x844.png](analytics--default--dark--390x844.png) |  |
| `attendance.html` / default | light / 1366x768 | [attendance--default--light--1366x768.png](attendance--default--light--1366x768.png) |  |
| `attendance.html` / default | light / 390x844 | [attendance--default--light--390x844.png](attendance--default--light--390x844.png) |  |
| `attendance.html` / default | dark / 1366x768 | [attendance--default--dark--1366x768.png](attendance--default--dark--1366x768.png) |  |
| `attendance.html` / default | dark / 390x844 | [attendance--default--dark--390x844.png](attendance--default--dark--390x844.png) |  |
| `customers.html` / default | light / 1366x768 | [customers--default--light--1366x768.png](customers--default--light--1366x768.png) |  |
| `customers.html` / default | light / 390x844 | [customers--default--light--390x844.png](customers--default--light--390x844.png) |  |
| `customers.html` / default | dark / 1366x768 | [customers--default--dark--1366x768.png](customers--default--dark--1366x768.png) |  |
| `customers.html` / default | dark / 390x844 | [customers--default--dark--390x844.png](customers--default--dark--390x844.png) |  |
| `daily_guide.html` / default | light / 1366x768 | [daily_guide--default--light--1366x768.png](daily_guide--default--light--1366x768.png) |  |
| `daily_guide.html` / default | light / 390x844 | [daily_guide--default--light--390x844.png](daily_guide--default--light--390x844.png) |  |
| `daily_guide.html` / default | dark / 1366x768 | [daily_guide--default--dark--1366x768.png](daily_guide--default--dark--1366x768.png) |  |
| `daily_guide.html` / default | dark / 390x844 | [daily_guide--default--dark--390x844.png](daily_guide--default--dark--390x844.png) |  |
| `dashboard.html` / default | light / 1366x768 | [dashboard--default--light--1366x768.png](dashboard--default--light--1366x768.png) |  |
| `dashboard.html` / default | light / 390x844 | [dashboard--default--light--390x844.png](dashboard--default--light--390x844.png) |  |
| `dashboard.html` / default | dark / 1366x768 | [dashboard--default--dark--1366x768.png](dashboard--default--dark--1366x768.png) |  |
| `dashboard.html` / default | dark / 390x844 | [dashboard--default--dark--390x844.png](dashboard--default--dark--390x844.png) |  |
| `debts.html` / default | light / 1366x768 | [debts--default--light--1366x768.png](debts--default--light--1366x768.png) |  |
| `debts.html` / default | light / 390x844 | [debts--default--light--390x844.png](debts--default--light--390x844.png) |  |
| `debts.html` / default | dark / 1366x768 | [debts--default--dark--1366x768.png](debts--default--dark--1366x768.png) |  |
| `debts.html` / default | dark / 390x844 | [debts--default--dark--390x844.png](debts--default--dark--390x844.png) |  |
| `delivery.html` / default | light / 1366x768 | [delivery--default--light--1366x768.png](delivery--default--light--1366x768.png) |  |
| `delivery.html` / default | light / 390x844 | [delivery--default--light--390x844.png](delivery--default--light--390x844.png) |  |
| `delivery.html` / default | dark / 1366x768 | [delivery--default--dark--1366x768.png](delivery--default--dark--1366x768.png) |  |
| `delivery.html` / default | dark / 390x844 | [delivery--default--dark--390x844.png](delivery--default--dark--390x844.png) |  |
| `employees.html` / default | light / 1366x768 | [employees--default--light--1366x768.png](employees--default--light--1366x768.png) |  |
| `employees.html` / default | light / 390x844 | [employees--default--light--390x844.png](employees--default--light--390x844.png) |  |
| `employees.html` / default | dark / 1366x768 | [employees--default--dark--1366x768.png](employees--default--dark--1366x768.png) |  |
| `employees.html` / default | dark / 390x844 | [employees--default--dark--390x844.png](employees--default--dark--390x844.png) |  |
| `expenses.html` / default | light / 1366x768 | [expenses--default--light--1366x768.png](expenses--default--light--1366x768.png) |  |
| `expenses.html` / default | light / 390x844 | [expenses--default--light--390x844.png](expenses--default--light--390x844.png) |  |
| `expenses.html` / default | dark / 1366x768 | [expenses--default--dark--1366x768.png](expenses--default--dark--1366x768.png) |  |
| `expenses.html` / default | dark / 390x844 | [expenses--default--dark--390x844.png](expenses--default--dark--390x844.png) |  |
| `index.html` / default | light / 1366x768 | [index--default--light--1366x768.png](index--default--light--1366x768.png) |  |
| `index.html` / manager | light / 1366x768 | [index--manager--light--1366x768.png](index--manager--light--1366x768.png) |  |
| `index.html` / cart-mobile | light / 1366x768 | skipped | Desktop uses a fixed cart panel; mobile drawer is not applicable |
| `index.html` / payment | light / 1366x768 | [index--payment--light--1366x768.png](index--payment--light--1366x768.png) |  |
| `index.html` / payment-mixed | light / 1366x768 | [index--payment-mixed--light--1366x768.png](index--payment-mixed--light--1366x768.png) |  |
| `index.html` / payment-wallet | light / 1366x768 | [index--payment-wallet--light--1366x768.png](index--payment-wallet--light--1366x768.png) |  |
| `index.html` / pending-delivery | light / 1366x768 | [index--pending-delivery--light--1366x768.png](index--pending-delivery--light--1366x768.png) |  |
| `index.html` / delivery-settlement | light / 1366x768 | [index--delivery-settlement--light--1366x768.png](index--delivery-settlement--light--1366x768.png) |  |
| `index.html` / default | light / 390x844 | [index--default--light--390x844.png](index--default--light--390x844.png) |  |
| `index.html` / manager | light / 390x844 | [index--manager--light--390x844.png](index--manager--light--390x844.png) |  |
| `index.html` / cart-mobile | light / 390x844 | [index--cart-mobile--light--390x844.png](index--cart-mobile--light--390x844.png) |  |
| `index.html` / payment | light / 390x844 | [index--payment--light--390x844.png](index--payment--light--390x844.png) |  |
| `index.html` / payment-mixed | light / 390x844 | [index--payment-mixed--light--390x844.png](index--payment-mixed--light--390x844.png) |  |
| `index.html` / payment-wallet | light / 390x844 | [index--payment-wallet--light--390x844.png](index--payment-wallet--light--390x844.png) |  |
| `index.html` / pending-delivery | light / 390x844 | [index--pending-delivery--light--390x844.png](index--pending-delivery--light--390x844.png) |  |
| `index.html` / delivery-settlement | light / 390x844 | [index--delivery-settlement--light--390x844.png](index--delivery-settlement--light--390x844.png) |  |
| `index.html` / default | dark / 1366x768 | [index--default--dark--1366x768.png](index--default--dark--1366x768.png) |  |
| `index.html` / manager | dark / 1366x768 | [index--manager--dark--1366x768.png](index--manager--dark--1366x768.png) |  |
| `index.html` / cart-mobile | dark / 1366x768 | skipped | Desktop uses a fixed cart panel; mobile drawer is not applicable |
| `index.html` / payment | dark / 1366x768 | [index--payment--dark--1366x768.png](index--payment--dark--1366x768.png) |  |
| `index.html` / payment-mixed | dark / 1366x768 | [index--payment-mixed--dark--1366x768.png](index--payment-mixed--dark--1366x768.png) |  |
| `index.html` / payment-wallet | dark / 1366x768 | [index--payment-wallet--dark--1366x768.png](index--payment-wallet--dark--1366x768.png) |  |
| `index.html` / pending-delivery | dark / 1366x768 | [index--pending-delivery--dark--1366x768.png](index--pending-delivery--dark--1366x768.png) |  |
| `index.html` / delivery-settlement | dark / 1366x768 | [index--delivery-settlement--dark--1366x768.png](index--delivery-settlement--dark--1366x768.png) |  |
| `index.html` / default | dark / 390x844 | [index--default--dark--390x844.png](index--default--dark--390x844.png) |  |
| `index.html` / manager | dark / 390x844 | [index--manager--dark--390x844.png](index--manager--dark--390x844.png) |  |
| `index.html` / cart-mobile | dark / 390x844 | [index--cart-mobile--dark--390x844.png](index--cart-mobile--dark--390x844.png) |  |
| `index.html` / payment | dark / 390x844 | [index--payment--dark--390x844.png](index--payment--dark--390x844.png) |  |
| `index.html` / payment-mixed | dark / 390x844 | [index--payment-mixed--dark--390x844.png](index--payment-mixed--dark--390x844.png) |  |
| `index.html` / payment-wallet | dark / 390x844 | [index--payment-wallet--dark--390x844.png](index--payment-wallet--dark--390x844.png) |  |
| `index.html` / pending-delivery | dark / 390x844 | [index--pending-delivery--dark--390x844.png](index--pending-delivery--dark--390x844.png) |  |
| `index.html` / delivery-settlement | dark / 390x844 | [index--delivery-settlement--dark--390x844.png](index--delivery-settlement--dark--390x844.png) |  |
| `kitchen.html` / default | light / 1366x768 | [kitchen--default--light--1366x768.png](kitchen--default--light--1366x768.png) |  |
| `kitchen.html` / default | light / 390x844 | [kitchen--default--light--390x844.png](kitchen--default--light--390x844.png) |  |
| `kitchen.html` / default | dark / 1366x768 | [kitchen--default--dark--1366x768.png](kitchen--default--dark--1366x768.png) |  |
| `kitchen.html` / default | dark / 390x844 | [kitchen--default--dark--390x844.png](kitchen--default--dark--390x844.png) |  |
| `login.html` / default | light / 1366x768 | [login--default--light--1366x768.png](login--default--light--1366x768.png) |  |
| `login.html` / default | light / 390x844 | [login--default--light--390x844.png](login--default--light--390x844.png) |  |
| `login.html` / default | dark / 1366x768 | [login--default--dark--1366x768.png](login--default--dark--1366x768.png) |  |
| `login.html` / default | dark / 390x844 | [login--default--dark--390x844.png](login--default--dark--390x844.png) |  |
| `manager_ops.html` / default | light / 1366x768 | [manager_ops--default--light--1366x768.png](manager_ops--default--light--1366x768.png) |  |
| `manager_ops.html` / default | light / 390x844 | [manager_ops--default--light--390x844.png](manager_ops--default--light--390x844.png) |  |
| `manager_ops.html` / default | dark / 1366x768 | [manager_ops--default--dark--1366x768.png](manager_ops--default--dark--1366x768.png) |  |
| `manager_ops.html` / default | dark / 390x844 | [manager_ops--default--dark--390x844.png](manager_ops--default--dark--390x844.png) |  |
| `menu_manager.html` / default | light / 1366x768 | [menu_manager--default--light--1366x768.png](menu_manager--default--light--1366x768.png) |  |
| `menu_manager.html` / default | light / 390x844 | [menu_manager--default--light--390x844.png](menu_manager--default--light--390x844.png) |  |
| `menu_manager.html` / default | dark / 1366x768 | [menu_manager--default--dark--1366x768.png](menu_manager--default--dark--1366x768.png) |  |
| `menu_manager.html` / default | dark / 390x844 | [menu_manager--default--dark--390x844.png](menu_manager--default--dark--390x844.png) |  |
| `mobile.html` / default | light / 1366x768 | [mobile--default--light--1366x768.png](mobile--default--light--1366x768.png) |  |
| `mobile.html` / default | light / 390x844 | [mobile--default--light--390x844.png](mobile--default--light--390x844.png) |  |
| `mobile.html` / default | dark / 1366x768 | [mobile--default--dark--1366x768.png](mobile--default--dark--1366x768.png) |  |
| `mobile.html` / default | dark / 390x844 | [mobile--default--dark--390x844.png](mobile--default--dark--390x844.png) |  |
| `orders_list.html` / default | light / 1366x768 | [orders_list--default--light--1366x768.png](orders_list--default--light--1366x768.png) |  |
| `orders_list.html` / default | light / 390x844 | [orders_list--default--light--390x844.png](orders_list--default--light--390x844.png) |  |
| `orders_list.html` / default | dark / 1366x768 | [orders_list--default--dark--1366x768.png](orders_list--default--dark--1366x768.png) |  |
| `orders_list.html` / default | dark / 390x844 | [orders_list--default--dark--390x844.png](orders_list--default--dark--390x844.png) |  |
| `printer_settings.html` / default | light / 1366x768 | [printer_settings--default--light--1366x768.png](printer_settings--default--light--1366x768.png) |  |
| `printer_settings.html` / default | light / 390x844 | [printer_settings--default--light--390x844.png](printer_settings--default--light--390x844.png) |  |
| `printer_settings.html` / default | dark / 1366x768 | [printer_settings--default--dark--1366x768.png](printer_settings--default--dark--1366x768.png) |  |
| `printer_settings.html` / default | dark / 390x844 | [printer_settings--default--dark--390x844.png](printer_settings--default--dark--390x844.png) |  |
| `qr_menu.html` / default | light / 1366x768 | [qr_menu--default--light--1366x768.png](qr_menu--default--light--1366x768.png) |  manual-page-initialization |
| `qr_menu.html` / default | light / 390x844 | [qr_menu--default--light--390x844.png](qr_menu--default--light--390x844.png) |  manual-page-initialization |
| `qr_menu.html` / default | dark / 1366x768 | [qr_menu--default--dark--1366x768.png](qr_menu--default--dark--1366x768.png) |  manual-page-initialization |
| `qr_menu.html` / default | dark / 390x844 | [qr_menu--default--dark--390x844.png](qr_menu--default--dark--390x844.png) |  manual-page-initialization |
| `raw_materials.html` / default | light / 1366x768 | [raw_materials--default--light--1366x768.png](raw_materials--default--light--1366x768.png) |  |
| `raw_materials.html` / default | light / 390x844 | [raw_materials--default--light--390x844.png](raw_materials--default--light--390x844.png) |  |
| `raw_materials.html` / default | dark / 1366x768 | [raw_materials--default--dark--1366x768.png](raw_materials--default--dark--1366x768.png) |  |
| `raw_materials.html` / default | dark / 390x844 | [raw_materials--default--dark--390x844.png](raw_materials--default--dark--390x844.png) |  |
| `settings.html` / default | light / 1366x768 | [settings--default--light--1366x768.png](settings--default--light--1366x768.png) |  |
| `settings.html` / default | light / 390x844 | [settings--default--light--390x844.png](settings--default--light--390x844.png) |  |
| `settings.html` / default | dark / 1366x768 | [settings--default--dark--1366x768.png](settings--default--dark--1366x768.png) |  |
| `settings.html` / default | dark / 390x844 | [settings--default--dark--390x844.png](settings--default--dark--390x844.png) |  |
| `setup.html` / default | light / 1366x768 | [setup--default--light--1366x768.png](setup--default--light--1366x768.png) |  |
| `setup.html` / default | light / 390x844 | [setup--default--light--390x844.png](setup--default--light--390x844.png) |  |
| `setup.html` / default | dark / 1366x768 | [setup--default--dark--1366x768.png](setup--default--dark--1366x768.png) |  |
| `setup.html` / default | dark / 390x844 | [setup--default--dark--390x844.png](setup--default--dark--390x844.png) |  |
| `shift.html` / default | light / 1366x768 | [shift--default--light--1366x768.png](shift--default--light--1366x768.png) |  |
| `shift.html` / default | light / 390x844 | [shift--default--light--390x844.png](shift--default--light--390x844.png) |  |
| `shift.html` / default | dark / 1366x768 | [shift--default--dark--1366x768.png](shift--default--dark--1366x768.png) |  |
| `shift.html` / default | dark / 390x844 | [shift--default--dark--390x844.png](shift--default--dark--390x844.png) |  |
| `tables.html` / default | light / 1366x768 | [tables--default--light--1366x768.png](tables--default--light--1366x768.png) |  |
| `tables.html` / default | light / 390x844 | [tables--default--light--390x844.png](tables--default--light--390x844.png) |  |
| `tables.html` / default | dark / 1366x768 | [tables--default--dark--1366x768.png](tables--default--dark--1366x768.png) |  |
| `tables.html` / default | dark / 390x844 | [tables--default--dark--390x844.png](tables--default--dark--390x844.png) |  |
| `waiting_screen.html` / default | light / 1366x768 | [waiting_screen--default--light--1366x768.png](waiting_screen--default--light--1366x768.png) |  |
| `waiting_screen.html` / default | light / 390x844 | [waiting_screen--default--light--390x844.png](waiting_screen--default--light--390x844.png) |  |
| `waiting_screen.html` / default | dark / 1366x768 | [waiting_screen--default--dark--1366x768.png](waiting_screen--default--dark--1366x768.png) |  |
| `waiting_screen.html` / default | dark / 390x844 | [waiting_screen--default--dark--390x844.png](waiting_screen--default--dark--390x844.png) |  |
| `welcome.html` / default | light / 1366x768 | [welcome--default--light--1366x768.png](welcome--default--light--1366x768.png) |  |
| `welcome.html` / default | light / 390x844 | [welcome--default--light--390x844.png](welcome--default--light--390x844.png) |  |
| `welcome.html` / default | dark / 1366x768 | [welcome--default--dark--1366x768.png](welcome--default--dark--1366x768.png) |  |
| `welcome.html` / default | dark / 390x844 | [welcome--default--dark--390x844.png](welcome--default--dark--390x844.png) |  |

## Reproduce

```bash
python3 tests/phase4_visual_qa.py --self-test
python3 tests/phase4_visual_qa.py --smoke --output /tmp/phase4-smoke
# Only after CSS-ready signal:
python3 tests/phase4_visual_qa.py --capture
```

`--pages index.html,analytics.html`, `--themes light,dark`, `--viewports 390x844`, `--states default,payment`, `--skip-storage`, and `--chromium /absolute/path` are optional filters. Filtered pages are inventoried as skipped, not silently omitted. `--full-page` is optional; default evidence retains the exact requested viewport dimensions. Exit 1 denotes real QA findings, not necessarily a harness malfunction.
