"""Thử nghiệm CLIP – bước 3: phân loại zero-shot ảnh bìa và khung hình live, chạy trên CPU.
So 2 mô hình mở: OpenAI CLIP ViT-B/32 và Google SigLIP base. Xuất bảng + ảnh tổng hợp có nhãn.
Chạy: python experiments/clip_test/classify.py
"""
import json, sys, time
from pathlib import Path
import torch
from PIL import Image, ImageDraw, ImageFont
from transformers import AutoModel, AutoProcessor

HERE = Path(__file__).resolve().parent; DATA = HERE / "data"
sys.stdout.reconfigure(encoding="utf-8")
torch.set_num_threads(2)   # giả lập VPS 2 vCPU

LABELS = {  # nhãn hiển thị : câu mô tả tiếng Anh cho mô hình
    "hát":            "a photo of a woman singing into a microphone",
    "trò chuyện":     "a photo of a woman talking to the camera",
    "nhảy":           "a photo of a woman dancing",
    "ngoài trời":     "a photo of a woman walking outdoors on the street",
    "ăn uống":        "a photo of a woman eating food",
    "chơi nhạc cụ":   "a photo of a person playing a musical instrument",
    "game":           "a screenshot of a video game",
    "PK/nhiều người": "a split screen video call with several people",
    "phòng trống":    "an empty room with nobody in it",
    "ảnh đồ họa":     "a graphic poster with text and decorations",
}
MODELS = ["openai/clip-vit-base-patch32", "google/siglip-base-patch16-224"]

chosen = [c for c in json.loads((DATA / "chosen.json").read_text(encoding="utf-8")) if c.get("frames")]
images = []
for c in chosen:
    images.append((c, "bìa", c["cover"]))
    for f in c["frames"]: images.append((c, "live", f))

results = {}
for name in MODELS:
    t0 = time.time()
    model = AutoModel.from_pretrained(name).eval(); proc = AutoProcessor.from_pretrained(name)
    load = time.time() - t0
    texts = list(LABELS.values())
    t1 = time.time()
    with torch.no_grad():
        pil = [Image.open(p).convert("RGB") for _, _, p in images]
        kw = {"padding": "max_length"} if "siglip" in name else {"padding": True}
        inp = proc(text=texts, images=pil, return_tensors="pt", **kw)
        logits = model(**inp).logits_per_image
        probs = torch.sigmoid(logits) if "siglip" in name else logits.softmax(-1)
    per_img = (time.time() - t1) / len(images)
    keys = list(LABELS)
    results[name] = []
    for (c, kind, p), row in zip(images, probs):
        top = row.argsort(descending=True)[:2].tolist()
        results[name].append([(keys[i], float(row[i])) for i in top])
    print(f"\n== {name}: tải mô hình {load:.0f}s, {per_img:.2f}s/ảnh trên 2 luồng CPU ({len(images)} ảnh)")
    for (c, kind, p), top in zip(images, results[name]):
        print(f"  {c['bigo_id']:<11} {kind:<4} {c['title'][:28]:<28} -> " + ", ".join(f"{k} {v:.2f}" for k, v in top))

# ảnh tổng hợp: mỗi phòng 1 hàng (bìa | live 1 | live 2), ghi nhãn của 2 mô hình
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 15)
W, H, TXT = 240, 300, 62
rows = len(chosen); sheet = Image.new("RGB", (W * 3, rows * (H + TXT)), "white"); d = ImageDraw.Draw(sheet)
idx = 0
for r, c in enumerate(chosen):
    for col in range(1 + len(c["frames"])):
        _, kind, p = images[idx]
        im = Image.open(p).convert("RGB"); im.thumbnail((W, H))
        x, y = col * W, r * (H + TXT)
        sheet.paste(im, (x + (W - im.width) // 2, y))
        a = results[MODELS[0]][idx][0]; s = results[MODELS[1]][idx][0]
        d.text((x + 4, y + H + 2), f"{c['bigo_id']} [{kind}]", fill="black", font=font)
        d.text((x + 4, y + H + 20), f"CLIP: {a[0]} {a[1]:.2f}", fill="#1a5fb4", font=font)
        d.text((x + 4, y + H + 38), f"SigLIP: {s[0]} {s[1]:.2f}", fill="#c01c28", font=font)
        idx += 1
sheet.save(DATA / "clip_sheet.jpg", quality=85)
json.dump({m: [[c["bigo_id"], k, top] for (c, k, _), top in zip(images, results[m])] for m in MODELS},
          open(DATA / "clip_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nẢnh tổng hợp:", DATA / "clip_sheet.jpg")
