"""Synthetic, stateless API fixtures for phase4_visual_qa.py.

No server import, Flask startup, customer data, Vault access, or printer access.
Contracts are based on app/server.py and the consuming app/*.html scripts.
Run contract tests: python3 tests/phase4_fixtures.py
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import unittest
from urllib.parse import parse_qs, urlsplit

FIXTURE_VERSION = "phase4-synthetic-v1"
FIXED_ISO = "2026-12-06T12:00:00+03:00"
DAY = "2026-12-06"
RESTAURANT = {"name": "مطعم الاختبار الاصطناعي", "phone": "", "address": "عنوان تجريبي غير حقيقي", "brand_logo_data": ""}
CURRENCY = {"currency": "SYP", "usd_rate": 15000, "eur_rate": 17000}
FEATURES = dict.fromkeys(("kitchen", "tables", "delivery", "customers", "mobile", "reports"), True)
USERS = [
    {"id": "qa-manager", "username": "مدير تجريبي", "role": "manager"},
    {"id": "qa-cashier-a", "username": "كاشير تجريبي أ", "role": "cashier"},
    {"id": "qa-cashier-b", "username": "كاشير تجريبي ب", "role": "cashier"},
    {"id": "qa-supervisor", "username": "مشرف تجريبي", "role": "supervisor"},
]
MENU = {
    "وجبات": [{"id": 101, "name": "وجبة اختبار أ", "price": 25000, "image": "", "recipe": [{"material": "مادة اختبار أ", "qty": 0.2}], "kitchen_station": "main"}, {"id": 102, "name": "وجبة اختبار ب", "price": 18000, "image": "", "recipe": [], "kitchen_station": "main"}],
    "سندويش": [{"id": 103, "name": "سندويش اختبار أ", "price": 12000, "image": "", "recipe": [], "kitchen_station": "grill"}, {"id": 104, "name": "سندويش اختبار ب", "price": 15000, "image": "", "recipe": [], "kitchen_station": "grill"}],
    "مشروبات": [{"id": 105, "name": "مشروب اختبار أ", "price": 5000, "image": "", "recipe": [], "kitchen_station": "drinks"}, {"id": 106, "name": "مشروب اختبار ب", "price": 7000, "image": "", "recipe": [], "kitchen_station": "drinks"}],
    "إضافات": [{"id": 107, "name": "إضافة اختبار أ", "price": 3000, "image": "", "recipe": [], "kitchen_station": "main"}, {"id": 108, "name": "إضافة اختبار ب", "price": 4000, "image": "", "recipe": [], "kitchen_station": "main"}],
}
PRODUCTS = [{**p, "category": cat} for cat, products in MENU.items() for p in products]
STATION_LABELS = {"main": "المطبخ الرئيسي", "grill": "الشواية", "drinks": "المشروبات"}


def order(number, quantities, *, kind="سفري", kitchen="new", payment="نقدي", pending=False, age=8):
    """Build internally consistent item totals and payment channels."""
    items = []
    for pid, quantity in quantities:
        p = next(p for p in PRODUCTS if p["id"] == pid)
        items.append({"product_id": pid, "id": pid, "name": p["name"], "price": p["price"], "quantity": quantity, "category": p["category"], "kitchen_station": p["kitchen_station"], "note": "ملاحظة اختبار" if len(items) == 0 else "", "modifiers": [], "total": p["price"] * quantity})
    total = sum(i["total"] for i in items)
    cash = total if payment == "نقدي" else (total // 2 if payment == "مختلط" else 0)
    card = total if payment == "بطاقة" else 0
    wallet = total if payment == "شام كاش" else (total - cash if payment == "مختلط" else 0)
    timestamp = f"{DAY}T11:{60-age:02d}:00+03:00"
    station_items = {station: [i for i in items if i["kitchen_station"] == station] for station in dict.fromkeys(i["kitchen_station"] for i in items)}
    return {"id": f"ORD-QA-{number:04d}", "daily_no": number, "display_no": str(number), "timestamp": timestamp, "date": timestamp, "type": kind, "customer": f"زبون اصطناعي {number}", "customer_phone": "", "cashier_name": USERS[1]["username"], "currency": "SYP", "exchange_rate": 1, "items": items, "subtotal": total, "total": total, "discount_total": 0, "discount": 0, "rounding_adjustment": 0, "cash_received": 0 if pending else cash, "change_due": 0, "payment": "" if pending else payment, "payment_status": "pending_delivery" if pending else "paid", "cash_amount": 0 if pending else cash, "card_amount": 0 if pending else card, "sham_cash_amount": 0 if pending else wallet, "sham_cash_amount_base": 0 if pending else wallet, "sham_cash_reference": "مرجع اصطناعي" if wallet and not pending else "", "voided": False, "kitchen_status": kitchen, "kitchen_release": "now", "delivery_status": "out_for_delivery" if pending and age > 10 else "pending", "delivery_out_at": f"{DAY}T11:48:00+03:00" if pending and age > 10 else "", "driver_id": "qa-driver-a" if pending and age > 10 else "", "driver_name": "سائق اصطناعي أ" if pending and age > 10 else "", "table": "طاولة اختبار أ" if kind == "صالة" else "", "station_items": station_items, "stations": [{"key": key, "label": STATION_LABELS[key], "items": len(rows)} for key, rows in station_items.items()], "print_status": {"receipt": {"status": "sent", "message": "حالة تاريخية اصطناعية — لم تتم طباعة فعلية"}, "kitchen": {"status": "sent", "message": "حالة تاريخية اصطناعية"}}}


PAID_ORDERS = [order(1, [(101, 1), (105, 2)], kitchen="preparing"), order(2, [(103, 2), (106, 1)], kitchen="ready", payment="بطاقة"), order(3, [(102, 1), (107, 1)], kind="صالة", kitchen="new", payment="شام كاش"), order(4, [(104, 2), (108, 1)], kitchen="ready", payment="مختلط")]
PENDING_ORDERS = [order(5, [(101, 2), (105, 1)], kind="ديليفري", kitchen="ready", pending=True, age=24), order(6, [(103, 3), (106, 2)], kind="ديليفري", kitchen="preparing", pending=True, age=14), order(7, [(102, 1), (107, 2)], kind="ديليفري", kitchen="new", pending=True, age=5)]
ALL_ORDERS = PAID_ORDERS + PENDING_ORDERS
INVENTORY = [{"id": 1, "name": "مادة اختبار أ", "unit": "كغ", "stock": 28, "quantity": 28, "low_stock_threshold": 5, "low": False, "status": "ok"}, {"id": 2, "name": "مادة اختبار ب", "unit": "لتر", "stock": 3, "quantity": 3, "low_stock_threshold": 5, "low": True, "status": "low"}, {"id": 3, "name": "مادة اختبار ج", "unit": "قطعة", "stock": 0, "quantity": 0, "low_stock_threshold": 4, "low": True, "status": "out"}]
EMPLOYEES = [{"id": 1, "name": "موظف اصطناعي أ", "salary": 900000, "advance": 100000}, {"id": 2, "name": "موظف اصطناعي ب", "salary": 750000, "advance": 50000}, {"id": 3, "name": "موظف اصطناعي ج", "salary": 850000, "advance": 0}]
EXPENSES = [{"id": 1, "note": "مصروف اختبار — مستلزمات", "amount": 12000, "amount_base": 12000, "currency": "SYP", "exchange_rate": 1, "category": "other", "date": DAY, "voided": False}, {"id": 2, "note": "مصروف اختبار — نقل", "amount": 8000, "amount_base": 8000, "currency": "SYP", "exchange_rate": 1, "category": "other", "date": DAY, "voided": False}]
SUPPLIERS = [{"id": 1, "name": "مورد اصطناعي أ", "phone": "", "notes": "بيانات اختبار", "purchase_count": 2, "purchase_total": 100000, "paid_total": 60000, "due_total": 40000}, {"id": 2, "name": "مورد اصطناعي ب", "phone": "", "notes": "بيانات اختبار", "purchase_count": 1, "purchase_total": 50000, "paid_total": 50000, "due_total": 0}]
MATERIALS = [{"id": 1, "name": "مادة اختبار أ", "quantity": 30, "unit": "كغ", "price": 100000, "paid_amount": 60000, "supplier_id": 1, "invoice_no": "QA-INVOICE-A", "date": DAY}, {"id": 2, "name": "مادة اختبار ب", "quantity": 20, "unit": "لتر", "price": 50000, "paid_amount": 50000, "supplier_id": 2, "invoice_no": "QA-INVOICE-B", "date": DAY}]
DEBTS = [{"id": 1, "name": "زبون دين اصطناعي أ", "amount": 50000, "paid": 20000, "note": "رصيد اختبار", "currency": "SYP", "exchange_rate": 1}, {"id": 2, "name": "زبون دين اصطناعي ب", "amount": 30000, "paid": 30000, "note": "مسدد اصطناعياً", "currency": "SYP", "exchange_rate": 1}]
PRINTER_SETTINGS = {"paper_width": 80, "paper_orientation": "portrait", "receipt_length_mode": "auto", "font_size": "medium", "copies": 1, "footer_text": "إيصال اصطناعي للاختبار فقط", "printer_name": "QA Virtual Printer — NOT CONNECTED", "connection_mode": "windows", "printer_transport": "auto", "printer_family": "auto", "print_density": 80, "print_quality": "normal", "print_speed": "normal", "printer_timeout": 5, "printer_retry_count": 1, "network_host": "", "network_port": 9100, "cut_enabled": False, "cut_mode": "full", "feed_before_cut": 3, "auto_print_receipt": False, "auto_print_kitchen": False, "cash_drawer_enabled": False, "auto_open_cash_drawer": False, "cash_drawer_printer": "", "cash_drawer_pulse_profile": "pin2_standard", "logo_data": "", "logo_is_qr": False, "logo_caption": "", "receipt_header": "إيصال اختبار اصطناعي", "receipt_alignment": "center", "receipt_divider": "line", "receipt_density": "standard", "receipt_show_cashier": False, "receipt_show_order_type": True, "logo_size": "medium", "logo_alignment": "center", "social_facebook": "", "social_instagram": "", "social_whatsapp": "", "receipt_layout": ["header", "logo", "details", "items", "totals", "footer"], "receipt_font_family": "system", "receipt_font_scale": "medium"}

# Captured into PNG in memory by the test browser. This is deliberately NOT a
# server raster fidelity or real printer test; its origin is stated in reports.
RECEIPT_HTML = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><style>*{box-sizing:border-box}body{margin:0;padding:18px;width:320px;background:white;color:black;font:14px Arial,sans-serif}h1{font-size:19px;text-align:center}p{text-align:center}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid black;padding:8px}footer{margin-top:16px;text-align:center}</style><h1>مطعم الاختبار الاصطناعي</h1><p>إيصال اختبار — لا طباعة فعلية</p><p>2026-12-06 · QA-0001</p><table><tr><th>الصنف</th><th>الكمية</th><th>القيمة</th></tr><tr><td>وجبة اختبار أ</td><td>1</td><td>25,000</td></tr><tr><td>مشروب اختبار أ</td><td>2</td><td>10,000</td></tr><tr><th colspan="2">الإجمالي</th><th>35,000</th></tr></table><footer>بيانات وصورة اصطناعية فقط</footer></html>"""


