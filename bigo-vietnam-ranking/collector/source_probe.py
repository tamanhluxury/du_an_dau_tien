"""Milestone 1 – kiểm chứng nguồn: tab 'Việt Nam' trong mục TOP live của https://www.bigo.tv/vi/show/

Một lần chạy:
  1. Mở trang, bấm tab Việt Nam, cuộn tới khi danh sách không dài thêm (tối đa MAX_SCROLLS lần).
  2. Đọc mọi thẻ phòng từ DOM (selector bên dưới), kiểm tra từng trường.
  3. Tải lại trang, đọc lại danh sách đầu, so số người xem của cùng phòng (kiểm tra có giảm không:
     nếu có thì đây không phải số lượt xem cộng dồn).
Đồng thời ghi lại (chỉ quan sát) số mục mỗi lần trang tự tải thêm, để biết nguồn có cạn hay không.

Chạy: python collector/source_probe.py
Kết quả: reports/evidence/run_<thời gian>.json, run_<thời gian>_*.png, probe.log
"""
import json, logging, re, sys, time, datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EVID = ROOT / "reports" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(EVID / "probe.log", encoding="utf-8"), logging.StreamHandler(sys.stdout)])
log = logging.getLogger("probe")

SOURCE_URL = "https://www.bigo.tv/vi/show/"
SEL_VN_TAB = '.first-few-list button.country-item[title="Việt Nam"]'
SEL_CARD = "a:has(.viewer-num)"
MAX_SCROLLS, STALL_LIMIT = 40, 4
TZ = datetime.timezone(datetime.timedelta(hours=7))

READ_CARDS = """els => els.map(e => ({
    href: e.getAttribute('href'),
    title_attr: e.getAttribute('title'),
    nickname: (e.querySelector('.name-box')?.innerText || '').trim(),
    room_name: (e.querySelector('.room-name')?.innerText || '').trim(),
    viewers_text: (e.querySelector('.viewer-num')?.innerText || '').trim(),
    avatar_style: e.querySelector('.room-avatar')?.getAttribute('style') || ''
}))"""


