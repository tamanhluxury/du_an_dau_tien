"""Khám phá tab 'Việt Nam' trên trang TOP live: request nào được gửi, cấu trúc DOM của một thẻ phòng."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parent.parent / "reports" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
    page.goto("https://www.bigo.tv/vi/show/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)

    # Các tab quốc gia hiển thị cạnh tiêu đề TOP live
    tabs = page.get_by_text("Việt Nam", exact=True)
    print("số phần tử 'Việt Nam':", tabs.count())
    for i in range(tabs.count()):
        el = tabs.nth(i)
        print(i, el.evaluate("e => e.outerHTML.slice(0, 300)"))
        print("   parent:", el.evaluate("e => e.parentElement.outerHTML.slice(0, 600)"))

    calls = []
    page.on("request", lambda r: calls.append((r.method, r.url, r.post_data)) if "ta.bigo.tv" in r.url else None)
    tabs.first.click()
    page.wait_for_timeout(6000)
    print("\nrequest sau khi bấm Việt Nam:")
    for m, u, d in calls:
        if "support-json" in u or "comet" in u: continue
        print("  ", m, u[:200], (d or "")[:200])

    # cấu trúc thẻ phòng: tìm link dạng /vi/<số>
    cards = page.eval_on_selector_all('a[href*="/vi/"]',
        "els => els.filter(e => /\\/vi\\/\\d+$/.test(e.getAttribute('href') || e.href)).slice(0, 2).map(e => e.outerHTML)")
    print("\nHTML thẻ phòng đầu tiên:\n", cards[0][:3000] if cards else "KHÔNG THẤY")
    (EVID / "vn_card_sample.html").write_text("\n\n".join(cards), encoding="utf-8")
    page.screenshot(path=str(EVID / "vn_tab_top.png"))
    b.close()