def shift_summary(orders=PAID_ORDERS):
    sales = sum(o["total"] for o in orders)
    return {"date": DAY, "cashier": USERS[1]["username"], "orders": len(orders), "sales": sales, "cash": sum(o["cash_amount"] for o in orders), "card": sum(o["card_amount"] for o in orders), "sham_cash": sum(o["sham_cash_amount_base"] for o in orders), "rounding_adjustments": 0, "pending_delivery_orders": deepcopy(PENDING_ORDERS), "from": f"{DAY}T08:00:00+03:00"}


def financial_report(orders, params):
    s = shift_summary(orders)
    return {"ok": True, "period": params.get("period", ["daily"])[0], "from": params.get("from", [DAY])[0], "to": params.get("to", [DAY])[0], "cashier_filter": params.get("cashier", [""])[0], "cashier_summary": [{**s, "discounts": 0, "average_order": s["sales"] / max(1, s["orders"]), "dine_in_orders": 1, "takeaway_orders": len(orders) - 1, "delivery_orders": 0}], "orders": deepcopy(orders), "pending_delivery_orders": deepcopy(PENDING_ORDERS), "cashbook": [{"id": "QA-CASH-IN", "timestamp": FIXED_ISO, "direction": "in", "channel": "cash", "category": "sales", "amount": s["cash"], "amount_base": s["cash"], "created_by": USERS[1]["username"], "reference_id": "QA", "note": "حركة اختبار"}], "paymentbook": [], "summary": {"sales": s["sales"], "orders": s["orders"], "rounding_adjustments": 0, "cash_in": s["cash"], "cash_out": 20000, "cash_balance": s["cash"] - 20000, "card_in": s["card"], "card_out": 0, "card_balance": s["card"], "sham_cash_sales": s["sham_cash"]}}


