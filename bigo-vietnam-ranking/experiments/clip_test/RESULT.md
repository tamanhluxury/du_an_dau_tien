# Thử nghiệm CLIP / SigLIP – 10/12/2026 khoảng 11:00

Mục đích: xem AI miễn phí chạy trên CPU có biết streamer nữ đang làm gì không.

## Cách làm
1. `fetch_covers.py`: lấy ảnh bìa của 10 phòng nữ (gender = 1) đông người xem nhất trong tab Việt Nam.
2. `grab_frames.py`: dùng rust-srec ghi 45 giây (đường native, khách), sau đó ffmpeg cắt 2 khung/phòng. **6/10 phòng ghi được.** 4 phòng thất bại, nhiều khả năng do rust-srec giới hạn số luồng ghi cùng lúc (chưa kiểm tra).
3. `classify.py`: phân loại zero-shot với 10 nhãn (hát, trò chuyện, nhảy, ngoài trời, ăn uống, chơi nhạc cụ, game, PK/nhiều người, phòng trống, ảnh đồ họa). Chạy trên CPU, giới hạn 2 luồng.
4. Ảnh tổng hợp có nhãn: `data/clip_sheet.jpg`.

## Kết quả (đối chiếu bằng mắt)
Thực tế: cả 6 khung hình live đều là **một cô gái ngồi trước camera trò chuyện** (có filter mặt, tai nghe, 1 phòng có micro). Không có PK, không hát rõ ràng, không ngoài trời.

| Mô hình | Tốc độ (2 luồng CPU) | Khung live: nhãn đứng đầu | Đúng |
|---|---|---|---|
| OpenAI CLIP ViT-B/32 | 0,12 s/ảnh | PK/nhiều người (9), ăn uống (3) | **0/12** |
| Google SigLIP base | 0,25 s/ảnh | trò chuyện (10), nhảy (1), hát (1) | **10/12** |

Ảnh bìa: hoàn toàn khác khung hình live (ảnh chân dung chụp đẹp, ảnh sự kiện), nên phân loại ảnh bìa không cho biết họ đang làm gì.

## Kết luận
- **Ảnh bìa vô dụng**: phải dùng khung hình live.
- **SigLIP dùng được, CLIP B/32 thì không.** SigLIP nhận đúng "trò chuyện" ở 10/12 khung.
- Từ một khung hình, AI **không phân biệt được hát với nói chuyện**: cùng là người ngồi trước camera. Muốn biết "đang hát" phải nghe âm thanh, ví dụ dùng mô hình nhận diện âm nhạc chạy trên CPU (YAMNet, PANNs). Chưa thử.
- Mẫu nhỏ (6 phòng, 1 thời điểm), chưa đủ để kết luận độ chính xác chung.
