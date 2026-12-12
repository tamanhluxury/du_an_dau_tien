import json, os, sys

cells = []

# ---------- Hàm gộp video dùng chung (ô Hàm của notebook + ô khôi phục độc lập) ----------
MERGE_LIB = r'''
# ----- GỘP VIDEO (dùng chung) -----
import zipfile, tempfile
from zoneinfo import ZoneInfo
VN = ZoneInfo("Asia/Ho_Chi_Minh")
RAW = f"{SAVE_DIR}/raw"
SEG = re.compile(r"(.+?)-(\d{8}-\d{6})-(.*)\.flv$", re.S)
MERGE_TMP = tempfile.mkdtemp(prefix="bigo_merge_")

def media_info(f):
    """(chất lượng, thời lượng giây, có âm thanh)"""
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
                        "-of", "json", f], capture_output=True, text=True)
    try:
        j = json.loads(p.stdout); ss = j.get("streams", [])
        v = next(s for s in ss if s.get("codec_type") == "video")
        return (f'{v["codec_name"]} {v["width"]}x{v["height"]}', float(j["format"].get("duration") or 0),
                any(s.get("codec_type") == "audio" for s in ss))
    except (ValueError, KeyError, StopIteration):
        return "?", 0.0, False

def clean_name(s, n=80):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", s or "")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:n].strip(" .") or "khong tieu de"

NICK_FILE = f"{SAVE_DIR}/nicknames.json"
NICKS = json.load(open(NICK_FILE, encoding="utf-8")) if os.path.exists(NICK_FILE) else {}

def remember_nick(u, nick):
    if nick and NICKS.get(u.lower()) != nick:
        NICKS[u.lower()] = nick; json.dump(NICKS, open(NICK_FILE, "w", encoding="utf-8"), ensure_ascii=False)

def nickname(u):
    """Nickname BIGO của một ID: lấy từ bộ nhớ đệm, chưa có thì hỏi trang hồ sơ công khai; lỗi thì dùng ID."""
    if u.lower() not in NICKS:
        try:
            import requests
            r = requests.get("https://ta.bigo.tv/official_website/OUserCenter/getUserInfoStudio", params={"bigoId": u},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            remember_nick(u, ((r.json().get("data") or {}).get("nickname") or "").strip())
        except Exception:
            pass
    return clean_name(NICKS.get(u.lower()), 50) if NICKS.get(u.lower()) else u

def out_name(u, title, st):
    """<nickname> - <tiêu đề> - <dd-mm-yyyy HHhMM giờ VN>.mp4"""
    base = f"{nickname(u)} - {clean_name(title)} - {st.astimezone(VN):%d-%m-%Y %Hh%M}"
    out, i = f"{SAVE_DIR}/{base}.mp4", 2
    while os.path.exists(out): out, i = f"{SAVE_DIR}/{base} ({i}).mp4", i + 1
    return out

def sessions_by_user():
    """{id: [[(bắt đầu, file, tiêu đề), ...], ...]}: đoạn bắt đầu < GAP_SEC sau lần ghi cuối của đoạn trước = cùng phiên."""
    segs = {}
    for f in glob.glob(f"{RAW}/*.flv"):
        m = SEG.match(os.path.basename(f))
        if m: segs.setdefault(m.group(1).lower(), []).append(
            (datetime.datetime.strptime(m.group(2), "%Y%m%d-%H%M%S"), f, m.group(3)))
    res = {}
    for u, items in segs.items():
        ss, end = [], None
        for st, f, title in sorted(items):
            if end is None or st.timestamp() - end > GAP_SEC: ss.append([])
            ss[-1].append((st, f, title)); end = max(end or 0, os.path.getmtime(f))
        res[u] = ss
    return res

def merge_file(part, out):
    """part: [(file, dur, chất lượng, có âm thanh)]. Cùng chất lượng thì nối thẳng; khác hoặc lỗi thì encode lại."""
    tmp, (W, H) = f"{MERGE_TMP}/merging.mp4", MERGE_SIZE
    run = lambda cmd: subprocess.run(cmd, capture_output=True, text=True)
    if len({q for _, _, q, _ in part}) == 1:
        with open(f"{MERGE_TMP}/list.txt", "w", encoding="utf-8") as lst:
            lst.writelines("file '" + f.replace("'", "'\\''") + "'\n" for f, *_ in part)
        p = run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{MERGE_TMP}/list.txt", "-c", "copy",
                 *(["-tag:v", "hvc1"] if part[0][2].startswith("hevc") else []), "-movflags", "+faststart", tmp])
        if p.returncode == 0: shutil.move(tmp, out); return "giữ nguyên", ""
    n, audio = len(part), all(a for *_, a in part)
    fc = "".join(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                 f"setsar=1,fps=30,format=yuv420p[v{i}];" for i in range(n))
    if audio:
        fc += "".join(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo[a{i}];" for i in range(n))
        fc += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
        maps = ["-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "128k"]
    else:
        fc += "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"; maps = ["-map", "[v]"]
    p = run(["ffmpeg", "-v", "error", "-y", *sum([["-i", f] for f, *_ in part], []), "-filter_complex", fc, *maps,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-movflags", "+faststart", tmp])
    if p.returncode == 0: shutil.move(tmp, out); return "encode lại", ""
    return None, p.stderr[-400:]

def merge_ready(final=False, quiet_min=5):
    """Gộp các phiên đã kết thúc (không ghi thêm quiet_min phút). final=True: gộp hết. Trả {id: số phút đã gộp}."""
    done, now = {}, time.time()
    for u, ss in sorted(sessions_by_user().items()):
        for s in ss:
            if not final and now - max(os.path.getmtime(f) for _, f, _ in s) < quiet_min * 60: continue
            part = []
            for st, f, title in s:
                q, dur, a = media_info(f)
                if q != "?" and dur >= 1: part.append((f, dur, q, a)); continue
                print(f"  bỏ đoạn hỏng/rỗng: {os.path.basename(f)}")
                if os.path.getsize(f) < 1e6: os.remove(f)
                else: os.makedirs(f"{RAW}/failed", exist_ok=True); shutil.move(f, f"{RAW}/failed/")
            if not part: continue
            out = out_name(u, next((t for *_, t in s if t.strip()), ""), s[0][0])
            t0 = time.time(); how, err = merge_file(part, out)
            if how:
                mins = sum(d for _, d, _, _ in part) / 60; done[u] = done.get(u, 0) + mins
                print(f"  ✓ {os.path.basename(out)}  ({len(part)} đoạn, {how}, {mins:.1f} phút, {time.time() - t0:.0f}s)")
                dest = None if DELETE_RAW else f"{RAW}/merged"
            else:
                print(f"  ✗ gộp lỗi {u}, giữ .flv gốc trong raw/failed: {err}"); dest = f"{RAW}/failed"
            for f, *_ in part:
                for x in (f, f[:-4] + ".jpg"):
                    if not os.path.exists(x): continue
                    if dest: os.makedirs(dest, exist_ok=True); shutil.move(x, dest + "/")
                    else: os.remove(x)
    return done

def make_zips(part_gb=2.0, delete_after=True):
    """Nén MP4 (+ .flv gộp lỗi + picks.csv) thành các zip ≤ part_gb GB, đặt cạnh bigo_records."""
    files = (sorted(glob.glob(f"{SAVE_DIR}/*.mp4")) + sorted(glob.glob(f"{RAW}/failed/*.flv"))
             + [x for x in [f"{SAVE_DIR}/picks.csv"] if os.path.exists(x)])
    if not [f for f in files if not f.endswith(".csv")]: return []
    stamp, parts, cur, size = datetime.datetime.now(VN).strftime("%d-%m-%Y_%Hh%M"), [], [], 0
    for f in files:
        s = os.path.getsize(f)
        if cur and size + s > part_gb * 1e9: parts.append(cur); cur, size = [], 0
        cur.append(f); size += s
    if cur: parts.append(cur)
    zips = []
    for i, part in enumerate(parts, 1):
        z = f"{os.path.dirname(SAVE_DIR)}/bigo_videos_{stamp}_{i}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
            for f in part: zf.write(f, os.path.relpath(f, SAVE_DIR))
        zips.append(z)
        if delete_after:
            for f in part:
                if f.endswith((".mp4", ".flv")): os.remove(f)
    return zips
'''

