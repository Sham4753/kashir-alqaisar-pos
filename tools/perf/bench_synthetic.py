#!/usr/bin/env python3
"""Synthetic-only benchmark for CAESAR POS; never opens a real CAESAR_Vault."""
from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_IMAGE_SIZES = (150 * 1024, 600 * 1024, 1536 * 1024)


def product(index: int, image_mode: str, image_size: int, images_dir: Path) -> dict[str, Any]:
    filename = f"product_{index:03d}.webp"
    raw = (b"RIFF" + bytes((index % 251 for _ in range(max(0, image_size - 4)))))
    if image_mode == "base64":
        image = "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")
    else:
        images_dir.mkdir(parents=True, exist_ok=True)
        (images_dir / filename).write_bytes(raw)
        image = filename
    return {
        "id": index, "name": f"صنف تجريبي {index:03d}", "price": 1000 + index,
        "image": image, "image_url": "", "barcode": f"880000{index:06d}",
        "modifiers": [], "combo_items": [], "kitchen_station": "main",
        "unit": "قطعة", "offer_id": None, "include_in_daily_totals": True,
    }


def order(index: int) -> dict[str, Any]:
    product_id = (index % 300) + 1
    return {
        "id": f"ORD-{index + 1:06d}", "daily_no": index + 1,
        "timestamp": f"2026-12-{1 + (index % 20):02d}T12:00:00",
        "items": [{"id": product_id, "product_id": product_id,
                   "name": f"صنف تجريبي {product_id:03d}", "price": 1000 + product_id,
                   "quantity": 1, "modifiers": []}],
        "subtotal": 1000, "discount_pct": 0, "discount_amount": 0,
        "discount_total": 0, "rounding_adjustment": 0, "total": 1000,
        "type": "سفري", "note": "", "customer": "", "customer_phone": "",
        "table": "", "cashier_name": "bench", "kitchen_status": "new",
        "kitchen_release": "now", "payment": "نقدي", "cash_amount": 1000,
        "card_amount": 0, "sham_cash_amount": 0, "sham_cash_reference": "",
        "cash_received": 1000, "change_due": 0, "currency": "SYP", "exchange_rate": 1,
    }


def seed(vault: Path, image_mode: str, image_size: int, order_count: int) -> dict[str, int]:
    images_dir = vault / "images"
    materials = [{"id": i, "name": f"مادة تجريبية {i:02d}", "unit": "كغ",
                  "stock": 1000 + i, "low_stock_threshold": 50} for i in range(1, 26)]
    purchases = [{"id": f"PUR-{i:04d}", "date": "2026-12-10", "material_id": (i % 25) + 1,
                  "amount": 50000 + i, "paid_amount": 25000, "quantity": 100, "unit": "كغ"}
                 for i in range(1, 101)]
    movements = [{"id": f"MOV-{i:05d}", "material": f"مادة تجريبية {(i % 25) + 1:02d}",
                  "quantity": (-1 if i % 2 else 1) * i,
                  "movement_type": "purchase" if i % 2 == 0 else "consumption",
                  "timestamp": "2026-12-10T12:00:00", "unit": "كغ"} for i in range(1, 501)]
    data = {
        "menu": {"قسم تجريبي": [product(i, image_mode, image_size, images_dir) for i in range(1, 301)]},
        "orders": [order(i) for i in range(order_count)], "orders_archive": [], "shifts": [],
        "log": [], "cash_movements": [], "payment_movements": [], "print_log": [],
        "materials": materials, "inventory": copy.deepcopy(materials),
        "inventory_movements": movements, "purchases": purchases, "expenses": purchases,
        "settings": {"currency": "SYP", "restaurant": {"name": "مطعم تجريبي فقط"},
                     "commercial": {"setup_completed": True, "machine_id": "SYNTHETIC",
                                    "license_id": "SYNTHETIC", "license_key": "SYNTHETIC"},
                     "features": {"reports": True},
                     "printer": {"auto_print_receipt": False, "auto_print_kitchen": False},
                     "telegram_backup": {"enabled": False}},
        "users": [{"username": "bench", "role": "manager", "password_hash": ""}],
    }
    vault.mkdir(parents=True, exist_ok=True)
    (vault / "backups").mkdir()
    (vault / "data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"products": 300, "orders": order_count, "materials": 25, "purchases": 100, "movements": 500,
            "image_size_bytes": image_size, "image_total_raw_bytes": image_size * 300}


def timed(fn, repeats: int = 3) -> dict[str, Any]:
    samples = []
    last = None
    for _ in range(repeats):
        started = time.perf_counter()
        last = fn()
        samples.append((time.perf_counter() - started) * 1000)
    return {"samples_ms": [round(value, 2) for value in samples],
            "median_ms": round(statistics.median(samples), 2),
            "response_bytes": last if isinstance(last, int) else None}