def analytics_report(orders, params):
    s = shift_summary(orders)
    product_sales = {}
    for o in orders:
        for i in o["items"]:
            row = product_sales.setdefault(i["name"], {"name": i["name"], "quantity": 0, "total": 0, "dates": {DAY: 0}})
            row["quantity"] += i["quantity"]
            row["total"] += i["total"]
            row["dates"][DAY] += i["quantity"]
    types = {kind: sum(o["type"] == kind for o in orders) for kind in ("سفري", "صالة", "ديليفري")}
    details = [{**o, "print_status": "sent", "discount": 0} for o in deepcopy(orders)]
    ranking = sorted(product_sales.values(), key=lambda r: r["quantity"])
    return {"period": params.get("period", ["daily"])[0], "total_sales": s["sales"], "total_orders": len(orders), "avg_order": s["sales"] / max(1, len(orders)), "total_rounding_adjustments": 0, "types": types, "type_pct": {k: round(v / max(1, len(orders)) * 100, 1) for k, v in types.items()}, "cashier_stats": {USERS[1]["username"]: {"orders": len(orders), "sales": s["sales"]}}, "total_expenses": 20000, "total_salaries": 0, "purchases_total": 150000, "purchases_paid": 110000, "supplier_due": 40000, "other_expenses": 20000, "inventory_value": 95000, "cost_of_goods_sold": 40000, "gross_profit": s["sales"] - 40000, "gross_margin_pct": round((s["sales"] - 40000) / max(1, s["sales"]) * 100, 1), "operating_profit": s["sales"] - 60000, "cash_flow_after_purchases": s["sales"] - 170000, "uncosted_products": [], "net_profit": s["sales"] - 60000, "total_debts": 30000, "total_cash": s["cash"], "total_card": s["card"], "total_sham_cash": s["sham_cash"], "product_sales": list(product_sales.values()), "order_details": details, "pending_delivery_orders": deepcopy(PENDING_ORDERS), "top_items": [[r["name"], r["quantity"]] for r in ranking[::-1][:5]], "slow_items": [[r["name"], r["quantity"]] for r in ranking[:5]]}