def open_vn(page, fetches):
    t = time.time()
    resp = page.goto(SOURCE_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_selector(SEL_VN_TAB, timeout=30000)
    page.wait_for_timeout(2000)
    page.locator(SEL_VN_TAB).click()
    page.wait_for_function(f"() => document.querySelectorAll('{SEL_CARD}').length > 0", timeout=30000)
    page.wait_for_timeout(3000)
    return resp.status if resp else None, round(time.time() - t, 2)


def normalize(c, collected_at):
    errs = []
    m = re.fullmatch(r"/vi/(\d+)", c["href"] or "")
    bigo_id = m.group(1) if m else None
    if not bigo_id: errs.append("href_khong_dung_dang")
    v = c["viewers_text"].replace(",", "").replace(".", "")
    viewers = int(v) if v.isdigit() else None
    if viewers is None: errs.append("viewers_khong_phai_so")
    if not c["nickname"]: errs.append("thieu_nickname")
    a = re.search(r'url\("?([^")]+)', c["avatar_style"])
    return {"platform": "bigo", "region_tab": "VN", "bigo_id": bigo_id, "nickname": c["nickname"] or None,
            "avatar_url": a.group(1) if a else None,
            "room_url": f"https://www.bigo.tv/{bigo_id}" if bigo_id else None,
            "viewers": viewers, "viewers_raw": c["viewers_text"], "collected_at": collected_at, "errors": errs}


def main():
    started = datetime.datetime.now(TZ)
    tag = started.strftime("%Y%m%d-%H%M%S")
    run = {"source_url": SOURCE_URL, "selectors": {"vn_tab": SEL_VN_TAB, "card": SEL_CARD,
           "nickname": ".name-box", "viewers": ".viewer-num", "avatar": ".room-avatar (background-image)",
           "id": "href /vi/<bigo_id>"}, "started_at": started.isoformat(), "errors": []}
    fetches = []   # quan sát: mỗi lần trang tự tải danh sách
    meta = {}      # bigo_id -> trường phụ trong dữ liệu chính trang nhận (giới tính, UID, room_id); chỉ đọc thụ động
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")

        def on_resp(r):
            if "vedioList" in r.url and "tabType=VN" in r.url:
                try:
                    items = r.json()["data"]["data"]; n = len(items)
                    for it in items:
                        meta[str(it.get("bigo_id"))] = {"gender_raw": (it.get("data2") or {}).get("gender"),
                                                        "uid": it.get("owner"), "room_id": str(it.get("room_id"))}
                except Exception:
                    n = None
                fetches.append({"status": r.status, "items": n, "t": round(time.time(), 1)})
        page.on("response", on_resp)

        try:
            run["http_status"], run["load_seconds"] = open_vn(page, fetches)
        except Exception as e:
            run["errors"].append(f"mo_trang/bam_tab: {e!r}")
            log.error("không mở được tab Việt Nam: %r", e)
            page.screenshot(path=str(EVID / f"run_{tag}_error.png"))
            b.close(); json.dump(run, open(EVID / f"run_{tag}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return
        page.screenshot(path=str(EVID / f"run_{tag}_vn_top.png"))
        log.info("mở tab VN: HTTP %s, %.1fs, %d thẻ", run["http_status"], run["load_seconds"], page.locator(SEL_CARD).count())

        counts, stall = [], 0
        t_scroll = time.time()
        for i in range(MAX_SCROLLS):
            before = page.locator(SEL_CARD).count()
            page.mouse.wheel(0, 20000)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(3000)
            after = page.locator(SEL_CARD).count()
            counts.append(after)
            stall = stall + 1 if after == before else 0
            log.info("cuộn %d: %d -> %d thẻ", i + 1, before, after)
            if stall >= STALL_LIMIT: break
        run["scroll_seconds"] = round(time.time() - t_scroll, 1)
        run["scroll_counts"] = counts
        page.screenshot(path=str(EVID / f"run_{tag}_vn_full.png"), full_page=True)

        collected_at = datetime.datetime.now(TZ).isoformat()
        raw = page.eval_on_selector_all(SEL_CARD, READ_CARDS)
        rooms = [normalize(c, collected_at) for c in raw]
        for r in rooms:
            r.update(meta.get(r["bigo_id"], {"gender_raw": None, "uid": None, "room_id": None}))

        # Chụp tối đa 8 thẻ cho mỗi giá trị giới tính để đối chiếu bằng mắt
        gdir = EVID / "gender"; gdir.mkdir(exist_ok=True)
        cards = page.locator(SEL_CARD)
        shots = {}
        for i, r in enumerate(rooms):
            g = str(r["gender_raw"])
            if len(shots.setdefault(g, [])) >= 8: continue
            f = gdir / f"g{g}_{r['bigo_id']}.png"
            try:
                cards.nth(i).scroll_into_view_if_needed(); page.wait_for_timeout(800)
                cards.nth(i).screenshot(path=str(f)); shots[g].append(str(f))
            except Exception as e:
                log.warning("không chụp được thẻ %s: %r", r["bigo_id"], e)
        run["gender_card_shots"] = shots

        # Lần đọc thứ 2 (tải lại) để so số người xem của cùng phòng
        time.sleep(60)
        page2 = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
        try:
            open_vn(page2, [])
            second = {r["bigo_id"]: r["viewers"] for r in
                      (normalize(c, None) for c in page2.eval_on_selector_all(SEL_CARD, READ_CARDS))}
        except Exception as e:
            second = {}; run["errors"].append(f"lan_doc_2: {e!r}")
        b.close()

    ids = [r["bigo_id"] for r in rooms if r["bigo_id"]]
    dup = len(ids) - len(set(ids))
    valid = [r for r in rooms if not r["errors"]]
    uniq_valid = {r["bigo_id"]: r for r in valid}
    pairs = [(r["viewers"], second[r["bigo_id"]]) for r in uniq_valid.values() if r["bigo_id"] in second and second[r["bigo_id"]] is not None]
    vs = sorted((r["viewers"] for r in uniq_valid.values()), reverse=True)
    run.update({
        "completed_at": datetime.datetime.now(TZ).isoformat(),
        "page_fetches_observed": fetches,
        "rooms_found": len(rooms),
        "with_viewers": sum(r["viewers"] is not None for r in rooms),
        "with_stable_id": sum(r["bigo_id"] is not None for r in rooms),
        "with_valid_url": sum(r["room_url"] is not None for r in rooms),
        "with_nickname": sum(r["nickname"] is not None for r in rooms),
        "with_avatar": sum(r["avatar_url"] is not None for r in rooms),
        "duplicates": dup,
        "valid_unique_rooms": len(uniq_valid),
        "coverage": round(len(valid) / len(rooms), 4) if rooms else 0,
        "viewers_zero": sum(v == 0 for v in vs),
        "viewers_stats": {"max": vs[0], "p50": vs[len(vs)//2], "min": vs[-1], "top100_cutoff": vs[99] if len(vs) >= 100 else None} if vs else None,
        "dom_order_sorted_by_viewers": [r["viewers"] for r in valid] == sorted((r["viewers"] for r in valid), reverse=True),
        "recheck": {"matched": len(pairs), "up": sum(b > a for a, b in pairs), "down": sum(b < a for a, b in pairs),
                    "same": sum(b == a for a, b in pairs)},
        "gender_raw_counts": {g: sum(str(r["gender_raw"]) == g for r in rooms) for g in sorted({str(r["gender_raw"]) for r in rooms})},
        "error_samples": [r for r in rooms if r["errors"]][:10],
        "rooms": rooms,
    })
    json.dump(run, open(EVID / f"run_{tag}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    s = {k: v for k, v in run.items() if k not in ("rooms", "error_samples", "selectors")}
    log.info("KẾT QUẢ: %s", json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    main()
