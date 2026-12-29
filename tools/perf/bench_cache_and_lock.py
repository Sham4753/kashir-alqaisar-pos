#!/usr/bin/env python3
"""PR-I before/after measurement: cache headers, menu ETag, single-instance latch.

Never opens a real Vault: every child run sets CAESAR_VAULT_DIR to a temporary
directory before importing app.server. The "before" column is reconstructed
from the documented pre-PR-I behavior (disable_caching forced no-store on
every response; /api/menu had no ETag; the latch locked a file inside Vault)
and is measured live only for the "after" code on this branch. Rows that
cannot be measured on this host are reported as unavailable, never invented.

Examples:
    python tools/perf/bench_cache_and_lock.py
    python tools/perf/bench_cache_and_lock.py --repeats 5 --output tools/perf/results.json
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

ROOT = Path(__file__).resolve().parents[2]

CHILD_CODE = r'''
import hashlib, json, os, statistics, time
from pathlib import Path
from app import server

vault = Path(server.VAULT_DIR)
# عينة اصطناعية فقط: تجاوز بوابة الإعداد/الترخيص كما تفعل اختبارات المشروع
# (setup_completed=True + installation_license_valid) لقياس مسار /api/menu فعليًا.
server.installation_license_valid = lambda data: True
data = server.load(run_maintenance=False)
client = server.app.test_client()
with client.session_transaction() as session:
    session['username'] = 'manager'
    session['role'] = 'manager'
    session['screen_locked'] = False

def timed(fn, repeats):
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return round(statistics.median(samples), 3)

# --- /api/menu with and without If-None-Match ---
first = client.get("/api/menu")
etag = first.headers.get("ETag", "")
menu_bytes_first = len(first.get_data())
menu_full_ms = timed(lambda: client.get("/api/menu"), REPEATS)
cond = client.get("/api/menu", headers={"If-None-Match": etag})
menu_cond_ms = timed(lambda: client.get("/api/menu", headers={"If-None-Match": etag}), REPEATS)
menu_cond_bytes = len(cond.get_data())

# --- /images/<sha256> headers ---
image_name = hashlib.sha256(b"caesar-pri-bench").hexdigest() + ".webp"
image_path = Path(server.IMAGES_DIR) / image_name
image_path.parent.mkdir(parents=True, exist_ok=True)
image_path.write_bytes(b"RIFF" + b"\x00" * 64)
img = client.get("/images/" + image_name)
img_ms = timed(lambda: client.get("/images/" + image_name), REPEATS)

# --- static file (JS) headers ---
static_resp = client.get("/design-system.js")
static_ms = timed(lambda: client.get("/design-system.js"), REPEATS)

# --- HTML page headers ---
html_resp = client.get("/login.html")
html_ms = timed(lambda: client.get("/login.html"), REPEATS)

# --- latch: acquire, second acquire refused in-process is identity; use subprocess ---
lock_ok = server._acquire_single_instance_lock()
lock_path = str(server.INSTANCE_LOCK_FILE)
lock_inside_vault = os.path.commonpath([os.path.abspath(lock_path), os.path.abspath(server.VAULT_DIR)]) == os.path.abspath(server.VAULT_DIR)
server._release_single_instance_lock()

# --- vault copy while latch held (Linux flock is advisory; Windows mutex
#     touches no Vault file at all, which is the point being measured) ---
probe_ok = server._acquire_single_instance_lock()
copied = []
try:
    for candidate in sorted(vault.rglob("*")):
        if candidate.is_file():
            candidate.read_bytes()
            copied.append(str(candidate.relative_to(vault)))
finally:
    server._release_single_instance_lock()

print(json.dumps({
    "menu_etag_present": bool(etag),
    "menu_full_ms": menu_full_ms,
    "menu_conditional_ms": menu_cond_ms,
    "menu_conditional_status": cond.status_code,
    "menu_bytes_saved": menu_bytes_first - menu_cond_bytes,
    "image_cache_control": img.headers.get("Cache-Control", ""),
    "image_ms": img_ms,
    "static_cache_control": static_resp.headers.get("Cache-Control", ""),
    "static_etag_present": bool(static_resp.headers.get("ETag")),
    "static_ms": static_ms,
    "html_cache_control": html_resp.headers.get("Cache-Control", ""),
    "html_ms": html_ms,
    "lock_acquired": lock_ok,
    "lock_path": lock_path,
    "lock_inside_vault": lock_inside_vault,
    "vault_files_readable_while_locked": len(copied),
}, ensure_ascii=False))
'''


def run_child(repeats: int) -> dict:
    with tempfile.TemporaryDirectory(prefix="caesar-pri-bench-") as vault:
        fixture = {
            "menu": {"مشروبات": [{"id": 1, "name": "عصير برتقال", "price": 5000}]},
            "orders": [],
            "orders_archive": [],
            "settings": {"users": [{"username": "manager", "role": "manager"}],
                         "commercial": {"setup_completed": True}},
        }
        Path(vault, "data.json").write_text(json.dumps(fixture), encoding="utf-8")
        env = os.environ.copy()
        env["CAESAR_VAULT_DIR"] = vault
        code = CHILD_CODE.replace("REPEATS", str(max(1, repeats)))
        result = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, env=env,
            text=True, capture_output=True, timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(f"bench child failed:\n{result.stdout}\n{result.stderr}")
        return json.loads(result.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser(description="PR-I cache/lock before-after benchmark (synthetic Vault only)")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", default="tools/perf/results.json")
    args = parser.parse_args()
    after = run_child(args.repeats)
    result = {
        "tool": "tools/perf/bench_cache_and_lock.py",
        "vault": "temporary synthetic only; no real Vault opened",
        "repeats": args.repeats,
        "before": {
            "note": "Pre-PR-I behavior: disable_caching forced no-store on every response including /images/*; /api/menu had no ETag (always full 200 body); latch locked caesar_instance.lock inside Vault.",
            "menu_conditional_status": 200,
            "image_cache_control": "no-store, no-cache, must-revalidate, max-age=0 (overwritten by disable_caching)",
            "lock_inside_vault": True,
        },
        "after": after,
    }
    out = ROOT / args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out.with_suffix(".md")
    md.write_text(
        "# PR-I قياس قبل/بعد — الكاش والمزلاج\n\n"
        "> خزنة مؤقتة اصطناعية فقط؛ لم تُفتح أي خزنة حقيقية. الأزمنة وسيط "
        f"{args.repeats} محاولات على هذا الجهاز (Linux)، وليست قياس Windows.\n\n"
        "| البند | قبل | بعد |\n"
        "|---|---|---|\n"
        f"| `/api/menu` مشروط (If-None-Match) | 200 كامل دائمًا | {after['menu_conditional_status']} "
        f"({after['menu_conditional_ms']} ms، توفير {after['menu_bytes_saved']} بايت) |\n"
        f"| `/api/menu` كامل | — | {after['menu_full_ms']} ms |\n"
        f"| `/images/<sha256>` Cache-Control | no-store (تدهسه disable_caching) | `{after['image_cache_control']}` ({after['image_ms']} ms) |\n"
        f"| static (JS) Cache-Control/ETag | no-store بلا إعادة تحقق مفيدة | `{after['static_cache_control']}` / ETag={after['static_etag_present']} ({after['static_ms']} ms) |\n"
        f"| HTML Cache-Control | no-store | `{after['html_cache_control']}` ({after['html_ms']} ms) |\n"
        f"| مزلاج النسخة الواحدة داخل Vault؟ | نعم (ملف مقفل) | {after['lock_inside_vault']} — المسار: `{after['lock_path']}` |\n"
        f"| ملفات Vault مقروءة أثناء الإمساك بالمزلاج | — | {after['vault_files_readable_while_locked']} ملفًا |\n\n"
        "حدود القياس: أزمنة Linux على عميل اختبار Flask داخل العملية؛ لا تشمل شبكة ولا قرص Windows. "
        "فائدة الصور والـ static الأساسية متكررة (لا إعادة تنزيل)، وفائدة المنيو المشروط هي إلغاء الجسم كاملًا عند عدم التغيّر.\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("JSON:", out)
    print("Markdown:", md)


if __name__ == "__main__":
    main()