RECOVER = r'''
# ===== DỪNG GHI + GỘP + NÉN ZIP =====
# Chạy độc lập được, kể cả sau khi kernel khởi động lại (không cần chạy các ô trước).
# Tắt rust-srec → gộp mọi .flv còn lại thành MP4 "<nickname> - <tiêu đề> - <ngày giờ>.mp4" → nén zip ≤ ZIP_PART_GB, hiện link tải.
import os, re, sys, json, time, glob, shutil, subprocess, datetime

SAVE_DIR         = globals().get("SAVE_DIR") or "/kaggle/working/bigo_records"
GAP_SEC          = globals().get("GAP_SEC", 120)            # 2 đoạn cách nhau < 2 phút = cùng phiên live
MERGE_SIZE       = globals().get("MERGE_SIZE", (540, 900))  # khung khi phải encode lại
DELETE_RAW       = globals().get("DELETE_RAW", True)        # gộp xong thì xoá .flv gốc
ZIP_PART_GB      = globals().get("ZIP_PART_GB", 2.0)        # mỗi zip tối đa bao nhiêu GB
DELETE_AFTER_ZIP = globals().get("DELETE_AFTER_ZIP", True)  # đã vào zip thì xoá MP4 (giới hạn 20 GB)

try:
    subprocess.run(["pkill", "-f", "rust-srec"], capture_output=True); time.sleep(5)
except FileNotFoundError:
    pass
for b in ("/kaggle/srec/bin", "/tmp/ffbin"):
    if os.path.isdir(b): os.environ["PATH"] = b + os.pathsep + os.environ["PATH"]
if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    os.makedirs("/tmp/ffbin", exist_ok=True); os.environ["PATH"] = "/tmp/ffbin" + os.pathsep + os.environ["PATH"]
    print("Tải ffmpeg static...")
    subprocess.run("curl -sSL https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
                   " | tar -xJ -C /tmp/ffbin --strip-components=1 --wildcards '*/ffmpeg' '*/ffprobe'", shell=True, check=True)
''' + MERGE_LIB + r'''
print(f"Gộp {len(glob.glob(f'{RAW}/*.flv'))} đoạn .flv còn lại...")
merge_ready(final=True)
zips = make_zips(ZIP_PART_GB, DELETE_AFTER_ZIP)
shutil.rmtree(MERGE_TMP, ignore_errors=True)

print(f"\nĐã tạo {len(zips)} file zip:" if zips else "\nKhông có video nào để nén.")
try:
    from IPython.display import FileLink, display
except ImportError:
    display = None
for z in zips:
    print(f"  {os.path.basename(z)}  {os.path.getsize(z) / 1e9:.2f} GB")
    if display:
        rel = os.path.relpath(z, os.getcwd())
        display(FileLink(z if rel.startswith("..") else rel))
if zips: print("Link không tải được: thanh bên phải → Output → /kaggle/working → ⋮ cạnh file zip → Download.")
'''
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kaggle_recover_cell.py"), "w", encoding="utf-8").write(RECOVER.strip("\n") + "\n")

