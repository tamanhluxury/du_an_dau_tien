"""Thử nghiệm CLIP – bước 2: lấy khung hình thật từ luồng live của các phòng trong data/chosen.json.
Dùng rust-srec (đường native, khách, không đăng nhập) ghi RECORD_SECONDS giây, rồi ffmpeg cắt 2 khung/phòng.
Chạy: python experiments/clip_test/grab_frames.py [đường dẫn rust-srec.exe]
"""
import glob, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"; SREC = DATA / "srec"; FRAMES = DATA / "frames"
for d in (SREC / "data", SREC / "out", FRAMES): d.mkdir(parents=True, exist_ok=True)
EXE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SREC_EXE", str(Path(__file__).resolve().parents[3] / "srec-local" / "rust-srec.exe"))
API = "http://127.0.0.1:12557/api"
RECORD_SECONDS = 45
sys.stdout.reconfigure(encoding="utf-8")

def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or "null")

chosen = json.loads((DATA / "chosen.json").read_text(encoding="utf-8"))
env = dict(os.environ, AUTH_DISABLED="true", API_BIND_ADDRESS="127.0.0.1", API_PORT="12557",
           DATABASE_URL=f"sqlite:{(SREC / 'data' / 'srec.db').as_posix()}?mode=rwc",
           LOG_DIR=str(SREC / "logs"), OUTPUT_DIR=str(SREC / "out"))
proc = subprocess.Popen([EXE], cwd=SREC, env=env, stdout=open(SREC / "server.out", "ab"), stderr=subprocess.STDOUT)
try:
    for _ in range(40):
        try: call("GET", "/health"); break
        except Exception: time.sleep(1)
    ids = []
    for c in chosen:
        s = call("POST", "/streamers", {"name": c["bigo_id"], "url": f"https://www.bigo.tv/{c['bigo_id']}", "enabled": True})
        ids.append(s["id"])
    print(f"đã thêm {len(ids)} phòng, ghi {RECORD_SECONDS}s...")
    time.sleep(RECORD_SECONDS)
    for i in ids: call("PUT", f"/streamers/{i}", {"enabled": False})
    time.sleep(10)
finally:
    proc.terminate(); proc.wait(15)

for c in chosen:
    fl = sorted(glob.glob(str(SREC / "out" / f"{c['bigo_id']}-*.flv")), key=os.path.getsize)
    c["frames"] = []
    if not fl:
        print("không ghi được", c["bigo_id"]); continue
    f = fl[-1]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                               capture_output=True, text=True).stdout.strip() or 0)
    for k, t in enumerate((min(5, dur / 3), max(dur - 3, dur * 2 / 3))):
        out = FRAMES / f"{c['bigo_id']}_{k}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.1f}", "-i", f, "-frames:v", "1", str(out)])
        if out.exists(): c["frames"].append(str(out))
    print(c["bigo_id"], f"{dur:.0f}s", len(c["frames"]), "khung")
(DATA / "chosen.json").write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
