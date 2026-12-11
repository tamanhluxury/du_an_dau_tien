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