FIXED_INTRO = r"""
# Ghi danh sách streamer cố định – BIGO (Kaggle)

Ghi các ID trong `USERNAMES` mỗi khi họ live. **Không quét tìm thêm** người khác.
Muốn notebook tự tìm thêm streamer nữ đang trò chuyện: đặt `AUTO_PICK = True` (giống bản `bigo_kaggle_auto.ipynb`).

**Video được gộp ngay trong lúc chạy:** phiên live nào kết thúc (không ghi thêm `SESSION_END_MIN` phút) là được gộp thành
`bigo_records/<nickname> - <tiêu đề> - <ngày-tháng-năm giờ>.mp4` liền, không phải đợi tới cuối.
Hết `RECORD_HOURS`: ô cuối dừng ghi, gộp nốt, nén thành `bigo_videos_<ngày giờ>_N.zip` (mỗi file ≤ 2 GB).

**Chuẩn bị:** Settings → **Internet: On** (tài khoản phải xác minh số điện thoại). Accelerator: **None**.

**Chạy nền (nên dùng):** Save Version → **Save & Run All (Commit)**. Kaggle chạy tới 12 giờ kể cả khi bạn tắt máy;
xong vào tab **Output** của phiên bản đó tải file zip. ⚠ Chạy tay trong trình soạn thảo thì file **mất khi phiên tắt** — phải tải về trước.
Bị gián đoạn giữa chừng: chạy riêng **ô cuối** (không cần chạy lại các ô khác) để gộp + nén những gì đã ghi.
"""

