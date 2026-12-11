# SOURCE VALIDATION REPORT – BIGO Vietnam Ranking (Milestone 1)

- Ngày kiểm tra: 10/12/2026, 10:25–10:27 (giờ Việt Nam, UTC+7)
- Môi trường: Windows 11, Python 3.10.11, Playwright 1.59.0 (Chromium headless), mạng dân dụng tại TP.HCM
- Số lần chạy: **1 lần** (theo yêu cầu người vận hành; prompt gốc yêu cầu 4 lần cách nhau 15 phút, xem mục 8)
- Script: `collector/source_probe.py` (lần chạy chính); `collector/explore.py`, `collector/inspect_vn_tab.py`, `collector/inspect_fields.py` (khám phá)
- Bằng chứng: thư mục `reports/evidence/`

## Kết luận: **CONDITIONAL GO**

Có thể xây dựng hệ thống Top 100, nhưng **chỉ là Top 100 trong danh sách tab "Việt Nam" mà BIGO tự hiển thị** trên trang TOP live, không phải Top 100 toàn bộ phòng live của người Việt. Còn hai điều kiện chưa kiểm chứng: độ ổn định qua nhiều lần chạy (mới chạy 1 lần) và số phòng vào giờ thấp điểm (có thể dưới 100). Các điều kiện và rủi ro được nêu ở mục 8 và 9.

---

## 1. Nguồn dữ liệu đã kiểm tra

| Trang | URL thực tế | Kết quả |
|---|---|---|
| Trang chủ | `https://www.bigo.tv/` → tự chuyển sang `https://www.bigo.tv/vi/` | 16 thẻ phòng thuộc nhiều nước (Nhật, Hàn, Trung, Ả Rập...). Không có bộ lọc quốc gia. |
| **Live / TOP live** | `https://www.bigo.tv/vi/show/` | Có mục **"TOP live"** với tab quốc gia: Toàn bộ, USA, **Việt Nam**, Indonesia, Brazil, Saudi Arabia, Thêm. **Dùng làm nguồn.** |
| Trang phòng | `https://www.bigo.tv/vi/<bigo_id>` | Dùng để đối chiếu. |

Trả lời các câu hỏi ở mục 3.1:

| # | Câu hỏi | Kết quả |
|---|---|---|
| 1 | Có trang Top Streams? | Có: mục "TOP live" ở `/vi/show/` |
| 2 | Có chọn Vietnam? | Có: nút tab "Việt Nam" |
| 3 | Không cần đăng nhập? | Đúng: trình duyệt mới, không cookie, vẫn xem được đủ danh sách |
| 4 | Có viewer count? | Có: `.viewer-num` trên mỗi thẻ |
| 5 | Có nickname? | Có: `.name-box` |
| 6 | Có BIGO ID? | Có: trong `href` của thẻ (`/vi/<bigo_id>`). Room ID không hiển thị trong DOM. |
| 7 | Có URL phòng? | Có: `https://www.bigo.tv/<bigo_id>` |
| 8 | Có avatar? | Có: `background-image` của `.room-avatar` (URL có token hết hạn, xem mục 8) |
| 9 | Phân trang / tải thêm? | Có: cuộn xuống thì trang tự tải thêm 30 phòng mỗi lần, cho tới khi hết |
| 10 | Truy cập lại sau 15 phút? | **Chưa kiểm chứng** (chỉ chạy 1 lần). Đã tải lại sau 60 giây thì vẫn thành công. |

## 2. Ảnh chụp màn hình

| File | Nội dung |
|---|---|
| `evidence/explore_www_bigo_tv.png` | Trang chủ |
| `evidence/explore_www_bigo_tv_vi_show.png` | Trang TOP live, tab "Toàn bộ", có hàng nút quốc gia |
| `evidence/run_20261210-102508_vn_top.png` | Tab Việt Nam vừa mở |
| `evidence/run_20261210-102508_vn_full.png` | Tab Việt Nam sau khi cuộn hết (166 thẻ) |
| `evidence/room_1099390579.png`, `evidence/room_1131345270.png` | Trang phòng dùng để đối chiếu |

## 3. DOM selector thực tế (quan sát ngày 10/12/2026)

