"""Streamer nữ (theo hồ sơ BIGO) trong tab Việt Nam đang làm gì?

1. Mở tab Việt Nam trên https://www.bigo.tv/vi/show/, đọc thụ động danh sách phòng trang nhận.
2. Lọc gender = 1 (nữ, theo hồ sơ), lấy Top N theo số người xem.
3. Lấy 1 khung hình live/phòng: rust-srec ghi vài giây (đường native, khách), ghi theo lô nhỏ; ffmpeg cắt khung.
4. SigLIP (chạy CPU) gắn nhãn HOẠT ĐỘNG cho khung hình + gợi ý từ khóa trong tiêu đề.
   Chỉ phân loại hoạt động, không đánh giá ngoại hình/trang phục.
5. Xuất reports/activity_<thời gian>.html (lưới ảnh) và .csv

Chạy: python analysis/female_activity.py [--top 30] [--srec đường_dẫn_rust-srec.exe]
"""
import argparse, csv, datetime, glob, html, json, os, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")
TZ = datetime.timezone(datetime.timedelta(hours=7))
TAB = '.first-few-list button.country-item[title="Việt Nam"]'
API = "http://127.0.0.1:12557/api"
BATCH, RECORD_SECONDS = 5, 30

ACTIVITY = {   # nhãn : câu mô tả cho SigLIP
    "trò chuyện":      "a photo of a woman sitting and talking to the camera",
    "hát":             "a photo of a woman singing into a microphone",
    "nhảy":            "a photo of a woman dancing",
    "ngoài trời":      "a photo of a woman outdoors on the street",
    "ăn uống":         "a photo of a woman eating food",
    "chơi nhạc cụ":    "a photo of a woman playing a musical instrument",
    "game":            "a screenshot of a video game",
    "PK/nhiều người":  "a split screen video call with several people",
    "vắng/không người": "an empty room with nobody in it",
}
TITLE_HINTS = [  # (regex trên tiêu đề, gợi ý)
    (r"hát|music|nhạc|tình ca|bolero|🎙|🎤|🎶|🎵|🎼|karaoke|sing", "hát"),
    (r"đi dạo|dạo|ngoài|chợ|phố|du lịch|walk", "ngoài trời"),
    (r"ăn|mukbang|nấu", "ăn uống"),
    (r"nhảy|dance|múa", "nhảy"),
    (r"game|liên quân|pubg|free ?fire", "game"),
    (r"pk", "PK"),
    (r"bụt|thần tài|ước|quà|thương|ủng hộ|support", "xin quà/giao lưu"),
    (r"tâm sự|trò chuyện|chém gió|chat|giao lưu|kết bạn", "trò chuyện"),
]


def list_rooms():
    from playwright.sync_api import sync_playwright
    items = {}
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={"width": 1366, "height": 900}, locale="vi-VN")
        def on_resp(r):
            if "vedioList" in r.url and "tabType=VN" in r.url:
                try:
                    for it in r.json()["data"]["data"]: items[it["bigo_id"]] = it
                except Exception: pass
        page.on("response", on_resp)
        page.goto("https://www.bigo.tv/vi/show/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector(TAB, timeout=30000); page.wait_for_timeout(2000); page.locator(TAB).click()
        page.wait_for_timeout(4000)
        for _ in range(8):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(2500)
        b.close()
    return list(items.values())


def api(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or "null")


def grab_frames(rooms, exe, work):
    """Ghi RECORD_SECONDS giây cho từng lô BATCH phòng, cắt 1 khung ở giữa đoạn ghi."""
    if work.exists(): shutil.rmtree(work)
    for d in ("data", "out", "frames"): (work / d).mkdir(parents=True)
    env = dict(os.environ, AUTH_DISABLED="true", API_BIND_ADDRESS="127.0.0.1", API_PORT="12557",
               DATABASE_URL=f"sqlite:{(work / 'data' / 'srec.db').as_posix()}?mode=rwc",
               LOG_DIR=str(work / "logs"), OUTPUT_DIR=str(work / "out"))
    proc = subprocess.Popen([exe], cwd=work, env=env, stdout=open(work / "server.out", "ab"), stderr=subprocess.STDOUT)
    try:
        for _ in range(40):
            try: api("GET", "/health"); break
            except Exception: time.sleep(1)
        for i in range(0, len(rooms), BATCH):
            batch = rooms[i:i + BATCH]
            ids = [api("POST", "/streamers", {"name": r["bigo_id"], "url": f"https://www.bigo.tv/{r['bigo_id']}",
                                              "enabled": True})["id"] for r in batch]
            print(f"  lô {i // BATCH + 1}: ghi {len(batch)} phòng {RECORD_SECONDS}s")
            time.sleep(RECORD_SECONDS)
            for sid in ids: api("PUT", f"/streamers/{sid}", {"enabled": False})
            time.sleep(5)
    finally:
        proc.terminate(); proc.wait(15)
    for r in rooms:
        fl = sorted(glob.glob(str(work / "out" / f"{r['bigo_id']}-*.flv")), key=os.path.getsize)
        r["frame"] = None
        if not fl: continue
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", fl[-1]],
                                   capture_output=True, text=True).stdout.strip() or 0)
        out = work / "frames" / f"{r['bigo_id']}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur / 2:.1f}", "-i", fl[-1], "-frames:v", "1", str(out)])
        if out.exists(): r["frame"] = str(out)