def md(s): cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md(r"""
# Tự động ghi streamer nữ đang trò chuyện – BIGO tab Việt Nam (Kaggle)

Mỗi `SCAN_EVERY_MIN` phút notebook sẽ:
1. Mở trang https://www.bigo.tv/vi/show/ → tab **Việt Nam**, đọc danh sách phòng đang live.
2. Lọc **nữ theo hồ sơ BIGO**, lấy `TOP_CHECK` phòng đông người xem nhất mà chưa xét gần đây.
3. Ghi thử 30 giây mỗi phòng để lấy **khung hình live**, cho AI (SigLIP, chạy CPU) đánh giá đang làm gì.
4. Phòng được AI xếp **"trò chuyện"** → tự thêm vào danh sách ghi (tối đa `MAX_AUTO` người). rust-srec ghi họ mỗi khi họ live,
   mỗi người tối đa `PER_PERSON_MIN` phút rồi tự ngừng (để ghi được nhiều người mà không đầy ổ 20 GB).

**Video được gộp ngay trong lúc chạy:** phiên live nào kết thúc (không ghi thêm `SESSION_END_MIN` phút) là được gộp thành
`bigo_records/<nickname> - <tiêu đề> - <ngày-tháng-năm giờ>.mp4` liền, không phải đợi tới cuối.
Hết `RECORD_HOURS`: ô cuối dừng ghi, gộp nốt, nén thành `bigo_videos_<ngày giờ>_N.zip` (mỗi file ≤ 2 GB).

**Chuẩn bị:** Settings → **Internet: On** (tài khoản phải xác minh số điện thoại). Accelerator: **None** (CPU là đủ).

**Chạy nền (nên dùng):** Save Version → **Save & Run All (Commit)**. Kaggle chạy tới 12 giờ kể cả khi bạn tắt máy;
xong vào tab **Output** của phiên bản đó tải file zip. ⚠ Chạy tay trong trình soạn thảo thì file **mất khi phiên tắt** — phải tải về trước.
Bị gián đoạn giữa chừng: chạy riêng **ô cuối** (không cần chạy lại các ô khác) để gộp + nén những gì đã ghi.

Theo dõi danh sách đã chọn: `bigo_records/picks.csv` (có ảnh khung hình trong `bigo_records/scan/` để bạn kiểm tra).
""")

code(r'''
# ===== CẤU HÌNH =====
USERNAMES       = []      # ID ghi cố định (phần sau bigo.tv/), ví dụ ["mie55555"]: ưu tiên cao, ghi suốt phiên, không giới hạn phút
AUTO_PICK       = True    # True: tự quét tìm thêm streamer nữ đang trò chuyện | False: chỉ ghi USERNAMES, không tìm thêm

# --- chỉ dùng khi AUTO_PICK = True ---
TOP_CHECK       = 40      # mỗi lần quét: xét bao nhiêu phòng nữ đông người xem nhất
MAX_AUTO        = 30      # tối đa bao nhiêu người được tự thêm vào danh sách ghi
PER_PERSON_MIN  = 20      # ghi mỗi người tự chọn tối đa bao nhiêu phút rồi ngừng (0 = không giới hạn)
MIN_CONF        = 0.5     # độ tin cậy tối thiểu của nhãn "trò chuyện" (0–1)
SCAN_EVERY_MIN  = 30      # bao lâu quét một lần
RECHECK_HOURS   = 3       # phòng đã xét mà không chọn: bao lâu sau mới xét lại

RECORD_HOURS    = 10.5    # ghi bao lâu rồi tự dừng (Kaggle cắt ở 12 giờ, chừa thời gian gộp + nén)
SESSION_END_MIN = 5       # phiên không ghi thêm bao nhiêu phút thì coi là kết thúc → gộp ngay
GAP_SEC         = 120     # 2 đoạn cách nhau < 2 phút = cùng phiên live
DELETE_RAW      = True    # gộp xong thì xoá .flv gốc
MERGE_SIZE      = (540, 900)  # khung khi phải encode lại (các đoạn khác độ phân giải)
ZIP_PART_GB     = 2.0     # mỗi file zip tối đa bao nhiêu GB
DELETE_AFTER_ZIP = True   # đã vào zip thì xoá MP4 (để đủ chỗ)
MAX_OUTPUT_GB   = 17      # dừng ghi khi /kaggle/working gần đầy (giới hạn 20 GB)
RELEASE       = "rust-srec-v0.9.0"
''')