| Mục đích | Selector |
|---|---|
| Nút tab Việt Nam | `.first-few-list button.country-item[title="Việt Nam"]` (tab đang chọn có thêm class `country-item__active`) |
| Thẻ phòng | `a:has(.viewer-num)`, ví dụ `<a href="/vi/1099390579" title="Mylove. Baby💋">` |
| BIGO ID | `href` của thẻ, dạng `/vi/(\d+)` |
| Nickname | `.name-box` |
| Số người xem | `.viewer-num` |
| Avatar | `.room-avatar` → `style="background-image: url(...)"` |
| Tiêu đề phòng | `.room-name` (rỗng ở các thẻ đã xem) |

HTML mẫu của thẻ: `evidence/vn_card_sample.html`.

Lưu ý: các class có thuộc tính Vue (`data-v-48dd2486`, `data-v-cec2c504`) có thể đổi khi BIGO cập nhật trang. Collector phải báo lỗi selector khi không tìm thấy thẻ, không được đoán vị trí khác.

## 4. Cấu trúc dữ liệu (một bản ghi đã chuẩn hóa, dữ liệu thật)

```json
{
 "platform": "bigo",
 "region_tab": "VN",
 "bigo_id": "1099390579",
 "nickname": "Mylove. Baby💋",
 "avatar_url": "https://esx.bigo.sg/as/live-enhancer/ls5/01wKZJJxAFns.jpg?auth-token=…",
 "room_url": "https://www.bigo.tv/1099390579",
 "viewers": 508,
 "collected_at": "2026-12-10T10:25:44+07:00"
}
```

Toàn bộ 166 bản ghi nằm trong `evidence/run_20261210-102508.json` (khóa `rooms`).

### Quan sát thêm (chỉ đọc traffic của chính trang, không tự gọi API)
Khi bấm tab, trang tự tải `https://ta.bigo.tv/official_website/OInterfaceWeb/vedioList/5?tabType=VN&ignoreUids=…&fetchNum=30`. Mẫu phản hồi: `evidence/vn_page_response_sample.json`.
- Mỗi phòng có `user_count` (đúng bằng số `.viewer-num`), `bigo_id`, `owner` (UID), `room_id`, `nick_name`, `country`, `country_name`.
- `country` và `country_name` **rỗng ở mọi phòng**.

Collector đề xuất chỉ đọc DOM, không gọi endpoint này trực tiếp (xem mục 9).

## 5. Ý nghĩa của viewer count

**Kết luận: là số người đang xem đồng thời (concurrent), không phải tổng lượt xem.**

Bằng chứng:
0. Trên giao diện, số này đi kèm biểu tượng hình người (ảnh `evidence/run_20261210-102508_vn_top.png`).
1. Số trên thẻ đến từ trường `user_count` (số người dùng đang ở trong phòng), không phải trường kiểu lượt xem.
2. Đọc lại sau khoảng 60 giây: trong 60 phòng có mặt ở cả hai lần, **21 phòng giảm**, 37 tăng, 2 giữ nguyên. Tổng lượt xem cộng dồn không thể giảm.

Giới hạn: BIGO không có tài liệu công khai định nghĩa `user_count`, nên có thể con số này gồm cả tài khoản ẩn hoặc bot trong phòng.

## 6. Phân loại quốc gia

**Không xác định được BIGO phân loại "Việt Nam" theo tiêu chí nào.**
- Trường `country` để trống, và giao diện không giải thích tab.
- Theo thử nghiệm đơn giản: 99/166 nickname (60%) có chữ có dấu tiếng Việt. Phần còn lại dùng ký tự trang trí hoặc tiếng Anh, nên không kết luận được gì thêm.
- Không được khẳng định mọi phòng trong danh sách là streamer Việt Nam, hoặc danh sách gồm **mọi** phòng Việt Nam. Tab có thể dựa trên khu vực đề xuất của BIGO.

## 7. Kết quả kiểm thử (1 lần)

| Chỉ số | Lần 1 (10:25:08) |
|---|---|
| HTTP status trang | 200 |
| Thời gian mở và bấm tab | 7,3 s |
| Thời gian cuộn tải hết | 24,3 s (8 lần cuộn) |
| Số thẻ sau mỗi lần cuộn | 60 → 90 → 120 → 150 → 166 → 166… |
| Số mục mỗi lần trang tải | 30, 30, 30, 30, 30, 16, **0** (nguồn đã hết) |
| Tổng phòng tìm thấy | **166** |
| Có viewer count | 166 |
| Có ID ổn định | 166 |
| Trùng lặp | 0 |
| URL hợp lệ | 166 |
| Có nickname | 166 |
| Có avatar | 166 |
| Phòng hợp lệ, không trùng | **166** |
| **Coverage** | **166 / 166 = 100%** |
| Viewer = 0 | 1 phòng (`1119311873`) |
| Viewers lớn nhất / trung vị / nhỏ nhất | 508 / 75 / 0 |
| Ngưỡng hạng 100 | 70 người xem |
| Tổng viewer đồng thời (166 phòng) | 17.910 |
| Thứ tự trên trang có sắp theo viewers không | **Không**, phải tự sắp xếp |
| Lỗi | Không |

