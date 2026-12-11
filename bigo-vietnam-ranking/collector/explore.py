"""Bước khám phá: mở bigo.tv, chụp màn hình, liệt kê link điều hướng và các request JSON mà trang tự gửi.

Chạy: python collector/explore.py [url ...]
Kết quả: reports/evidence/explore_<tên>.png / .json
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parent.parent / "reports" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)

def slug(url):
    return re.sub(r"[^a-zA-Z0-9]+", "_", url.split("//", 1)[-1]).strip("_")[:60] or "root"

def explore(page, url):
    calls = []
    def on_response(r):
        ct = r.headers.get("content-type", "")
        if "json" in ct or "/official_website/" in r.url:
            calls.append({"url": r.url, "status": r.status, "method": r.request.method, "content_type": ct})
    page.on("response", on_response)
    t = time.time()
    resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(3000)
    elapsed = time.time() - t
    name = slug(url)
    page.screenshot(path=str(EVID / f"explore_{name}.png"), full_page=True)
    links = page.eval_on_selector_all("a[href]", "els => els.map(e => ({text: e.innerText.trim().slice(0,60), href: e.href}))")
    out = {"requested_url": url, "final_url": page.url, "title": page.title(),
           "http_status": resp.status if resp else None, "load_seconds": round(elapsed, 2),
           "links": links, "network_json": calls}
    (EVID / f"explore_{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    page.remove_listener("response", on_response)
    return out

if __name__ == "__main__":
    urls = sys.argv[1:] or ["https://www.bigo.tv/"]
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
        for u in urls:
            o = explore(page, u)
            print(f"== {u} -> {o['final_url']} [{o['http_status']}] '{o['title']}' {o['load_seconds']}s")
            seen = set()
            for l in o["links"]:
                if l["href"] in seen: continue
                seen.add(l["href"])
            print("  links:", len(o["links"]), "unique:", len(seen))
            print("  json calls:")
            for c in o["network_json"]:
                print("   ", c["status"], c["method"], c["url"][:150])
        b.close()