code(r'''
# ===== CÀI ĐẶT & KHỞI ĐỘNG =====
import os, re, sys, json, time, glob, shutil, subprocess, datetime, csv, requests

T0       = globals().get("T0") or time.time()
BASE     = globals().get("BASE") or "/kaggle/srec"
SAVE_DIR = globals().get("SAVE_DIR") or "/kaggle/working/bigo_records"
OUT, SCAN_DIR = f"{SAVE_DIR}/raw", f"{SAVE_DIR}/scan"
EXE      = globals().get("EXE") or f"{BASE}/rust-srec"
MAIN_PORT, PROBE_PORT = 12555, 12557
for d in (BASE, f"{BASE}/main", f"{BASE}/bin", OUT, SCAN_DIR):
    os.makedirs(d, exist_ok=True)

try:
    requests.get("https://github.com", timeout=10)
except requests.RequestException:
    raise SystemExit("Không có Internet: bật Settings → Internet → On, rồi chạy lại.")

os.environ["PATH"] = f"{BASE}/bin{os.pathsep}" + os.environ["PATH"]
if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("Tải ffmpeg static...")
    subprocess.run(f"curl -sSL https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
                   f" | tar -xJ -C {BASE}/bin --strip-components=1 --wildcards '*/ffmpeg' '*/ffprobe'", shell=True, check=True)
if not os.path.exists(EXE):
    url = f"https://github.com/hua0512/rust-srec/releases/download/{RELEASE}/rust-srec-x86_64-unknown-linux-gnu"
    subprocess.run(["curl", "-sSL", "-o", EXE, url], check=True); os.chmod(EXE, 0o755)

if AUTO_PICK:
    try:
        import playwright, transformers, sentencepiece  # noqa
    except ImportError:
        print("Cài playwright, transformers...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright", "transformers>=4.45", "sentencepiece"], check=True)
    pw = [sys.executable, "-m", "playwright", "install"] + (["--with-deps"] if sys.platform.startswith("linux") else []) + ["chromium"]
    r = subprocess.run(pw, capture_output=True, text=True)
    if r.returncode: raise SystemExit("Cài Chromium lỗi:\n" + r.stderr[-1500:])

def api(method, path, port=MAIN_PORT, **kw):
    r = requests.request(method, f"http://127.0.0.1:{port}/api{path}", timeout=15, **kw)
    r.raise_for_status()
    return r.json() if r.content else None

def healthy(port=MAIN_PORT):
    try: return requests.get(f"http://127.0.0.1:{port}/api/health", timeout=3).ok
    except requests.RequestException: return False

def start_srec(port, home, out):
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ, AUTH_DISABLED="true", API_BIND_ADDRESS="127.0.0.1", API_PORT=str(port),
               DATABASE_URL=f"sqlite:{home}/srec.db?mode=rwc", LOG_DIR=f"{home}/logs", OUTPUT_DIR=out)
    p = subprocess.Popen([EXE], cwd=home, env=env, stdout=open(f"{home}/server.out", "ab"), stderr=subprocess.STDOUT)
    for _ in range(40):
        if healthy(port): break
        time.sleep(1)
    else:
        raise SystemExit("rust-srec không chạy:\n" + open(f"{home}/server.out", errors="replace").read()[-2000:])
    api("PATCH", "/config/global", port, json={"max_concurrent_downloads": 30})
    return p

def ensure_main():
    """Khởi động rust-srec nếu chưa chạy hoặc đã bị tắt (in log cuối để biết lý do)."""
    global MAIN_PROC
    if healthy(): return
    log = f"{BASE}/main/server.out"
    if "MAIN_PROC" in globals() and os.path.exists(log):
        print("⚠ rust-srec đã tắt (mã thoát:", MAIN_PROC.poll(), "). Log cuối:\n" + open(log, errors="replace").read()[-1500:])
    MAIN_PROC = start_srec(MAIN_PORT, f"{BASE}/main", OUT)

ensure_main()
print("rust-srec: đang chạy | ffmpeg:", shutil.which("ffmpeg"))
''')

