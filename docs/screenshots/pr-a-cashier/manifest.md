# Phase 4 — orange design: reproducible UI QA

- Mode: **capture**; fixture version: `phase4-synthetic-v1`.
- Static stdlib HTTP server bound to 127.0.0.1 on a temporary port. No Flask/server import, Vault, live API, network writes, actual printing or production data.
- POS: cashier by default; manager POS is a separate state. Other pages: manager. Viewport screenshots use DPR 1, Arabic locale, Asia/Damascus timezone, fixed fixture clock and reduced motion.
- All local image requests are replaced by synthetic geometry. Printer-preview POST is fulfilled in memory with an explicitly synthetic test receipt; this does not validate server raster output or printer fidelity.
- Rendered contrast audits are in [contrast-results.md](contrast-results.md) and [contrast-results.json](contrast-results.json). Storage cases are in [storage-regression.json](storage-regression.json).
- Findings are evidence, not hidden/auto-corrected by the harness. A failed readiness case retains an evidence screenshot when possible. No screenshots are taken in smoke mode.

## Summary

- Cases: {'skipped': 48, 'captured': 4}
- Cases with UI/runtime findings: 4
- Storage: {'pass': 16}
- Contrast nodes: {'pass': 244, 'manual-review': 3, 'exempt-disabled': 7, 'fail': 8}

## Capture inventory

| Page / state | Theme / viewport | Evidence | Errors / overflow / overlap / controls |
|---|---|---|---|
| `analytics.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `analytics.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `attendance.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `attendance.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `customers.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `customers.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `daily_guide.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `daily_guide.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `dashboard.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `dashboard.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `debts.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `debts.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `delivery.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `delivery.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `employees.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `employees.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `expenses.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `expenses.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `index.html` / default | light / 1366x768 | [index--default--light--1366x768.png](index--default--light--1366x768.png) |  unauthorized-role-control-visible, unauthorized-role-control-visible, unauthorized-role-control-visible, unauthorized-role-control-visible |
| `index.html` / default | light / 390x844 | [index--default--light--390x844.png](index--default--light--390x844.png) |  unauthorized-role-control-visible, unauthorized-role-control-visible, unauthorized-role-control-visible, unauthorized-role-control-visible |
| `inventory_center.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `inventory_center.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `kitchen.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `kitchen.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `login.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `login.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `manager_ops.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `manager_ops.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `menu_manager.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `menu_manager.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `mobile.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `mobile.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `orders_list.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `orders_list.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `printer_settings.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `printer_settings.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `qr_menu.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `qr_menu.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `raw_materials.html` / default | light / 1366x768 | [raw_materials--default--light--1366x768.png](raw_materials--default--light--1366x768.png) |  unhandled_api, http_errors |
| `raw_materials.html` / default | light / 390x844 | [raw_materials--default--light--390x844.png](raw_materials--default--light--390x844.png) |  unhandled_api, http_errors |
| `settings.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `settings.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `setup.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `setup.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `shift.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `shift.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `tables.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `tables.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `waiting_screen.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `waiting_screen.html` / default | light / 390x844 | skipped | Excluded by --pages filter |
| `welcome.html` / default | light / 1366x768 | skipped | Excluded by --pages filter |
| `welcome.html` / default | light / 390x844 | skipped | Excluded by --pages filter |

## Reproduce

```bash
python3 tests/phase4_visual_qa.py --self-test
python3 tests/phase4_visual_qa.py --smoke --output /tmp/phase4-smoke
# Only after CSS-ready signal:
python3 tests/phase4_visual_qa.py --capture
```

`--pages index.html,analytics.html`, `--themes light,dark`, `--viewports 390x844`, `--states default,payment`, `--skip-storage`, and `--chromium /absolute/path` are optional filters. Filtered pages are inventoried as skipped, not silently omitted. `--full-page` is optional; default evidence retains the exact requested viewport dimensions. Exit 1 denotes real QA findings, not necessarily a harness malfunction.