@dataclass(frozen=True)
class FixtureResponse:
    status: int
    payload: object
    content_type: str = "application/json; charset=utf-8"

    def body(self):
        return self.payload if isinstance(self.payload, bytes) else json.dumps(self.payload, ensure_ascii=False).encode()


class SyntheticAPI:
    def __init__(self, role="manager", page="", receipt_png=b""):
        self.role, self.page, self.receipt_png = role, page, receipt_png

    def response(self, url, method="GET"):
        parsed = urlsplit(url)
        path, q = parsed.path, parse_qs(parsed.query)
        # /preview is the sole read-only POST: it returns an in-memory synthetic
        # PNG, never reaches app/server.py, and cannot print or save settings.
        if path == "/api/printer/preview" and method == "POST" and self.receipt_png:
            return FixtureResponse(200, self.receipt_png, "image/png")
        if method not in {"GET", "HEAD"}:
            return FixtureResponse(405, {"ok": False, "error": "QA harness blocks API mutations and printing", "qa_blocked": True})
        s = shift_summary()
        orders = deepcopy(PAID_ORDERS)
        if q.get("cashier", [""])[0]:
            orders = [o for o in orders if o["cashier_name"] == q["cashier"][0]]
        table_session = {"id": "QA-SESSION-A", "table_name": "طاولة اختبار أ", "kitchen_status": "ready", "items": PAID_ORDERS[2]["items"], "total": PAID_ORDERS[2]["total"], "status": "open"}
        routes = {
            "/api/auth/me": {"username": USERS[1 if self.role == "cashier" else 0]["username"], "role": self.role, "locked": False},
            "/api/menu": MENU,
            "/api/restaurant/identity": {"name": RESTAURANT["name"], "brand_logo_data": ""},
            "/api/restaurant/name": {"name": RESTAURANT["name"]},
            "/api/settings/restaurant": RESTAURANT,
            "/api/settings/currency": {"ok": True, **CURRENCY},
            "/api/settings/features": FEATURES,
            "/api/settings/cashier-rounding-limit": {"ok": True, "limit_percent": 5},
            "/api/settings/lock": {"enabled": False, "timeout": 5},
            "/api/settings/users": USERS,
            "/api/settings/backups": ["QA-synthetic-backup-20261206.zip", "QA-synthetic-backup-20261205.zip"],
            "/api/settings/support-info": {"support_phone": "", "whatsapp": "", "facebook": "", "instagram": ""},
            "/api/setup/status": {"setup_completed": False, "license_valid": False, "machine_id": "SYNTHETIC-QA-MACHINE-NOT-A-LICENSE", "restaurant_name": RESTAURANT["name"]},
            "/api/version": {"current": "4.0.1", "offline": True, "check_url": None},
            "/api/sync/status": {"ok": True, "menu_revision": "qa-fixed-menu-v1"},
            "/api/held-orders": {"held_orders": [{"id": "QA-HELD-A", "items": PAID_ORDERS[0]["items"], "type": "سفري", "payment": "نقدي", "timestamp": FIXED_ISO, "total": PAID_ORDERS[0]["total"]}]},
            "/api/dashboard/counters": {"orders": s["orders"], "ready_orders": 2, "sales_today": s["sales"]},
            "/api/dashboard/daily": {"date": DAY, "sales": s["sales"], "orders": s["orders"], "average_ticket": s["sales"] / s["orders"], "staff_present": 2, "kitchen_active": 5, "kitchen_ready": 3, "delivery_open": 3, "print_errors": 0, "low_stock": INVENTORY[1:], "prep_averages": [{"label": "المطبخ الرئيسي", "orders": 3, "average_minutes": 12}, {"label": "الشواية", "orders": 2, "average_minutes": 8}]},
            "/api/delivery/orders": PENDING_ORDERS,
            "/api/delivery/drivers": [{"id": "qa-driver-a", "name": "سائق اصطناعي أ", "phone": "", "status": "available", "created_at": FIXED_ISO}, {"id": "qa-driver-b", "name": "سائق اصطناعي ب", "phone": "", "status": "available", "created_at": FIXED_ISO}],
            "/api/kitchen/orders": ALL_ORDERS,
            "/api/ready-orders": [{k: o[k] for k in ("id", "display_no", "type", "customer", "customer_phone", "timestamp", "driver_name", "delivery_status")} for o in ALL_ORDERS if o["kitchen_status"] == "ready" and o["type"] in {"سفري", "ديليفري"}],
            "/api/tables": [{"id": "1", "name": "طاولة اختبار أ", "status": "busy", "seats": 4, "zone": "الصالة", "active_session": table_session}, {"id": "2", "name": "طاولة اختبار ب", "status": "free", "seats": 2, "zone": "الصالة"}, {"id": "3", "name": "طاولة اختبار ج", "status": "free", "seats": 6, "zone": "الحديقة"}],
            "/api/customers": [{"id": 1, "name": "زبون اصطناعي أ", "phone": "", "points": 150}, {"id": 2, "name": "زبون اصطناعي ب", "phone": "", "points": 80}, {"id": 3, "name": "زبون اصطناعي ج", "phone": "", "points": 20}],
            "/api/employees": EMPLOYEES,
            "/api/attendance": [{"id": 1, "employee_id": 1, "employee_name": EMPLOYEES[0]["name"], "clock_in": f"{DAY}T08:00:00+03:00", "clock_out": None, "minutes": None, "recorded_by": USERS[1]["username"]}, {"id": 2, "employee_id": 2, "employee_name": EMPLOYEES[1]["name"], "clock_in": f"{DAY}T08:00:00+03:00", "clock_out": f"{DAY}T11:00:00+03:00", "minutes": 180, "recorded_by": USERS[1]["username"]}],
            "/api/debts": DEBTS,
            "/api/expenses": EXPENSES,
            "/api/materials": MATERIALS,
            "/api/inventory": INVENTORY,
            "/api/inventory/alerts": INVENTORY[1:],
            "/api/inventory/movements": {"ok": True, "movements": [{"id": "QA-MOVE-A", "material": "مادة اختبار أ", "quantity": 30, "unit": "كغ", "balance_after": 30, "type": "purchase", "reference_id": "QA-INVOICE-A", "created_by": USERS[0]["username"], "timestamp": FIXED_ISO}]},
            "/api/suppliers": SUPPLIERS,
            "/api/cashbook/summary": {"ok": True, "cash_in": s["cash"], "cash_out": 20000, "cash_balance": s["cash"] - 20000, "card_in": s["card"], "card_out": 0, "card_balance": s["card"]},
            "/api/offers": [{"id": 1, "name": "عرض اصطناعي", "type": "percent", "value": 10}],
            "/api/modifiers": [{"id": 1, "name": "إضافة اصطناعية", "options": [{"name": "خيار اختبار أ", "price": 1000}, {"name": "خيار اختبار ب", "price": 2000}]}],
            "/api/gift-cards": [{"id": 1, "code": "QA-GIFT-NOT-REAL", "balance": 25000}],
            "/api/shifts/current": s,
            "/api/shift/users": [u for u in USERS if u["role"] == "cashier"],
            "/api/shifts/cashiers": [s, {**shift_summary([]), "cashier": USERS[2]["username"]}],
            "/api/shifts": [{"id": "QA-HANDOVER-A", "time": f"{DAY}T09:00:00+03:00", "from_cashier": USERS[2]["username"], "to_cashier": USERS[1]["username"], "summary": {"orders": 2, "sales": 30000, "sham_cash": 10000, "difference": 0}, "note": "تسليم اختبار"}],
            "/api/qr/menu": {"restaurant": RESTAURANT, "menu": MENU},
            "/api/network/info": {"lan_enabled": True, "port": 8080, "urls": ["http://192.0.2.10:8080/mobile.html"], "waiter_base_urls": ["http://192.0.2.10:8080"], "primary_ip": "192.0.2.10", "mobile_path": "/mobile.html"},
            "/api/printer/settings": PRINTER_SETTINGS,
            "/api/printer/list": {"ok": True, "printers": [PRINTER_SETTINGS["printer_name"]], "default": PRINTER_SETTINGS["printer_name"]},
            "/api/printer/templates": {"ok": True, "templates": [{"id": "QA-TEMPLATE-A", "name": "قالب اختبار 80mm", "created_at": FIXED_ISO, "design": PRINTER_SETTINGS}]},
            "/api/analytics/categories": list(MENU),
            "/api/analytics/products": [p["name"] for p in PRODUCTS if not q.get("category") or p["category"] == q["category"][0]],
            "/api/analytics": analytics_report(orders, q),
            "/api/analytics/financial": financial_report(orders, q),
            "/api/menu/profitability": [{"category": p["category"], "name": p["name"], "price": p["price"], "cost": p["price"] * 0.4, "profit": p["price"] * 0.6, "margin_pct": 60} for p in PRODUCTS],
        }
        if path == "/api/orders":
            rows = deepcopy(ALL_ORDERS)
            for key in ("from", "to"):
                if q.get(key):
                    rows = [o for o in rows if (o["date"][:10] >= q[key][0] if key == "from" else o["date"][:10] <= q[key][0])]
            offset = max(0, int(q.get("offset", [0])[0]))
            limit = max(1, min(500, int(q.get("limit", [50])[0])))
            return FixtureResponse(200, {"orders": rows[offset:offset + limit], "total": len(rows), "offset": offset, "limit": limit, "has_more": offset + limit < len(rows)})
        if path.startswith("/api/suppliers/") and path.endswith("/payments"):
            sid = int(path.split("/")[3])
            supplier = next((s for s in SUPPLIERS if s["id"] == sid), None)
            if supplier:
                return FixtureResponse(200, {"ok": True, "supplier": deepcopy(supplier), "payments": [{"id": f"QA-PAY-{sid}", "supplier_id": sid, "amount": supplier["paid_total"], "payment": "نقدي", "reference_no": "QA-PAYMENT", "created_by": USERS[0]["username"], "date": FIXED_ISO}]})
        if path.startswith("/api/product/") and path.rsplit('/', 1)[-1] in {"recipe", "cost"}:
            pid = path.split('/')[3]
            product = next((p for p in PRODUCTS if str(p["id"]) == pid), None)
            if product:
                if path.endswith('/recipe'):
                    return FixtureResponse(200, deepcopy(product["recipe"]))
                return FixtureResponse(200, {"ok": True, "has_recipe": bool(product["recipe"]), "cost": product["price"] * .4, "profit": product["price"] * .6, "margin_pct": 60})
        if path in routes:
            return FixtureResponse(200, deepcopy(routes[path]))
        return FixtureResponse(501, {"ok": False, "error": f"No synthetic fixture contract for {method} {path}", "qa_unhandled": True})


