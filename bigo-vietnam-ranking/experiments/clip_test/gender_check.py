"""Thử nghiệm: SigLIP đoán nam/nữ từ ảnh bìa, so với giới tính streamer khai trên hồ sơ (data2.gender).
Chỉ phân loại giới tính / có người hay không, không đánh giá ngoại hình hay trang phục.
Chạy: python experiments/clip_test/gender_check.py
"""
import collections, json, sys, time
from pathlib import Path
import torch
from PIL import Image
from playwright.sync_api import sync_playwright
from transformers import AutoModel, AutoProcessor

HERE = Path(__file__).resolve().parent; DATA = HERE / "data"; COV = DATA / "covers_all"
COV.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8"); torch.set_num_threads(2)
PROFILE = {"0": "nam", "1": "nữ", "2": "chưa rõ", "3": "chưa rõ"}
LABELS = {"nữ": "a photo of a woman", "nam": "a photo of a man",
          "không có người": "a picture with no person, a cartoon, painting or graphic"}

# 1) danh sách phòng + ảnh bìa (đọc thụ động từ dữ liệu trang nhận)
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
    tab = '.first-few-list button.country-item[title="Việt Nam"]'
    page.wait_for_selector(tab, timeout=30000); page.wait_for_timeout(2000); page.locator(tab).click()
    page.wait_for_timeout(4000)
    for _ in range(8):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(2500)
    rows = []
    for it in items.values():
        f = COV / f"{it['bigo_id']}.webp"
        if not f.exists():
            r = page.request.get(it["cover_l"])
            if not r.ok: continue
            f.write_bytes(r.body())
        rows.append({"bigo_id": it["bigo_id"], "nickname": it["nick_name"], "viewers": it["user_count"],
                     "profile": PROFILE.get(str((it.get("data2") or {}).get("gender")), "chưa rõ"), "cover": str(f)})
    b.close()
print(len(rows), "phòng có ảnh bìa")

# 2) SigLIP
name = "google/siglip-base-patch16-224"
model = AutoModel.from_pretrained(name).eval(); proc = AutoProcessor.from_pretrained(name)
keys = list(LABELS); t = time.time()
with torch.no_grad():
    for i in range(0, len(rows), 16):
        batch = rows[i:i + 16]
        inp = proc(text=list(LABELS.values()), images=[Image.open(r["cover"]).convert("RGB") for r in batch],
                   return_tensors="pt", padding="max_length")
        probs = model(**inp).logits_per_image.softmax(-1)
        for r, pr in zip(batch, probs):
            k = int(pr.argmax()); r["ai"], r["ai_conf"] = keys[k], round(float(pr[k]), 3)
print(f"SigLIP: {(time.time() - t) / len(rows):.2f}s/ảnh")

# 3) so sánh
m = collections.Counter((r["profile"], r["ai"]) for r in rows)
print("\nHồ sơ \\ AI      " + "".join(f"{k:>16}" for k in keys))
for pf in ("nữ", "nam", "chưa rõ"):
    print(f"{pf:<16}" + "".join(f"{m[(pf, k)]:>16}" for k in keys))
known = [r for r in rows if r["profile"] in ("nữ", "nam") and r["ai"] != "không có người"]
agree = sum(r["profile"] == r["ai"] for r in known)
print(f"\nKhớp với hồ sơ (bỏ ảnh không có người): {agree}/{len(known)} = {agree / max(len(known), 1):.0%}")
print("\nKhác hồ sơ:")
for r in rows:
    if r["profile"] in ("nữ", "nam") and r["ai"] in ("nữ", "nam") and r["ai"] != r["profile"]:
        print(f"  {r['bigo_id']:<11} hồ sơ {r['profile']:<4} AI {r['ai']:<4} {r['ai_conf']:.2f}  {r['nickname']}")
print("\nPhòng 'chưa rõ' trên hồ sơ:")
for r in sorted((r for r in rows if r["profile"] == "chưa rõ"), key=lambda r: -r["viewers"]):
    print(f"  {r['bigo_id']:<11} {r['viewers']:>4} xem  AI: {r['ai']} {r['ai_conf']:.2f}  {r['nickname']}")
json.dump(rows, open(DATA / "gender_check.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
