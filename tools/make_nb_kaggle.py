import json, os, sys

cells = []

def md(s):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})

def code(s):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None,
                  "outputs": [], "source": s.strip("\n")})

md(r"""
# Ghi livestream Bigo bằng rust-srec (Kaggle)

**Chuẩn bị (một lần):** ở khung bên phải, mục **Settings → Internet**, bật **On**. Kaggle yêu cầu tài khoản đã xác minh số điện thoại mới bật được Internet.

**Cách 1 – chạy nền, không cần mở máy (khuyên dùng):**
1. Sửa `USERNAMES` và `RECORD_HOURS` ở ô **Cấu hình**.
2. Bấm **Save Version → Save & Run All (Commit)**. Kaggle chạy toàn bộ notebook trên server tới tối đa 12 giờ, kể cả khi bạn tắt trình duyệt.
3. Khi chạy xong, mở phiên bản đó, tab **Output**, thư mục `bigo_records/` để tải video.

**Cách 2 – chạy trực tiếp:** chạy lần lượt từng ô. Bấm Stop ở ô **Theo dõi** để dừng sớm, rồi chạy **ô cuối** (dừng ghi + gộp + nén zip, tên file `<nickname> - <tiêu đề> - <ngày giờ>.mp4`). File nằm ở `/kaggle/working/bigo_records/` (panel **Output** bên phải). Phiên tương tác sẽ bị tắt nếu bạn để trình duyệt không hoạt động lâu, nên ghi lâu thì dùng Cách 1.

Lưu ý:
- Ghi bằng đường native (như app Bigo, tài khoản khách), không cần cookie.
- Video gốc (`.flv`) được ghi thẳng vào `bigo_records/raw/`, nên dù notebook bị ngắt giữa chừng thì phần đã ghi vẫn còn.
- Server Bigo tự chọn chất lượng; khi nó đổi bản (codec/độ phân giải) file sẽ bị tách, ô cuối nối lại thành MP4.
- `/kaggle/working` giới hạn 20 GB. Ô **Theo dõi** tự dừng ghi khi dùng gần hết `MAX_OUTPUT_GB`.
""")

code(r'''
# ===== CẤU HÌNH =====
# ID Bigo (phần sau bigo.tv/ trong link phòng), mỗi người một dòng
USERNAMES = [
    "mie55555",
]

RECORD_HOURS  = 10.5         # ghi bao lâu rồi tự dừng (Kaggle cắt ở 12 giờ, chừa thời gian gộp video)
MERGE         = True         # gộp mỗi phiên live thành 1 file MP4 khi xong
DELETE_RAW    = True         # gộp thành công thì xoá file .flv gốc (tiết kiệm dung lượng)
MERGE_SIZE    = (540, 900)   # khung video khi phải encode lại (các đoạn khác độ phân giải)
MAX_OUTPUT_GB = 17           # dừng ghi khi /kaggle/working gần đầy (giới hạn 20 GB)
RELEASE       = "rust-srec-v0.9.0"   # bản rust-srec trên GitHub
''')

code(r'''
# ===== CÀI ĐẶT & KHỞI ĐỘNG =====
import os, re, json, time, glob, shutil, subprocess, datetime, requests

T0       = globals().get("T0") or time.time()        # lúc notebook bắt đầu (để canh giới hạn 12 giờ)
BASE     = "/kaggle/srec"                            # binary, database, log (không lưu lại)
SAVE_DIR = "/kaggle/working/bigo_records"            # được Kaggle lưu lại làm Output
OUT      = f"{SAVE_DIR}/raw"
API      = "http://127.0.0.1:12555/api"
for d in (BASE, f"{BASE}/data", f"{BASE}/bin", OUT):
    os.makedirs(d, exist_ok=True)

try:
    requests.get("https://github.com", timeout=10)
except requests.RequestException:
    raise SystemExit("Không có Internet: bật Settings → Internet → On (cần xác minh số điện thoại), rồi chạy lại.")

# ffmpeg/ffprobe: dùng bản có sẵn, nếu không có thì tải bản static
os.environ["PATH"] = f"{BASE}/bin:" + os.environ["PATH"]
if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("Tải ffmpeg static...")
    subprocess.run(f"curl -sSL https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
                   f" | tar -xJ -C {BASE}/bin --strip-components=1 --wildcards '*/ffmpeg' '*/ffprobe'",
                   shell=True, check=True)

exe = f"{BASE}/rust-srec"
if not os.path.exists(exe):
    url = f"https://github.com/hua0512/rust-srec/releases/download/{RELEASE}/rust-srec-x86_64-unknown-linux-gnu"
    subprocess.run(["curl", "-sSL", "-o", exe, url], check=True)
    os.chmod(exe, 0o755)

def healthy():
    try:
        return requests.get(f"{API}/health", timeout=3).ok
    except requests.RequestException:
        return False

if not healthy():
    env = dict(os.environ, AUTH_DISABLED="true", API_BIND_ADDRESS="127.0.0.1", API_PORT="12555",
               DATABASE_URL=f"sqlite:{BASE}/data/srec.db?mode=rwc", LOG_DIR=f"{BASE}/logs", OUTPUT_DIR=OUT)
    subprocess.Popen([exe], cwd=BASE, env=env, stdout=open(f"{BASE}/server.out", "ab"),
                     stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(30):
        if healthy(): break
        time.sleep(1)
if not healthy():
    raise SystemExit("rust-srec không chạy:\n" + open(f"{BASE}/server.out", errors="replace").read()[-2000:])
print("rust-srec: đang chạy | ffmpeg:", shutil.which("ffmpeg"))
''')