def classify(rooms):
    import torch
    from PIL import Image
    from transformers import AutoModel, AutoProcessor
    torch.set_num_threads(2)
    name = "google/siglip-base-patch16-224"
    model = AutoModel.from_pretrained(name).eval(); proc = AutoProcessor.from_pretrained(name)
    keys = list(ACTIVITY); todo = [r for r in rooms if r["frame"]]
    with torch.no_grad():
        for i in range(0, len(todo), 16):
            batch = todo[i:i + 16]
            inp = proc(text=list(ACTIVITY.values()), images=[Image.open(r["frame"]).convert("RGB") for r in batch],
                       return_tensors="pt", padding="max_length")
            probs = model(**inp).logits_per_image.softmax(-1)
            for r, pr in zip(batch, probs):
                order = pr.argsort(descending=True)[:2].tolist()
                r["ai"] = [(keys[k], round(float(pr[k]), 2)) for k in order]


def title_hint(t):
    return sorted({h for rx, h in TITLE_HINTS if re.search(rx, t or "", re.I)})


def write_report(rooms, tag):
    rep = ROOT / "reports"; img = rep / f"activity_{tag}_img"; img.mkdir(parents=True, exist_ok=True)
    with open(rep / f"activity_{tag}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "viewers", "bigo_id", "nickname", "title", "ai_activity", "ai_conf", "ai_2nd", "title_hint", "room_url"])
        for i, r in enumerate(rooms, 1):
            a = r.get("ai") or []
            w.writerow([i, r["viewers"], r["bigo_id"], r["nickname"], r["title"], a[0][0] if a else "",
                        a[0][1] if a else "", a[1][0] if len(a) > 1 else "", ", ".join(r["hint"]),
                        f"https://www.bigo.tv/{r['bigo_id']}"])
    cards = []
    for i, r in enumerate(rooms, 1):
        src = ""
        if r["frame"]:
            shutil.copy(r["frame"], img / Path(r["frame"]).name); src = f"{img.name}/{Path(r['frame']).name}"
        a = r.get("ai") or []
        ai = " · ".join(f"{k} {v:.0%}" for k, v in a) if a else "không lấy được khung hình"
        cards.append(f"""<div class="c">{f'<img src="{src}" loading="lazy">' if src else '<div class="no">không có khung hình</div>'}
<div class="m"><b>#{i}</b> · {r['viewers']} xem · <a href="https://www.bigo.tv/{r['bigo_id']}" target="_blank">{r['bigo_id']}</a><br>
<span class="n">{html.escape(r['nickname'])}</span><br><i>{html.escape(r['title'] or '(không có tiêu đề)')}</i><br>
<span class="ai">AI: {html.escape(ai)}</span><br><span class="h">Tiêu đề gợi ý: {html.escape(', '.join(r['hint']) or '—')}</span></div></div>""")
    page = f"""<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><title>Streamer nữ – hoạt động {tag}</title>
<style>body{{font:14px system-ui,sans-serif;margin:16px;background:#f6f6f6}}.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}}
.c{{background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px #0002}}.c img{{width:100%;aspect-ratio:9/16;object-fit:cover;display:block}}
.no{{aspect-ratio:9/16;display:grid;place-items:center;color:#888;background:#eee}}.m{{padding:8px;line-height:1.5}}.n{{font-weight:600}}.ai{{color:#1a5fb4}}.h{{color:#666}}</style>
<h2>Streamer nữ (theo hồ sơ) trong tab Việt Nam – đang làm gì? ({tag})</h2>
<p>Khung hình chụp từ luồng live; nhãn AI (SigLIP) chỉ phân loại hoạt động. "Tiêu đề gợi ý" dựa trên từ khóa trong tiêu đề phòng.</p>
<div class="g">{''.join(cards)}</div></html>"""
    (rep / f"activity_{tag}.html").write_text(page, encoding="utf-8")
    return rep / f"activity_{tag}.html"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--srec", default=os.environ.get("SREC_EXE", str(Path(__file__).resolve().parents[2] / "srec-local" / "rust-srec.exe")))
    a = ap.parse_args()
    tag = datetime.datetime.now(TZ).strftime("%Y%m%d-%H%M")
    print("1) đọc danh sách tab Việt Nam...")
    items = list_rooms()
    fem = sorted((it for it in items if str((it.get("data2") or {}).get("gender")) == "1"),
                 key=lambda it: it["user_count"], reverse=True)[:a.top]
    rooms = [{"bigo_id": it["bigo_id"], "nickname": it["nick_name"], "title": (it["room_topic"] or "").strip(),
              "viewers": it["user_count"]} for it in fem]
    print(f"   {len(items)} phòng, lấy {len(rooms)} phòng nữ đông người xem nhất")
    print("2) lấy khung hình live...")
    grab_frames(rooms, a.srec, ROOT / "analysis" / "_work")
    print(f"   có khung hình: {sum(bool(r['frame']) for r in rooms)}/{len(rooms)}")
    print("3) SigLIP phân loại hoạt động...")
    classify(rooms)
    for r in rooms: r["hint"] = title_hint(r["title"])
    out = write_report(rooms, tag)
    from collections import Counter
    print("\nNhãn AI:", dict(Counter(r["ai"][0][0] for r in rooms if r.get("ai"))))
    print("Gợi ý tiêu đề:", dict(Counter(h for r in rooms for h in r["hint"])))
    print("Báo cáo:", out)


if __name__ == "__main__":
    main()
