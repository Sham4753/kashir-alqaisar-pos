"""Desktop POS cart layout smoke test; uses only synthetic API responses."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "tests" / "artifacts"
PRODUCTS = [{"id": f"fixture-{i}", "name": f"صنف تجريبي {i}", "price": i * 1000, "available": True} for i in range(1, 7)]


def serve():
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT / "app"), **kwargs)
        def log_message(self, *_args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def api_payload(url):
    if url.endswith("/api/auth/me"):
        return {"role": "manager", "username": "fixture-manager", "locked": False}
    if url.endswith("/api/menu"):
        return {"عام": PRODUCTS}
    if url.endswith("/api/restaurant/identity"):
        return {"name": "مطعم تجريبي", "currency": "SYP"}
    if url.endswith("/api/settings/features"):
        return {"kitchen": True, "tables": True, "delivery": True, "customers": True}
    if url.endswith("/api/settings/cashier-rounding-limit"):
        return {"limit": 5}
    if url.endswith("/api/dashboard/counters"):
        return {"orders": 0, "ready": 0, "sales": 0}
    if url.endswith("/api/delivery/orders"):
        return {"orders": []}
    if url.endswith("/api/held-orders"):
        return {"held_orders": []}
    if "/api/suppliers/due-invoices" in url:
        return {"invoices": []}
    return {}


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    server = serve()
    try:
        with sync_playwright() as pw:
            executable = "/usr/bin/chromium" if Path("/usr/bin/chromium").exists() else None
            browser = pw.chromium.launch(headless=True, executable_path=executable, args=["--no-sandbox"]) if executable else pw.chromium.launch(headless=True)
            try:
                for width, height in ((1366, 768), (1920, 1080)):
                    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
                    def mock(route):
                        route.fulfill(status=200, content_type="application/json", body=__import__("json").dumps(api_payload(route.request.url), ensure_ascii=False))
                    page.route("**/api/**", mock)
                    page.goto(f"http://127.0.0.1:{server.server_port}/index.html", wait_until="networkidle")
                    page.locator(".product-card").nth(0).wait_for()
                    for i in range(6):
                        page.locator(".product-card").nth(i).click()
                    page.locator("#cart .cart-item").nth(5).wait_for()
                    assert page.locator("#cart .cart-item").count() == 6
                    assert page.locator("#total").is_visible()
                    assert page.locator("#checkoutButton").is_visible()
                    assert page.locator("#checkoutButton").is_enabled()
                    assert page.locator("[data-caesar-navigation]").count() == 0
                    assert page.locator(".order-panel").evaluate("el => getComputedStyle(el).height") in (f"{height}px", "100dvh")
                    assert page.locator("body").evaluate("el => el.scrollHeight <= window.innerHeight")
                    page.screenshot(path=str(ARTIFACTS / f"pos-cart-{width}x{height}.png"), full_page=False)
                    page.close()
                for name in ("shift.html", "employees.html"):
                    text = (ROOT / "app" / name).read_text()
                    assert "data-caesar-navigation" in text and "/navigation.css" in text and "/navigation.js" in text
            finally:
                browser.close()
    finally:
        server.shutdown()
    print("POS cart layout Playwright check: ok")


if __name__ == "__main__":
    main()
