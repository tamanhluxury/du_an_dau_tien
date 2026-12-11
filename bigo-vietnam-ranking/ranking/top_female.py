"""Xếp hạng streamer NỮ trong tab Việt Nam theo số người xem đồng thời, từ lần chạy source_probe.py mới nhất.

Giới tính lấy từ trường data2.gender trong dữ liệu trang tự tải (do streamer khai báo trên hồ sơ BIGO):
  1 = nữ (đã đối chiếu ảnh), 0 = nam, 2/3 = chưa rõ.
Mặc định chỉ lấy gender = 1. Dùng --include-unknown để lấy thêm 2/3.

Chạy: python ranking/top_female.py [--top 100] [--include-unknown] [run_xxx.json]
Kết quả: in bảng + ghi reports/top_female_<thời gian lần chạy>.csv
"""
import argparse, csv, glob, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEMALE, UNKNOWN = {"1"}, {"2", "3"}

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?")
    ap.add_argument("--top", type=int, default=100)
    ap.add_argument("--include-unknown", action="store_true")
    a = ap.parse_args()
    f = a.run or sorted(glob.glob(str(ROOT / "reports" / "evidence" / "run_*.json")))[-1]
    run = json.load(open(f, encoding="utf-8"))
    rooms = run["rooms"]
    if not any("gender_raw" in r for r in rooms):
        sys.exit(f"{f} chưa có trường giới tính; chạy lại collector/source_probe.py")

    keep = FEMALE | (UNKNOWN if a.include_unknown else set())
    seen, rows = set(), []
    for r in rooms:
        if r["errors"] or r["bigo_id"] in seen or str(r.get("gender_raw")) not in keep:
            continue
        seen.add(r["bigo_id"]); rows.append(r)
    rows.sort(key=lambda r: r["viewers"], reverse=True)
    rows = rows[:a.top]

    tag = Path(f).stem.replace("run_", "")
    out = ROOT / "reports" / f"top_female_{tag}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "viewers", "bigo_id", "nickname", "gender_raw", "room_url", "collected_at"])
        for i, r in enumerate(rows, 1):
            w.writerow([i, r["viewers"], r["bigo_id"], r["nickname"], r["gender_raw"], r["room_url"], r["collected_at"]])

    total = len(rooms)
    n_f = sum(str(r.get("gender_raw")) in FEMALE for r in rooms)
    print(f"Nguồn: {f}\nThu lúc: {run['started_at']} | tab VN có {total} phòng, nữ (gender=1): {n_f}"
          + (f", chưa rõ (2/3): {sum(str(r.get('gender_raw')) in UNKNOWN for r in rooms)}" if a.include_unknown else ""))
    print(f"Hiển thị {len(rows)} phòng" + ("" if len(rows) >= a.top else f" (ít hơn {a.top}: nguồn chỉ có chừng này)"))
    print(f"{'Hạng':>4} {'Xem':>6}  {'BIGO ID':<12} Nickname")
    for i, r in enumerate(rows, 1):
        print(f"{i:>4} {r['viewers']:>6}  {r['bigo_id']:<12} {r['nickname']}")
    print("CSV:", out)

if __name__ == "__main__":
    main()