code(r'''
# ===== HÀM: DANH SÁCH STREAMER, QUÉT & CHỌN =====
LIST_SCRIPT = f"{BASE}/list_rooms.py"
open(LIST_SCRIPT, "w", encoding="utf-8").write(r"""
import json, sys
from playwright.sync_api import sync_playwright
TAB = '.first-few-list button.country-item[title="Việt Nam"]'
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
out = [{"bigo_id": it["bigo_id"], "nickname": it.get("nick_name") or "", "title": (it.get("room_topic") or "").strip(),
        "viewers": it.get("user_count") or 0, "gender": str((it.get("data2") or {}).get("gender"))} for it in items.values()]
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False)
""")

ACTIVITY = {
    "trò chuyện":       "a photo of a woman sitting and talking to the camera",
    "hát":              "a photo of a woman singing into a microphone",
    "nhảy":             "a photo of a woman dancing",
    "ngoài trời":       "a photo of a woman outdoors on the street",
    "ăn uống":          "a photo of a woman eating food",
    "chơi nhạc cụ":     "a photo of a woman playing a musical instrument",
    "game":             "a screenshot of a video game",
    "PK/nhiều người":   "a split screen video call with several people",
    "vắng/không người": "an empty room with nobody in it",
}
MODEL = PROC = None
STATE_FILE = f"{SAVE_DIR}/state.json"
STATE = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {"checked": {}, "auto": [], "done": []}
STATE.setdefault("done", [])

def streamers(port=MAIN_PORT):
    items, offset = [], 0
    while True:
        page = api("GET", "/streamers", port, params={"limit": 100, "offset": offset})
        items += page["items"]; offset += len(page["items"])
        if not page["items"] or offset >= page["total"]: return items

def set_enabled(s, on, port=MAIN_PORT):
    if s["enabled"] != on: api("PUT", f"/streamers/{s['id']}", port, json={"enabled": on})

def add_streamer(u, port=MAIN_PORT, priority="NORMAL"):
    have = {s["name"].lower(): s for s in streamers(port)}
    if u.lower() in have:
        s = have[u.lower()]
        if not s["enabled"] or s.get("priority") != priority:
            api("PUT", f"/streamers/{s['id']}", port, json={"enabled": True, "priority": priority})
        return s
    return api("POST", "/streamers", port, json={"name": u, "url": f"https://www.bigo.tv/{u}", "enabled": True,
                                                 "priority": priority})

def list_rooms():
    f = f"{BASE}/rooms.json"
    r = subprocess.run([sys.executable, LIST_SCRIPT, f], capture_output=True, text=True, timeout=300)
    if r.returncode: raise RuntimeError("đọc danh sách lỗi: " + r.stderr[-800:])
    return json.load(open(f, encoding="utf-8"))

def grab_frames(rooms, seconds=30, batch=10):
    """Ghi thử từng lô bằng một rust-srec riêng, cắt 1 khung ở giữa đoạn ghi."""
    home = f"{BASE}/probe"; shutil.rmtree(home, ignore_errors=True)
    proc = start_srec(PROBE_PORT, home, f"{home}/out")
    try:
        for i in range(0, len(rooms), batch):
            ids = [add_streamer(r["bigo_id"], PROBE_PORT)["id"] for r in rooms[i:i + batch]]
            time.sleep(seconds)
            for sid in ids: api("PUT", f"/streamers/{sid}", PROBE_PORT, json={"enabled": False})
            time.sleep(5)
    finally:
        proc.terminate(); proc.wait(15)
    day = datetime.datetime.now().strftime("%Y%m%d")
    os.makedirs(f"{SCAN_DIR}/{day}", exist_ok=True)
    for r in rooms:
        r["frame"] = None
        fl = sorted(glob.glob(f"{home}/out/{r['bigo_id']}-*.flv"), key=os.path.getsize)
        if not fl: continue
        dur = media_info(fl[-1])[1]
        out = f"{SCAN_DIR}/{day}/{r['bigo_id']}_{datetime.datetime.now():%H%M}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur / 2:.1f}", "-i", fl[-1], "-frames:v", "1",
                        "-vf", "scale=360:-2", out])
        if os.path.exists(out): r["frame"] = out
    shutil.rmtree(home, ignore_errors=True)

def classify(rooms):
    global MODEL, PROC
    import torch
    from PIL import Image
    from transformers import AutoModel, AutoProcessor
    if MODEL is None:
        MODEL = AutoModel.from_pretrained("google/siglip-base-patch16-224").eval()
        PROC = AutoProcessor.from_pretrained("google/siglip-base-patch16-224")
    keys, todo = list(ACTIVITY), [r for r in rooms if r.get("frame")]
    with torch.no_grad():
        for i in range(0, len(todo), 16):
            b = todo[i:i + 16]
            inp = PROC(text=list(ACTIVITY.values()), images=[Image.open(r["frame"]).convert("RGB") for r in b],
                       return_tensors="pt", padding="max_length")
            for r, pr in zip(b, MODEL(**inp).logits_per_image.softmax(-1)):
                k = int(pr.argmax()); r["ai"], r["conf"] = keys[k], round(float(pr[k]), 2)

def scan_once():
    t = time.time()
    rooms = list_rooms()
    now = time.time()
    fem = sorted((r for r in rooms if r["gender"] == "1"), key=lambda r: -r["viewers"])
    cand = [r for r in fem[:TOP_CHECK] if r["bigo_id"] not in STATE["auto"] and r["bigo_id"].lower() not in MANUAL
            and now - STATE["checked"].get(r["bigo_id"], 0) > RECHECK_HOURS * 3600]
    slots = MAX_AUTO - len(STATE["auto"])
    print(f"[quét] {len(rooms)} phòng, {len(fem)} nữ; xét {len(cand)} phòng mới; còn {slots} chỗ")
    if not cand or slots <= 0: return
    grab_frames(cand); classify(cand)
    new_log = not os.path.exists(f"{SAVE_DIR}/picks.csv")
    with open(f"{SAVE_DIR}/picks.csv", "a", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        if new_log: w.writerow(["time", "bigo_id", "nickname", "viewers", "title", "ai", "conf", "picked", "frame"])
        for r in sorted(cand, key=lambda r: -r["viewers"]):
            STATE["checked"][r["bigo_id"]] = now; remember_nick(r["bigo_id"], r["nickname"].strip())
            pick = r.get("ai") == "trò chuyện" and r.get("conf", 0) >= MIN_CONF and len(STATE["auto"]) < MAX_AUTO
            if pick:
                add_streamer(r["bigo_id"]); STATE["auto"].append(r["bigo_id"])
            w.writerow([datetime.datetime.now().isoformat(timespec="seconds"), r["bigo_id"], r["nickname"], r["viewers"],
                        r["title"], r.get("ai", "không có khung hình"), r.get("conf", ""), int(pick), r.get("frame") or ""])
            print(f"   {'+ GHI ' if pick else '      '}{r['bigo_id']:<11} {r['viewers']:>4} xem  {r.get('ai', '-'):<16} "
                  f"{r.get('conf', 0):.2f}  {r['nickname'][:24]}")
    json.dump(STATE, open(STATE_FILE, "w"))
    print(f"[quét] xong sau {time.time() - t:.0f}s; đang theo dõi {len(STATE['auto'])} người tự chọn")

# ID nhập tay: ưu tiên cao nhất (rust-srec cấp suất tải trước, tạm dừng sau cùng), ghi suốt phiên,
# không tính vào MAX_AUTO, không bị giới hạn PER_PERSON_MIN, không bị AI xét lại.
MANUAL = {u.strip().lower() for u in USERNAMES if u.strip()}
if not AUTO_PICK and not MANUAL:
    raise SystemExit("AUTO_PICK = False mà USERNAMES trống: không có ai để ghi. Thêm ID vào USERNAMES ở ô CẤU HÌNH.")
for u in MANUAL:
    add_streamer(u, priority="HIGH")
''' + MERGE_LIB + r'''
print("Sẵn sàng. Đã tự chọn trước đó:", STATE["auto"])
''')