class FixtureContractTests(unittest.TestCase):
    def test_all_collection_contracts_are_populated(self):
        api = SyntheticAPI()
        for path in ("/api/menu", "/api/customers", "/api/employees", "/api/attendance", "/api/expenses", "/api/debts", "/api/tables", "/api/materials", "/api/suppliers", "/api/kitchen/orders", "/api/ready-orders", "/api/delivery/orders"):
            with self.subTest(path=path):
                r = api.response(path)
                self.assertEqual(r.status, 200)
                self.assertTrue(r.payload)

    def test_no_mutations_or_printing(self):
        api = SyntheticAPI(receipt_png=b"synthetic png")
        for path in ("/api/orders", "/api/printer/test", "/api/printer/orders/QA/print", "/api/settings/restaurant", "/api/settings/backup", "/api/auth/login", "/api/delivery/orders/QA/settle"):
            for method in ("POST", "DELETE", "PUT", "PATCH"):
                with self.subTest(path=path, method=method):
                    self.assertEqual(api.response(path, method).status, 405)
        self.assertEqual(api.response("/api/printer/preview", "POST").content_type, "image/png")
        self.assertEqual(api.response("/api/unknown").status, 501)

    def test_order_pagination_and_isolation(self):
        api = SyntheticAPI()
        first = api.response("/api/orders?offset=0&limit=2").payload
        self.assertEqual(len(first["orders"]), 2)
        self.assertTrue(first["has_more"])
        first["orders"].clear()
        self.assertEqual(len(api.response("/api/orders?offset=0&limit=2").payload["orders"]), 2)
        self.assertFalse(api.response("/api/orders?offset=6&limit=2").payload["has_more"])

    def test_totals_and_pending_exclusion(self):
        s = shift_summary()
        self.assertEqual(s["sales"], s["cash"] + s["card"] + s["sham_cash"])
        for row in ALL_ORDERS:
            self.assertEqual(row["total"], sum(i["price"] * i["quantity"] for i in row["items"]))
            if row["payment_status"] == "pending_delivery":
                self.assertEqual(row["cash_amount"] + row["card_amount"] + row["sham_cash_amount_base"], 0)
        financial = SyntheticAPI().response("/api/analytics/financial").payload
        self.assertEqual(len(financial["orders"]), len(PAID_ORDERS))
        self.assertTrue(financial["pending_delivery_orders"])

    def test_identity_and_assets_are_synthetic(self):
        self.assertEqual(RESTAURANT["phone"], "")
        self.assertFalse(RESTAURANT["brand_logo_data"])
        self.assertTrue(all(not o["customer_phone"] for o in ALL_ORDERS))
        self.assertTrue(all(not p["image"] for p in PRODUCTS))
        self.assertFalse(PRINTER_SETTINGS["auto_print_receipt"])
        self.assertFalse(PRINTER_SETTINGS["auto_print_kitchen"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