def run_child(image_mode: str, image_size: int, order_count: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="caesar-synthetic-") as temp:
        vault = Path(temp)
        counts = seed(vault, image_mode, image_size, order_count)
        os.environ["CAESAR_VAULT_DIR"] = str(vault)
        optional_deps = os.environ.get("CAESAR_BENCH_DEPS", "").strip()
        if optional_deps:
            sys.path.insert(0, optional_deps)
        sys.path.insert(0, str(ROOT))
        from app import server

        # Synthetic-only bypass. No real license or token is read.
        server.installation_license_valid = lambda data: True
        client = server.app.test_client()
        with client.session_transaction() as session:
            session.update(username="bench", role="manager", screen_locked=False)
        server.load()

        def request_bytes(path: str, method: str = "get", **kwargs: Any) -> int:
            response = getattr(client, method)(path, **kwargs)
            return len(response.data)

        atomic_records: list[dict[str, Any]] = []
        fsync_records: list[dict[str, Any]] = []
        connection_records: list[dict[str, Any]] = []
        active_atomic_path = [""]
        original_atomic = server.atomic_write_json
        original_fsync = server.os.fsync
        original_db_connect = server.db_connect

        def measured_atomic(path: str, data: Any) -> None:
            started = time.perf_counter()
            active_atomic_path[0] = str(path)
            try:
                original_atomic(path, data)
            finally:
                elapsed = (time.perf_counter() - started) * 1000
                atomic_records.append({"path": str(path), "elapsed_ms": round(elapsed, 2)})
                active_atomic_path[0] = ""

        def measured_fsync(fd: int) -> None:
            started = time.perf_counter()
            try:
                original_fsync(fd)
            finally:
                fsync_records.append({"path": active_atomic_path[0],
                                      "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)})

        class TimedConnection:
            def __init__(self, connection: Any) -> None:
                self._connection = connection
                self.started = time.perf_counter()

            def __getattr__(self, name: str) -> Any:
                return getattr(self._connection, name)

            def close(self) -> None:
                try:
                    self._connection.close()
                finally:
                    connection_records.append({"elapsed_ms": round((time.perf_counter() - self.started) * 1000, 2)})

        def measured_db_connect() -> TimedConnection:
            return TimedConnection(original_db_connect())

        server.atomic_write_json = measured_atomic
        server.os.fsync = measured_fsync
        server.db_connect = measured_db_connect

        def save_breakdown() -> dict[str, Any]:
            atomic_records.clear(); fsync_records.clear(); connection_records.clear()
            data = server.load()
            data.setdefault("settings", {})["bench_marker"] = str(time.time_ns())
            started = time.perf_counter()
            server.save(data)
            total = (time.perf_counter() - started) * 1000
            data_writes = [row["elapsed_ms"] for row in atomic_records if row["path"].endswith("data.json")]
            flash_writes = [row["elapsed_ms"] for row in atomic_records if row["path"].endswith("data_backup.json")]
            sqlite_session = sum(row["elapsed_ms"] for row in connection_records)
            fsync_total = sum(row["elapsed_ms"] for row in fsync_records)
            return {"total_save_ms": round(total, 2), "sqlite_connection_ms": round(sqlite_session, 2),
                    "data_json_atomic_ms": round(sum(data_writes), 2),
                    "flash_snapshot_atomic_ms": round(sum(flash_writes), 2),
                    "fsync_ms": round(fsync_total, 2), "fsync_count": len(fsync_records),
                    "atomic_writes": atomic_records.copy()}

        save_components = [save_breakdown() for _ in range(3)]
        save_calls: list[dict[str, Any]] = []
        original_save = server.save

        def measured_save(data: Any, changed_order_ids: Any = None) -> None:
            started = time.perf_counter()
            before = len(atomic_records)
            original_save(data, changed_order_ids)
            save_calls.append({"elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                               "atomic_writes": atomic_records[before:]})

        server.save = measured_save
        started = time.perf_counter()
        response = client.post("/api/orders", json={"items": [{"product_id": 1, "quantity": 1}],
                                                     "payment": "نقدي", "cash_received": 1001,
                                                     "type": "سفري"})
        post_order_ms = (time.perf_counter() - started) * 1000
        server.save = original_save

        def clean_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
            return [{key: value for key, value in row.items() if key != "atomic_writes"} for row in records]

        measurements = {
            "load": timed(lambda: len(json.dumps(server.load(), ensure_ascii=False)), 3),
            "menu": timed(lambda: request_bytes("/api/menu"), 3),
            "orders_page": timed(lambda: request_bytes("/api/orders?limit=200&offset=0"), 3),
            "save_order": {"status_code": response.status_code, "total_ms": round(post_order_ms, 2),
                           "save_call_count": len(save_calls), "save_calls": clean_records(save_calls)},
        }
        sizes = {"data_json_bytes": (vault / "data.json").stat().st_size,
                 "sqlite_bytes": (vault / "caesar.sqlite3").stat().st_size if (vault / "caesar.sqlite3").exists() else 0}
        return {"image_mode": image_mode, "image_size_bytes": image_size, "counts": counts,
                "measurements": measurements, "save_components": save_components, "sizes": sizes}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--image-mode", choices=("base64", "external"), default="base64", help=argparse.SUPPRESS)
    parser.add_argument("--image-size", type=int, default=150 * 1024, help=argparse.SUPPRESS)
    parser.add_argument("--orders", type=int, default=50000)
    args = parser.parse_args()
    if args.child:
        print(json.dumps(run_child(args.image_mode, args.image_size, args.orders), ensure_ascii=False))
        return 0
    results = []
    for image_mode in ("base64", "external"):
        for image_size in DEFAULT_IMAGE_SIZES:
            print(f"running mode={image_mode} image_size={image_size}", file=sys.stderr, flush=True)
            command = [sys.executable, str(Path(__file__).resolve()), "--child", "--image-mode", image_mode,
                       "--image-size", str(image_size), "--orders", str(args.orders)]
            completed = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
            results.append(json.loads(completed.stdout.strip().splitlines()[-1]))
    print(json.dumps({"orders": args.orders, "scenarios": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
