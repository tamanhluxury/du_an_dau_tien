"""Chạy ô cuối (kaggle_recover_cell.py) trên các đoạn .flv giả do ffmpeg tạo: gộp, đặt tên, bỏ file hỏng, nén zip.
Không gọi mạng: nickname lấy từ nicknames.json, còn `requests` bị thay bằng bản giả luôn báo lỗi."""
import datetime
import json
import os
import shutil
import subprocess
import sys
import types
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
CELL = ROOT / "kaggle_recover_cell.py"
VN = ZoneInfo("Asia/Ho_Chi_Minh")

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="cần ffmpeg")


def make_flv(path, start, size, secs=2):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=15",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", str(secs),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "flv", str(path)], check=True)
    t = start.timestamp() + secs
    os.utime(path, (t, t))  # như lúc rust-srec vừa ghi xong đoạn này


def seg(raw, user, start, title):
    return raw / f"{user}-{start:%Y%m%d-%H%M%S}-{title}.flv"


def stamp(start):
    return f"{start.astimezone(VN):%d-%m-%Y %Hh%M}"


@pytest.fixture
def run_cell(tmp_path, monkeypatch):
    fake = types.ModuleType("requests")
    def offline(*a, **k):
        raise OSError("CI không gọi mạng")
    fake.get = offline
    monkeypatch.setitem(sys.modules, "requests", fake)

    def run(save_dir, **cfg):
        ns = {"__name__": "__cell__", "SAVE_DIR": str(save_dir), **cfg}
        exec(compile(CELL.read_text(encoding="utf-8"), str(CELL), "exec"), ns)
        return ns
    return run


def test_merge_name_and_zip(tmp_path, run_cell):
    save = tmp_path / "bigo_records"
    raw = save / "raw"
    raw.mkdir(parents=True)
    (save / "nicknames.json").write_text(json.dumps({"u1": "Nick/One?"}, ensure_ascii=False), encoding="utf-8")
    (save / "picks.csv").write_text("bigo_id,picked\nu1,1\n", encoding="utf-8")

    t = datetime.datetime(2026, 12, 10, 12, 0, 0)
    a, b = t, t + datetime.timedelta(seconds=10)            # u1: 2 đoạn liền nhau, cùng chất lượng → nối thẳng
    c = t + datetime.timedelta(hours=1)                      # u1: phiên thứ 2
    d, e = t, t + datetime.timedelta(seconds=5)              # u2: khác độ phân giải → encode lại
    make_flv(seg(raw, "u1", a, "Hát 🎤 tối nay"), a, "320x240")
    make_flv(seg(raw, "u1", b, "Hát 🎤 tối nay"), b, "320x240")
    make_flv(seg(raw, "u1", c, ""), c, "320x240")
    make_flv(seg(raw, "u2", d, "Trò chuyện"), d, "320x240")
    make_flv(seg(raw, "u2", e, "Trò chuyện"), e, "640x360")
    broken = seg(raw, "u3", t, "hỏng")
    broken.write_bytes(b"khong phai video")

    ns = run_cell(save, DELETE_AFTER_ZIP=False)

    mp4 = sorted(p.name for p in save.glob("*.mp4"))
    assert mp4 == sorted([
        f"Nick One - Hát 🎤 tối nay - {stamp(a)}.mp4",   # nickname từ bộ nhớ đệm, đã bỏ ký tự cấm
        f"Nick One - khong tieu de - {stamp(c)}.mp4",    # phiên riêng, không có tiêu đề
        f"u2 - Trò chuyện - {stamp(d)}.mp4",             # không lấy được nickname → dùng ID
    ])

    def duration(name):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                              str(save / name)], capture_output=True, text=True).stdout
        return float(out)
    assert duration(f"Nick One - Hát 🎤 tối nay - {stamp(a)}.mp4") == pytest.approx(4, abs=0.5)
    assert duration(f"u2 - Trò chuyện - {stamp(d)}.mp4") == pytest.approx(4, abs=0.5)

    assert not list(raw.glob("*.flv")), "đoạn .flv gốc phải được xoá sau khi gộp"
    assert not broken.exists(), "file hỏng nhỏ phải bị bỏ"

    zips = list(tmp_path.glob("bigo_videos_*_1.zip"))
    assert len(zips) == 1
    names = set(zipfile.ZipFile(zips[0]).namelist())
    assert names == set(mp4) | {"picks.csv"}

    assert ns["clean_name"]('a/b?c:"d"|e') == "a b c d e"
    assert ns["clean_name"]("   ") == "khong tieu de"


def test_empty_dir(tmp_path, run_cell):
    (tmp_path / "bigo_records" / "raw").mkdir(parents=True)
    run_cell(tmp_path / "bigo_records")
    assert not list(tmp_path.glob("*.zip"))
