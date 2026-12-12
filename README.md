# Bigo Live – ghi hình & thống kê

## Notebook ghi hình (Kaggle / Colab)
| File | Dùng để |
|---|---|
| `bigo_kaggle_auto.ipynb` | Kaggle: tự quét tab Việt Nam, lọc nữ theo hồ sơ, AI (SigLIP) chọn phòng "trò chuyện" rồi tự ghi. ID trong `USERNAMES` được ưu tiên cao, ghi suốt phiên. |
| `bigo_kaggle.ipynb` | Kaggle: chỉ ghi danh sách cố định `USERNAMES`, không quét tìm thêm (`AUTO_PICK = False`). Cùng code với bản auto: gộp video trong lúc ghi, tự khởi động lại rust-srec. |
| `kaggle_recover_cell.py` | Ô cuối độc lập: dừng ghi, gộp video `<nickname> - <tiêu đề> - <ngày giờ>.mp4`, nén zip để tải. |
| `scratchpad.ipynb` | Bản Colab. |
| `tools/make_nb_kaggle_auto.py` | Sinh lại 2 notebook Kaggle: `python tools/make_nb_kaggle_auto.py bigo_kaggle_auto.ipynb` và `... bigo_kaggle.ipynb fixed` |

Trên Kaggle: bật Internet, chạy bằng **Save Version → Save & Run All** để giữ file trong `/kaggle/working`.

Ghi hình dùng [rust-srec](https://github.com/hua0512/rust-srec) (notebook tự tải bản phát hành; không nằm trong repo này).

## `bigo-vietnam-ranking/`
- `collector/source_probe.py` – đọc danh sách phòng công khai tab Việt Nam trên bigo.tv (Playwright).
- `ranking/top_female.py` – xếp hạng phòng nữ theo số người xem.
- `analysis/female_activity.py` – chụp khung hình live + tiêu đề, AI đánh giá hoạt động.
- `experiments/clip_test/` – thử nghiệm CLIP/SigLIP.
- `reports/SOURCE_VALIDATION_REPORT.md` – báo cáo kiểm chứng nguồn dữ liệu.

Chạy cục bộ cần `rust-srec.exe` ở `srec-local/` hoặc đặt biến môi trường `SREC_EXE`.

Video, ảnh và dữ liệu thu thập không được đưa lên repo (xem `.gitignore`).

## CI
GitHub Actions (`.github/workflows/ci.yml`) chạy mỗi lần push: kiểm tra cú pháp `.py` và notebook, notebook khớp với `tools/`, không có cookie/token/video trong repo, và thử gộp video trên đoạn `.flv` giả. Chạy cục bộ: `pytest tests` (cần ffmpeg).
