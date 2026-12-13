#!/usr/bin/env python3
"""PR-P performance benchmark on an isolated synthetic Vault.

This tool never discovers or opens the real CAESAR_Vault. Every child run sets
CAESAR_VAULT_DIR to a TemporaryDirectory before importing app.server.

Examples:
    python tools/bench_performance.py
    python tools/bench_performance.py --sizes 500 5000 50000 --repeats 3
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]


def synthetic_order(index: int, product_id: int = 1) -> dict[str, Any]:
    day = "2026-12-12"
    return {
        "id": f"ORD-{index + 1:06d}",
        "daily_no": index + 1,
        "timestamp": f"{day}T12:{(index // 60) % 60:02d}:{index % 60:02d}",
        "items": [{"id": product_id, "name": "صنف اختبار", "price": 1000, "quantity": 1, "modifiers": []}],
        "subtotal": 1000,
        "discount_pct": 0,
        "discount_amount": 0,
        "discount_total": 0,
        "rounding_adjustment": 0,
        "total": 1000,
        "type": "سفري",
        "note": "",
        "customer": "",
        "customer_phone": "",
        "table": "",
        "cashier_name": "bench",
        "kitchen_status": "new",
        "kitchen_release": "now",
        "payment": "نقدي",
        "cash_amount": 1000,
        "card_amount": 0,
        "sham_cash_amount": 0,
        "sham_cash_reference": "",
        "cash_received": 1000,
        "change_due": 0,
        "currency": "SYP",
        "exchange_rate": 1,
    }


def seed_vault(vault: Path, order_count: int) -> None:
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "backups").mkdir()
    data = {
        "menu": {"اختبار": [{
            "id": 1, "name": "صنف اختبار", "price": 1000, "image": "",
            "barcode": "", "modifiers": [], "combo_items": [],
            "kitchen_station": "main", "unit": "قطعة", "offer_id": None,
            "include_in_daily_totals": True,
        }]},
        "orders": [synthetic_order(i) for i in range(order_count)],
        "orders_archive": [], "shifts": [], "log": [], "cash_movements": [],
        "payment_movements": [], "print_log": [], "settings": {
            "currency": "SYP", "printer": {
                "auto_print_receipt": False, "auto_print_kitchen": False,
                "printer_name": "", "connection_mode": "windows",
            },
        },
    }
    (vault / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def timed(label: str, fn: Callable[[], Any], repeats: int) -> dict[str, Any]:
    samples: list[float] = []
    last: Any = None
    for _ in range(repeats):
        started = time.perf_counter()
        last = fn()
        samples.append((time.perf_counter() - started) * 1000)
    return {
        "label": label,
        "samples_ms": [round(value, 3) for value in samples],
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
        "result": last,
    }


def child_run(size: int, repeats: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix=f"caesar-prp-{size}-") as temp:
        vault = Path(temp)
        seed_vault(vault, size)
        os.environ["CAESAR_VAULT_DIR"] = str(vault)
        sys.path.insert(0, str(ROOT))
        from app import server  # imported only after the isolated Vault is selected

        client = server.app.test_client()
        with client.session_transaction() as session:
            session["username"] = "bench"
            session["role"] = "manager"
            session["screen_locked"] = False

        # Warm up initialization/hydration before measuring steady-state reads.
        warm = server.load()
        order_for_print = warm.get("orders", [])[-1] or warm.get("orders_archive", [])[-1]

        measures: list[dict[str, Any]] = []

        def add_product() -> int:
            response = client.post("/api/product", json={
                "category": "اختبار", "id": 100000 + int(time.time_ns() % 100000),
                "name": "صنف قياس", "price": 1234,
            })
            return response.status_code

        def create_order() -> int:
            response = client.post("/api/orders", json={
                "items": [{"id": 1, "quantity": 1}],
                "payment": "نقدي", "cash_received": 1000, "type": "سفري",
            })
            return response.status_code

        measures.append(timed("add_product_api", add_product, max(1, min(repeats, 3))))
        measures.append(timed("create_order_api", create_order, max(1, min(repeats, 3))))

        def save_state() -> str:
            state = server.load()
            state.setdefault("settings", {})["bench_marker"] = str(time.time_ns())
            server.save(state)
            return "ok"

        measures.append(timed("save", save_state, max(1, min(repeats, 3))))

        def periodic_backup_enqueue() -> str:
            # Force a real periodic-backup decision for every sample. The
            # implementation under test may enqueue the write in the background.
            server._last_backup_at = 0.0
            server._last_backup_date = ""
            server.backup(force=False)
            return "enqueued"

        measures.append(timed("backup_periodic", periodic_backup_enqueue, max(1, min(repeats, 3))))
        measures.append(timed("backup_force", lambda: server.backup(force=True) or "ok", max(1, min(repeats, 3))))
        measures.append(timed("api_menu", lambda: client.get("/api/menu").status_code, repeats))
        measures.append(timed("api_orders_page_200", lambda: client.get("/api/orders?limit=200&offset=0").status_code, repeats))
        measures.append(timed("api_orders_page_200_offset", lambda: client.get(f"/api/orders?limit=200&offset={max(0, size - 200)}").status_code, repeats))
        measures.append(timed("api_orders_full_list", lambda: client.get("/api/orders").status_code, max(1, min(repeats, 2))))

        def print_simulation() -> int:
            state = server.load()
            order = state.get("orders", [])[-1] or state.get("orders_archive", [])[-1]
            text = server.thermal_receipt_structured(state, order)
            payload = server.render_escpos_raster_payload_for_printer(text, {
                "paper_width": 80, "font_size": "medium", "logo_data": "",
                "print_density": 80, "print_quality": "normal",
            })
            return len(payload)

        measures.append(timed("print_simulation_raster", print_simulation, max(1, min(repeats, 3))))

        clean = []
        for item in measures:
            clean.append({k: v for k, v in item.items() if k != "result"})
        return {
            "orders": size,
            "python": sys.version.split()[0],
            "vault": "temporary",
            "measurements": clean,
            "slowest_median": max(clean, key=lambda row: row["median_ms"])["label"],
        }


def render_markdown(rows: list[dict[str, Any]]) -> str:
    labels = {item["label"] for row in rows for item in row["measurements"]}
    lines = [
        "# PR-P baseline performance benchmark",
        "",
        "> Synthetic data only. Each run used a fresh temporary `CAESAR_VAULT_DIR`; no customer Vault was opened.",
        "",
        "| Operation | 500 orders (ms) | 5,000 orders (ms) | 50,000 orders (ms) |",
        "|---|---:|---:|---:|",
    ]
    by_size = {row["orders"]: {m["label"]: m for m in row["measurements"]} for row in rows}
    for label in sorted(labels):
        values = [by_size.get(size, {}).get(label, {}).get("median_ms", "—") for size in (500, 5000, 50000)]
        lines.append(f"| `{label}` | {values[0]} | {values[1]} | {values[2]} |")
    lines.extend(["", "Slowest operation by median:"])
    for row in rows:
        lines.append(f"- {row['orders']:,} orders: `{row['slowest_median']}`")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[500, 5000, 50000])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--child", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.child is not None:
        result = child_run(args.child, max(1, args.repeats))
        print(json.dumps(result, ensure_ascii=False))
        return 0

    results: list[dict[str, Any]] = []
    for size in args.sizes:
        command = [sys.executable, str(Path(__file__).resolve()), "--child", str(size), "--repeats", str(args.repeats)]
        completed = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
        try:
            results.append(json.loads(completed.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError) as exc:
            raise RuntimeError(f"benchmark child produced invalid output for {size}: {completed.stdout[-2000:]}") from exc

    output_dir = ROOT / "tools" / "results"
    output_dir.mkdir(exist_ok=True)
    (output_dir / "pr-p-baseline.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "pr-p-baseline.md").write_text(render_markdown(results), encoding="utf-8")
    print(render_markdown(results))
    print(f"JSON: {output_dir / 'pr-p-baseline.json'}")
    print(f"Markdown: {output_dir / 'pr-p-baseline.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
