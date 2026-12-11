"""Thử nghiệm CLIP – bước 1: lấy ảnh bìa của N phòng nữ đông người xem nhất trong tab Việt Nam.
Thông tin phòng (giới tính, ảnh bìa, tiêu đề) đọc thụ động từ dữ liệu chính trang nhận; ảnh tải như trình duyệt.
Chạy: python experiments/clip_test/fetch_covers.py [N]
"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "data"
(OUT / "covers").mkdir(parents=True, exist_ok=True)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
sys.stdout.reconfigure(encoding="utf-8")

items = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
    def on_resp(r):
        if "vedioList" in r.url and "tabType=VN" in r.url:
            try:
                for it in r.json()["data"]["data"]:
                    items[it["bigo_id"]] = it
            except Exception:
                pass
    page.on("response", on_resp)
    page.goto("https://www.bigo.tv/vi/show/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector('.first-few-list button.country-item[title="Việt Nam"]', timeout=30000)
    page.wait_for_timeout(2000)
    page.locator('.first-few-list button.country-item[title="Việt Nam"]').click()
    page.wait_for_timeout(4000)
    for _ in range(8):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(2500)

    fem = sorted((it for it in items.values() if str((it.get("data2") or {}).get("gender")) == "1"),
                 key=lambda it: it["user_count"], reverse=True)[:N]
    chosen = []
    for it in fem:
        f = OUT / "covers" / f"{it['bigo_id']}.webp"
        r = page.request.get(it["cover_l"])
        if r.ok:
            f.write_bytes(r.body())
        chosen.append({"bigo_id": it["bigo_id"], "nickname": it["nick_name"], "title": it["room_topic"],
                       "viewers": it["user_count"], "cover": str(f) if r.ok else None})
        print(it["user_count"], it["bigo_id"], it["nick_name"], "|", it["room_topic"], "| cover", r.status)
    b.close()
(OUT / "chosen.json").write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(items), "phòng trong tab VN;", len(chosen), "phòng nữ được chọn")