Top 10 theo viewers (dữ liệu thật lúc 10:25):

| Hạng | Viewers | BIGO ID | Nickname |
|---|---:|---|---|
| 1 | 508 | 1099390579 | Mylove. Baby💋 |
| 2 | 478 | 1143969023 | huab 10/12🎂 |
| 3 | 460 | 919870500 | 🎙️Ruby✨✨✨ |
| 4 | 459 | 1069291414 | 🪷Sennn🍀🪷 |
| 5 | 452 | 1058195152 | Bèo Baby |
| 6 | 451 | 950457800 | Cᴬᴺᴰᵞ ˢʷᵉᵉᵗ💫 |
| 7 | 447 | 1144423961 | 𝑪𝒉𝒖🌻 |
| 8 | 424 | 395511369 | ID:Thảo Ngân |
| 9 | 379 | 1131345270 | 𝙳𝚒 𝙱𝚊𝚎 🫧 |
| 10 | 364 | 1132324798 | 𝐃𝐢🍓 |

## 8. Hạn chế

1. **Mới chạy 1 lần.** Chưa chứng minh nguồn ổn định sau mỗi 15 phút, chưa biết BIGO có chặn (403/429/CAPTCHA) khi truy cập đều đặn, chưa biết số phòng thay đổi theo giờ thế nào.
2. **Số phòng có thể dưới 100 vào giờ thấp điểm.** Lúc 10:25 sáng có 166 phòng. Sáng sớm hoặc khuya có thể ít hơn 100. Khi đó hệ thống chỉ được hiển thị số phòng thật có, không bù thêm.
3. **Không phải toàn bộ Việt Nam.** Danh sách do BIGO chọn và giới hạn (lần này dừng ở 166). Không rõ tiêu chí, không biết có thiếu phòng Việt Nam lớn hay không. Cần ghi rõ trên dashboard: "Top 100 trong danh sách TOP live – Việt Nam của BIGO".
4. **Phân bố số người xem lạ.** Không phòng nào vượt 508, và nhiều phòng nằm trong khoảng 400–500. Tab "Toàn bộ" cùng lúc có phòng 3.883 người xem. Có thể đúng thực tế, hoặc BIGO giới hạn hay làm tròn con số. Chưa kiểm chứng được.
5. **ID.** Trong DOM chỉ có `bigo_id`. Người dùng BIGO có thể đổi `bigo_id`, nhưng tôi chưa kiểm chứng điều này. UID (`owner`) ổn định hơn nhưng chỉ có trong phản hồi API, không có trong DOM.
6. **Avatar có hạn dùng.** URL avatar chứa `auth-token` có hạn. Chỉ lưu tạm và lấy lại mỗi lần, không coi là link cố định.
7. **Selector phụ thuộc giao diện.** Selector phụ thuộc giao diện Vue của BIGO và có thể đổi bất cứ lúc nào.
8. **Phải tải trình duyệt đầy đủ.** Mỗi lần chạy mất khoảng 35 giây (mở trang và cuộn) cùng tài nguyên của Chromium.

## 9. Điều khoản nền tảng và rủi ro

- `robots.txt` (`evidence/robots.txt`):
  - `/vi/show/` **không bị cấm**.
  - Có dòng `Disallow: /openOfficialWeb/vedioList/*` trên www.bigo.tv. Đường dẫn này khác với endpoint trang đang dùng (`ta.bigo.tv/official_website/OInterfaceWeb/vedioList/…`), nhưng cho thấy BIGO **không muốn robot đọc trực tiếp API danh sách**.
  - → Collector nên đọc DOM của trang `/vi/show/` như người xem bình thường, **không gọi thẳng API vedioList**.
- Thỏa thuận người dùng (`evidence/agreement.txt`, cập nhật 17/01/2025):
  - Không có điều khoản cấm thu thập tự động một cách rõ ràng.
  - Có cấm vượt qua cơ chế bảo vệ, dịch ngược, và gây ảnh hưởng tới hoạt động dịch vụ.
  - Có ghi "toàn bộ văn bản, dữ liệu, hình ảnh… trong Dịch vụ là tài sản của BIGO LIVE".
  - → Dùng nội bộ hoặc phân tích cá nhân, chạy 1 lần mỗi 15 phút, rủi ro thấp. **Công khai website** có hiển thị avatar và dữ liệu của BIGO thì có rủi ro bản quyền. Nên hỏi ý kiến pháp lý hoặc xin phép BIGO trước khi công khai.
