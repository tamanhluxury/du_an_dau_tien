"""Đọc phản hồi JSON mà chính trang TOP live (tab Việt Nam) nhận, để biết tên trường của con số trên thẻ
và trường quốc gia. Chỉ quan sát traffic của trang, không tự gọi API. Sau đó mở 2 phòng để xem nhãn số người xem."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parent.parent / "reports" / "evidence"
sys.stdout.reconfigure(encoding="utf-8")

bodies = []
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
    page.on("response", lambda r: bodies.append(r) if "vedioList" in r.url and "tabType=VN" in r.url else None)
    page.goto("https://www.bigo.tv/vi/show/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(5000)
    page.locator('.first-few-list button.country-item[title="Việt Nam"]').click()
    page.wait_for_timeout(5000)
    j = bodies[0].json()
    (EVID / "vn_page_response_sample.json").write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
    items = j.get("data") if isinstance(j.get("data"), list) else None
    print("top-level keys:", list(j.keys()), "| items:", len(items) if items else j.get("data"))
    if items:
        print("item keys:", sorted(items[0].keys()))
        for it in items[:5]:
            print({k: it.get(k) for k in it if not isinstance(it.get(k), (dict, list)) and k not in ("cover_l", "cover_m", "data1", "data2", "data3", "data4", "data5")})
    # so sánh với DOM
    dom = page.eval_on_selector_all("a:has(.viewer-num)", """els => els.slice(0,5).map(e => ({
        href: e.getAttribute('href'), nick: e.querySelector('.name-box')?.innerText.trim(),
        viewers: e.querySelector('.viewer-num')?.innerText.trim()}))""")
    print("DOM:", dom)

    # mở 2 phòng: xem nhãn/ngữ cảnh của con số người xem trên trang phòng
    for d in dom[:2]:
        rp = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
        rp.goto("https://www.bigo.tv" + d["href"], wait_until="domcontentloaded", timeout=60000)
        rp.wait_for_timeout(8000)
        txt = rp.evaluate("""() => [...document.querySelectorAll('[class*=view], [class*=audience], [class*=online], [class*=count], [class*=num]')]
                              .map(e => e.className + ' :: ' + e.innerText.trim().slice(0,60)).filter(s => /\\d/.test(s)).slice(0,15)""")
        print("\nphòng", d["href"], "| thẻ ghi", d["viewers"], "| URL cuối:", rp.url)
        for t in txt: print("   ", t)
        rp.screenshot(path=str(EVID / f"room_{d['href'].rsplit('/',1)[-1]}.png"))
        rp.close()
    b.close()