code(r'''
# ===== CHẠY: QUÉT ĐỊNH KỲ + THEO DÕI =====
# Chạy tới khi hết RECORD_HOURS hoặc /kaggle/working gần đầy. Chạy tay: bấm Stop để dừng sớm.
CHECK_EVERY = 300

def used_gb():
    return sum(os.path.getsize(f) for f in glob.glob("/kaggle/working/**/*", recursive=True) if os.path.isfile(f)) / 1e9

def user_files(u):
    return [f for f in glob.glob(f"{OUT}/*.flv") if re.match(re.escape(u) + r"-\d{8}-\d{6}-", os.path.basename(f), re.I)]

def start_ts(f):
    m = re.search(r"-(\d{8}-\d{6})-", os.path.basename(f))
    return datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").timestamp() if m else os.path.getmtime(f)

def recorded_min(u):
    """Số phút đã ghi: phần đã gộp thành MP4 + phần .flv đang có (ước từ giờ bắt đầu trong tên file tới lần ghi cuối)."""
    return (STATE.get("minutes", {}).get(u.lower(), 0)
            + sum(max(0, os.path.getmtime(f) - start_ts(f)) for f in user_files(u)) / 60)

def merge_finished():
    mins = STATE.setdefault("minutes", {})
    for u, m in merge_ready(quiet_min=SESSION_END_MIN).items():
        mins[u] = mins.get(u, 0) + m
    json.dump(STATE, open(STATE_FILE, "w"))

def enforce_budget():
    if not PER_PERSON_MIN: return
    for s in streamers():
        u = s["name"]
        if s["enabled"] and u in STATE["auto"] and u.lower() not in MANUAL and u not in STATE["done"] and recorded_min(u) >= PER_PERSON_MIN:
            set_enabled(s, False); STATE["done"].append(u); json.dump(STATE, open(STATE_FILE, "w"))
            print(f"  ✓ {u}: đủ {PER_PERSON_MIN} phút, ngừng ghi")

def status():
    left = max(int(T0 + RECORD_HOURS * 3600 - time.time()), 0)
    print("=" * 70, f"\n {datetime.datetime.now():%H:%M:%S}  còn {left // 3600} giờ {left % 3600 // 60} phút"
          f"  | /kaggle/working {used_gb():.2f}/{MAX_OUTPUT_GB} GB")
    for s in sorted(streamers(), key=lambda s: s["name"]):
        if not s["enabled"]: continue
        files = user_files(s["name"]); size = sum(os.path.getsize(f) for f in files) / 1e6
        print(f'  {s["name"]:<12} {s["state"]:<12} {len(files):>3} file {size:8.1f} MB {recorded_min(s["name"]):5.1f} phút  {s.get("last_error") or ""}')
    mp4 = glob.glob(f"{SAVE_DIR}/*.mp4")
    pick = f"tự chọn: {len(STATE['auto'])}/{MAX_AUTO}, đã ghi đủ: {len(STATE['done'])} | " if AUTO_PICK else ""
    print(f"  cố định: {len(MANUAL)} | {pick}đã gộp: {len(mp4)} MP4")

def step(name, fn):
    """Chạy một bước; lỗi chỉ in ra, không làm dừng vòng lặp (để Save & Run All luôn tới được ô cuối)."""
    try: fn()
    except Exception as e: print(f"[{name}] lỗi:", repr(e)[:500])

next_scan = 0
try:
    while True:
        try: ensure_main()
        except BaseException as e: print("Không khởi động lại được rust-srec:", repr(e)[:500]); break
        if AUTO_PICK and time.time() >= next_scan and len(STATE["auto"]) < MAX_AUTO:
            step("quét", scan_once); next_scan = time.time() + SCAN_EVERY_MIN * 60
        step("giới hạn phút", enforce_budget)
        step("gộp", merge_finished)
        step("theo dõi", status)
        if time.time() >= T0 + RECORD_HOURS * 3600: print("Hết RECORD_HOURS."); break
        if used_gb() >= MAX_OUTPUT_GB: print("/kaggle/working gần đầy, dừng ghi."); break
        time.sleep(min(CHECK_EVERY, max(1, T0 + RECORD_HOURS * 3600 - time.time())))
except KeyboardInterrupt:
    print("Đã dừng theo dõi (rust-srec vẫn đang ghi). Chạy ô cuối để dừng ghi + gộp + nén zip.")
''')

code(RECOVER)

if len(sys.argv) > 2 and sys.argv[2] == "fixed":
    cells[0]["source"] = FIXED_INTRO.strip("\n")
    cfg = cells[1]["source"]
    for a, b in (("AUTO_PICK       = True ", "AUTO_PICK       = False"),
                 ('USERNAMES       = []      # ID ghi cố định (phần sau bigo.tv/), ví dụ ["mie55555"]: ưu tiên cao, ghi suốt phiên, không giới hạn phút\n',
                  'USERNAMES       = [       # ID ghi cố định (phần sau bigo.tv/), mỗi người một dòng; ghi suốt phiên, không giới hạn phút\n'
                  '    "mie55555",\n]\n')):
        assert a in cfg, a; cfg = cfg.replace(a, b, 1)
    cells[1]["source"] = cfg

nb = {"cells": cells,
      "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                   "language_info": {"name": "python"},
                   "kaggle": {"accelerator": "none", "isInternetEnabled": True, "isGpuEnabled": False}},
      "nbformat": 4, "nbformat_minor": 4}
json.dump(nb, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(cells), "cells")