code(r'''
# ===== ĐỒNG BỘ STREAMER =====
# Thêm/bật các ID trong USERNAMES, tắt các ID không còn trong danh sách.
def streamers():
    items, offset = [], 0
    while True:
        page = requests.get(f"{API}/streamers", params={"limit": 100, "offset": offset}).json()
        items += page["items"]; offset += len(page["items"])
        if not page["items"] or offset >= page["total"]: return items

def set_enabled(s, on):
    if s["enabled"] != on:
        requests.put(f"{API}/streamers/{s['id']}", json={"enabled": on}).raise_for_status()

wanted = {u.strip().lower() for u in USERNAMES if u.strip()}
have = {s["name"].lower(): s for s in streamers()}
for u in sorted(wanted):
    if u in have:
        set_enabled(have[u], True)
    else:
        r = requests.post(f"{API}/streamers", json={"name": u, "url": f"https://www.bigo.tv/{u}", "enabled": True})
        print(("+ thêm " if r.ok else "! lỗi thêm ") + u, "" if r.ok else r.text[:200])
for name, s in have.items():
    if name not in wanted:
        set_enabled(s, False); print("- tắt", name)

time.sleep(5)
for s in sorted(streamers(), key=lambda s: s["name"]):
    print(f'{s["name"]:<20} {"bật" if s["enabled"] else "tắt":<4} {s["state"]:<12} {s.get("last_error") or ""}')
''')

code(r'''
# ===== THEO DÕI =====
# Chạy tới khi hết RECORD_HOURS (tính từ lúc notebook bắt đầu) hoặc /kaggle/working gần đầy.
# Chạy tay: bấm Stop ở ô này để dừng sớm (việc ghi vẫn chạy nền cho tới ô cuối).
CHECK_EVERY = 300

def probe(f):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,width,height:format=duration", "-of", "json", f],
                       capture_output=True, text=True)
    try:
        j = json.loads(p.stdout); v = j["streams"][0]
        return f'{v["codec_name"]} {v["width"]}x{v["height"]}', float(j["format"].get("duration") or 0)
    except (ValueError, KeyError, IndexError):
        return "?", 0.0

def used_gb():
    return sum(os.path.getsize(f) for f in glob.glob(f"/kaggle/working/**/*", recursive=True)
               if os.path.isfile(f)) / 1e9

def user_files(u):
    return [f for f in glob.glob(f"{OUT}/*.flv") if re.match(re.escape(u) + r"-\d{8}-\d{6}-", os.path.basename(f), re.I)]

def status():
    left = T0 + RECORD_HOURS * 3600 - time.time()
    left = max(int(left), 0)
    print("=" * 70, f"\n {datetime.datetime.now():%H:%M:%S}  còn {left//3600} giờ {left%3600//60} phút  "
          f"| /kaggle/working {used_gb():.2f}/{MAX_OUTPUT_GB} GB")
    for s in sorted(streamers(), key=lambda s: s["name"]):
        if not s["enabled"]: continue
        files = user_files(s["name"])
        size = sum(os.path.getsize(f) for f in files) / 1e6
        print(f'  {s["name"]:<20} {s["state"]:<12} {len(files):>3} file, {size:8.1f} MB  {s.get("last_error") or ""}')
        for f in sorted(files)[-2:]:
            print(f'      {os.path.basename(f)[:60]:<60} {probe(f)[0]:<18} {os.path.getsize(f)/1e6:8.1f} MB')

try:
    while True:
        status()
        if time.time() >= T0 + RECORD_HOURS * 3600:
            print("Hết RECORD_HOURS."); break
        if used_gb() >= MAX_OUTPUT_GB:
            print("/kaggle/working gần đầy, dừng ghi."); break
        time.sleep(min(CHECK_EVERY, max(1, T0 + RECORD_HOURS * 3600 - time.time())))
except KeyboardInterrupt:
    print("Đã dừng theo dõi (rust-srec vẫn đang ghi, chạy ô cuối để dừng ghi + gộp + nén zip).")
''')

code(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kaggle_recover_cell.py"), encoding="utf-8").read())

nb = {"cells": cells,
      "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                   "language_info": {"name": "python"},
                   "kaggle": {"accelerator": "none", "isInternetEnabled": True, "isGpuEnabled": False}},
      "nbformat": 4, "nbformat_minor": 4}
json.dump(nb, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(cells), "cells")