- Tải lên BIGO: 1 lần mỗi 15 phút, mỗi lần khoảng 1 trang và 6 request danh sách, tương đương một người dùng xem trang. Không đăng nhập, không vượt CAPTCHA.

## 10. Đánh giá chi phí

| Hạng mục | Chi phí |
|---|---|
| API trả phí | 0 USD (không dùng) |
| Phần mềm | 0 USD (Python, Playwright, SQLite, Streamlit) |
| VPS 2 vCPU / 2–4 GB | khoảng 4–12 USD/tháng (chi phí duy nhất) |
| Tài nguyên mỗi lần chạy | khoảng 35 giây Chromium headless, RAM ước khoảng 300–500 MB lúc chạy (chưa đo trên VPS) |

## 11. Đối chiếu tiêu chí GO

| Tiêu chí | Kết quả |
|---|---|
| Dữ liệu công khai, không cần đăng nhập | ✅ Đạt |
| Có viewer count (concurrent) | ✅ Đạt (có bằng chứng số giảm khi đọc lại) |
| Có định danh ổn định | ⚠️ Đạt một phần (`bigo_id`; chưa kiểm chứng việc đổi ID) |
| ≥ 100 phòng hợp lệ | ✅ 166 phòng lúc 10:25; ⚠️ chưa kiểm tra giờ thấp điểm |
| Ổn định mỗi 15 phút | ❓ Chưa kiểm chứng (1 lần chạy) |
| Không vi phạm điều khoản | ⚠️ Đọc trang công khai thì không thấy vi phạm; công khai lại dữ liệu có rủi ro bản quyền |

→ **CONDITIONAL GO.**

Điều kiện trước khi chạy chính thức:
1. Chạy `source_probe.py` theo lịch trong 24 giờ đầu ở Milestone 2, để đo độ ổn định và số phòng theo giờ.
2. Ghi rõ phạm vi dữ liệu trên giao diện.
3. Quyết định dùng nội bộ hay công khai sau khi cân nhắc rủi ro ở mục 9.

---

## 12. Bổ sung (10:33): lọc streamer nữ

Yêu cầu mới: chỉ xếp hạng **streamer nữ** theo số người xem đồng thời.

- Trên trang **không có** bộ lọc giới tính, DOM cũng **không có** trường giới tính.
- Dữ liệu chính trang tự tải về (`vedioList/5?tabType=VN`) có trường `data2.gender`. `source_probe.py` giờ đọc trường này **thụ động** từ phản hồi mà trang nhận (không tự gọi API), cùng với `uid` (owner) và `room_id`.
- Ý nghĩa của từng giá trị, xác định bằng cách chụp thẻ phòng theo từng giá trị (`evidence/gender/sheet_g*.png`):

| gender | Số phòng (10:33) | Đối chiếu ảnh bìa | Kết luận |
|---|---:|---|---|
| 1 | 93 | 8/8 thẻ là nữ | **Nữ** |
| 0 | 48 | các thẻ nhìn rõ đều là nam | Nam |
| 2 | 9 | 7 nữ, 1 nam | Chưa rõ (có thể là không khai báo) |
| 3 | 1 | không rõ | Chưa rõ |

Giới hạn:
- Đây là giới tính **do streamer tự khai trên hồ sơ BIGO**, không phải giới tính thật.
- Bảng trên chỉ dựa vào 8 mẫu cho mỗi giá trị.
- Ví dụ "huab 10/12🎂" (460 người xem, ảnh bìa là nữ) có `gender = 2`, nên **không** lọt vào danh sách mặc định. Dùng `--include-unknown` để lấy thêm nhóm 2/3.
- Lúc 10:33 chỉ có **93 phòng nữ**, chưa đủ 100. Bảng phải hiển thị đúng số phòng thật có.
- Trường này không có trong DOM, nên phụ thuộc vào cấu trúc phản hồi của trang (chỉ đọc, không gọi API). Nếu BIGO đổi cấu trúc, collector phải báo lỗi chứ không được đoán giới tính.

Script: `ranking/top_female.py` tạo `reports/top_female_<run>.csv`.
