# Dữ liệu thử tự tạo

**Toàn bộ dữ liệu trong thư mục này là bịa.** Không dòng nào chép từ Criteo, ASOS hay GA4. Chỉ cấu trúc (tên cột, thứ tự cột, kiểu lồng nhau) giống dữ liệu thật. Các con số không nói lên điều gì về quảng cáo hay khách hàng thật.

| File | Nội dung |
|---|---|
| `criteo_mini.csv.gz` | 2.635 người, 3 đoạn, đoạn 2 có nhóm chứng thiếu người |
| `asos_mini.csv` | 38 dòng, 4 thí nghiệm, 5 cặp so sánh |
| `ga4_events_mini.jsonl` | 73 event, 15 người, 18 phiên |
| `expected.json` | Đáp án tính tay (phép tính ở dưới) |
| `make_fixtures.py` | Tạo lại ba file dữ liệu, chỉ dùng thư viện chuẩn. Không tạo `expected.json` |

```bash
uv run --no-sync python tests/fixtures/make_fixtures.py
```

Chạy lại cho ra file giống từng byte trên cùng bản Python (gzip ghi `mtime=0`, không ghi tên file). Bản zlib khác có thể nén khác byte nhưng nội dung giải nén không đổi.

---

## 1. Criteo thu nhỏ

Cột theo đúng thứ tự file thật: `f0..f11,treatment,conversion,visit,exposure`. `rn` là số thứ tự dòng dữ liệu, bắt đầu từ 1.

### 1.1 Khối và đoạn

| Khối | `treatment` | Số dòng | `rn` | Thuộc đoạn |
|---|---|---:|---|---|
| 1 | 1 | 1.050 | 1–1050 | 1 |
| 2 | 0 | 305 | 1051–1355 | 185 dòng đầu thuộc đoạn 1, 120 dòng sau thuộc đoạn 2 |
| 3 | 1 | 680 | 1356–2035 | 2 |
| 4 | 0 | 90 | 2036–2125 | 3 |
| 5 | 1 | 510 | 2126–2635 | 3 |

- Ranh giới 1|2 ở sau `rn` 1235, **nằm giữa khối 2**.
- Ranh giới 2|3 ở sau `rn` 2035, **trùng chỗ đổi nhóm**.
- Đoạn 1: chứng = round(1050 × 3/17) = round(185,29) = 185. n = 1235, 0,85n = 1049,75, lệch 0,25 người.
- Đoạn 2: thử = 120 × 17/3 = 680, lệch 0. Đoạn 3: thử = 90 × 17/3 = 510, lệch 0.
- Đặc trưng đổi rõ ở ranh giới giữa khối: trung bình `f0` của phần chứng đoạn 1 (`rn` 1051–1235) là 20,8, của phần chứng đoạn 2 (`rn` 1236–1355) là 12.

**Cách chia có duy nhất không: không, nếu chỉ dựa vào tỷ lệ 85/15.** Cần thêm hai quy ước:

1. **Mỗi đoạn gồm đúng một dải nhóm thử và một dải nhóm chứng** (dải có thể là một phần của khối), tương đương "chia được nhiều đoạn nhất". Không có quy ước này thì gộp đoạn vẫn đúng 85/15: `rn` 1–2035 (1.730 thử / 1.729,75), 1236–2635 (1.190 / 1.190), cả file (2.240 / 2.239,75).
2. **Chọn điểm cắt lệch ít nhất (làm tròn gần nhất).** Với ngưỡng "lệch dưới 1 người" thì cắt đoạn 1 ở 186 dòng chứng cũng hợp lệ (0,85 × 1236 = 1050,6, lệch 0,6). Khi đó đoạn 2 còn 119 dòng chứng ứng với 674 dòng thử, và đoạn 3 không còn khớp. Đáp án đúng: 185.

### 1.2 Thiết kế

Mỗi người có một "loại" ẩn: **s** (sẽ thấy quảng cáo nếu vào nhóm thử) hoặc **u**. Đặc trưng j = `base` của đoạn + `shift` × (loại s), cộng nhiễu có tổng đúng bằng 0 trong từng ô (đoạn × nhóm × loại). `f0` không nhiễu; `f1` nhiễu ±1 (ô lẻ có một dòng không nhiễu); `f2..f11` nhiễu nhỏ. Vì tổng nhiễu bằng 0 nên mọi trung bình tính được bằng tay. Mọi giá trị là phân số nhị phân nên cộng không sai số làm tròn.

| Đoạn | Thử: tổng / s | Chứng: tổng / s | Tỷ lệ s ở thử, chứng |
|---|---|---|---|
| 1 | 1050 / 210 | 185 / 37 | 0,2 ; 0,2 (đúng) |
| 2 | 680 / 170 | 120 / **0** | 0,25 ; **0** (hỏng) |
| 3 | 510 / 51 | 90 / 9 | 0,1 ; 0,1 (đúng) |

Trong nhóm thử, `exposure` = 1 đúng với người loại s. Trong nhóm chứng `exposure` luôn bằng 0.

`base` (đoạn 1 / 2 / 3) và `shift`: `f0` 20/12/16, +4; `f1` 10/14/12, +2; `f3` 4/2/3, −1; `f4` 10/11/10,5, **0**; `f7` 5/5/5, **0**; `f9` 16/24/20, +8. Các cột khác xem `FEATURES` trong script.

### 1.3 Số đếm và hiệu quả

| Đoạn | Visit thử (s + u) / chứng (s + u) | Chuyển đổi thử (s + u) / chứng (s + u) |
|---|---|---|
| 1 | 126 + 126 = 252 / 15 + 22 = 37 | 42 + 21 = 63 / 3 + 2 = 5 |
| 2 | 102 + 51 = 153 / 12 | 17 + 5 = 22 / 1 |
| 3 | 26 + 42 = 68 / 2 + 7 = 9 | 9 + 8 = 17 / 1 + 1 = 2 |

Tổng: thử 2.240, chứng 395, visit 531, chuyển đổi 110, exposure 431 (210 + 170 + 51).

Công thức: ITT = TB thử − TB chứng; CACE = ITT / tỷ lệ thấy trong thử; ngây thơ = TB người đã thấy − TB mọi người chưa thấy (kể cả chứng).

- **Đoạn 1, visit:** ITT = 252/1050 − 37/185 = 0,24 − 0,2 = 0,04 (4 điểm phần trăm); CACE = 0,04/0,2 = 0,2; ngây thơ = 126/210 − (126 + 37)/(840 + 185) = 0,6 − 163/1025 = 0,440976.
- **Đoạn 1, chuyển đổi:** ITT = 0,06 − 5/185 = 0,032973; CACE = 0,164865; ngây thơ = 42/210 − (21 + 5)/1025 = 0,174634.
- **Đoạn 2, visit:** hiệu số = 0,225 − 0,1 = 0,125; chia 0,25 = 0,5; ngây thơ = 0,6 − (51 + 12)/630 = 0,5. Hai số trùng nhau **vì nhóm chứng giống hệt người u**, không phải vì ngây thơ đúng (K2). Đây không phải hiệu quả nhân quả.
- **Đoạn 3, visit:** ITT = 68/510 − 0,1 = 1/30; CACE = 1/3; ngây thơ = 26/51 − (42 + 9)/549 = 0,416908.
- **Gộp 3 đoạn, visit:** 473/2240 − 58/395 = 0,064325.

### 1.4 λ và cân bằng

λ_j = n_U (x̄_C − x̄_U) / [n_E (x̄_E − x̄_C)], trong đó U và E chỉ lấy trong nhóm thử.

| Đoạn | `f0`: T, C, E, U | λ từ `f0` |
|---|---|---|
| 1 | 20,8 ; 20,8 ; 24 ; 20 | 840 × 0,8 / (210 × 3,2) = 672/672 = **1** |
| 2 | 13 ; 12 ; 16 ; 12 | 510 × 0 / (170 × 4) = **0** |
| 3 | 16,4 ; 16,4 ; 20 ; 16 | 459 × 0,4 / (51 × 3,6) = 183,6/183,6 = **1** |

- Mọi đặc trưng có `shift` ≠ 0 cho cùng λ đó. `f4`, `f7` có `shift` = 0 nên λ là 0/0: **không cho thông tin**, hàm gộp phải bỏ qua hoặc cho trọng số 0, không được ra NaN.
- SMD lớn nhất T−C: đoạn 1 và 3 bằng 0. Đoạn 2 ở `f0`: hiệu 13 − 12 = 1; phương sai thử (ddof = 1) = 0,25 × 0,75 × 16 × 680/679, chứng = 0; SMD = 1/√(phương sai thử / 2) = **0,815896** (ddof = 0 cho 0,816497).
- SRM từng đoạn đều đẹp dù đoạn 2 hỏng (K1).

### 1.5 Tổng và tích chéo

`expected.json` → `criteo.moments` có 9 ô (đoạn × T/C × E/U). Cách tính: `f0` là hằng v0 theo loại, `f1` = v1 ± 1. Do đó Σf0 = n·v0, Σf1 = n·v1, Σf0f0 = n·v0², Σf0f1 = n·v0·v1, Σf1f1 = n·v1² + số dòng có nhiễu, Σf0·visit = v0 × visit.

Ví dụ ô chứng đoạn 1 (37 người s với v0 = 24, v1 = 12; 148 người u với v0 = 20, v1 = 10): Σf0 = 888 + 2960 = 3848; Σf0f0 = 21312 + 59200 = 80512; Σf0f1 = 10656 + 29600 = 40256; số dòng có nhiễu = 36 + 148 = 184 nên Σf1f1 = 5328 + 14800 + 184 = 20312; Σf0·visit = 24 × 15 + 20 × 22 = 800.

### 1.6 Bẫy

| Dòng | Thử bẫy | Làm sai thì ra |
|---|---|---|
| `rn` 1–1050 toàn nhóm thử | K5: lấy n dòng đầu làm mẫu | Mẫu 1.050 dòng không có ai ở nhóm chứng |
| `rn` 1051–1355 một khối, hai đoạn | Chỉ cắt ở chỗ đổi nhóm | Khối đầu 1.355 dòng có tỷ lệ thử 0,775 |
| Đoạn 1 lệch 0,25 người | Đòi 85/15 đúng tuyệt đối | Không chia được |
| 26 dòng trùng thừa: 10 cặp ± ở đoạn 1 (thử, u) và 5 cặp ± ở đoạn 2 (chứng) dùng lại nhiễu | K8: khử trùng | 2.609 dòng thay vì 2.635 |
| Đoạn 2 | K1, K2 | SRM đẹp nhưng SMD 0,82 và λ = 0 |
| Cả 3 đoạn | K6: gộp | ITT visit gộp 0,0643, trong khi đoạn 1 là 0,04 và đoạn 3 là 0,033 |
| λ | Đổi chỗ n_U, n_E; hoặc bỏ trọng số | Đoạn 1 ra (210/840)² = 0,0625 nếu đổi chỗ; 0,8/3,2 = 0,25 nếu bỏ trọng số |

Tính chất giữ như file thật: `exposure` = 0 ở mọi dòng chứng; không có `conversion` = 1 khi `visit` = 0.

Fixture phóng đại so với dữ liệu thật (SMD đoạn hỏng 0,82, đoạn đúng đúng bằng 0). Không dùng nó để chỉnh ngưỡng.

---

## 2. ASOS thu nhỏ

Tiêu đề đúng file thật. Chỉ số 1 là nhị phân: `variance` = mean × (1 − mean), giống file thật. Chỉ số 2, 3, 4 không nhị phân. Mã thí nghiệm `fix001`–`fix004` là bịa.

| Thí nghiệm | Biến thể | Chỉ số | Mốc | Số dòng | Dùng để |
|---|---|---|---|---:|---|
| `fix001` | 1 | 1–4 | 1, 2, 3, 4 | 16 | Có ý nghĩa giữa chừng rồi mất |
| `fix002` | 1, 2 | 1, 2 | 1, 2 | 8 | Hai biến thể chung nhóm chứng |
| `fix003` | 1 | 1 | 1, 2 | 2 | Lệch tỷ lệ |
| `fix004` | 1 | 1–4 | 0,5, 1, 2 | 12 | Phương sai trống hoặc 0 |

Tổng 38 dòng, 4 thí nghiệm, 5 cặp.

### 2.1 Phương sai trống hoặc bằng 0 (K12)

Đếm **dòng** có ít nhất một bên trống hoặc bằng 0, đều thuộc `fix004`: 4 dòng ở mốc 0,5 (chưa có ai, toàn 0); mốc 1: chỉ số 2 (trống cả hai), chỉ số 3 (chỉ trống `variance_t`), chỉ số 4 (chỉ `variance_c` = 0). **Đáp án 7.** Làm sai: chỉ đếm trống ra 2; đòi cả hai bên ra 5; đếm ô thay vì dòng ra 12.

Mốc 0,5 của cặp `fix004/1` không tính được z (0/0): phải trả "không tính được", không phải NaN lọt vào đếm, cũng không phải 0 có ý nghĩa.

### 2.2 z của chỉ số 1

z = (mean_t − mean_c) / √(variance_c/count_c + variance_t/count_t). Có ý nghĩa khi |z| > 1,959964.

Cặp `fix001/1`, mean_c = 0,1, hai nhóm cùng cỡ n:

| Mốc | n | mean_t | Tổng phương sai / n | SE | z |
|---|---:|---:|---|---:|---:|
| 1 | 1.000 | 0,12 | (0,09 + 0,1056)/1000 | 0,013986 | 1,430031 |
| 2 | 4.000 | 0,12 | 0,1956/4000 | 0,006993 | **2,860063** |
| 3 | 9.000 | 0,111 | (0,09 + 0,098679)/9000 | 0,004579 | **2,402438** |
| 4 | 16.000 | 0,105 | (0,09 + 0,093975)/16000 | 0,003391 | 1,474520 |

Có ý nghĩa ở mốc 2 và 3, mất ở mốc cuối. Dùng phương sai gộp (pooled) thay công thức trên cho 1,429301; 2,858602; 2,402053; 1,474470: khác ít nhất 5e-5.

z trong `expected.json` làm tròn 6 chữ số thập phân: test so với **dung sai tuyệt đối 1e-6** (sai số làm tròn tối đa 5e-7). Các đáp án Criteo dạng phân số ghi đủ độ chính xác của số thực: so với dung sai 1e-12 (riêng SMD đoạn 2 ghi 9 chữ số thập phân, dung sai 1e-9).

z các cặp khác ở `expected.json`. Trên 5 cặp: 2 cặp từng có ý nghĩa (`fix001/1`, `fix002/2`), 1 cặp có ý nghĩa ở mốc cuối (`fix002/2`), 1 cặp có rồi mất (`fix001/1`).

### 2.3 SRM, giả định 50/50 (K11)

χ² = (count_c − count_t)² / (count_c + count_t), p = erfc(√(χ²/2)), lấy ở **mốc cuối**.

- `fix003/1`: (10500 − 9500)²/20000 = **50**, p = erfc(5) = 1,537e-12. Chỉ được nói "nghi SRM nếu thiết kế là 50/50".
- Bốn cặp còn lại có p > 0,6.
- Làm sai: cộng số người qua các mốc (số đã tích lũy sẵn) ra χ² = 1500²/30000 = 75.

---

## 3. GA4 thu nhỏ

Mỗi dòng là một event, tên trường và kiểu lồng nhau theo bảng `events_*`: `event_params` là mảng `{key, value:{string_value, int_value, float_value, double_value}}`; `device.category`; `traffic_source.{source, medium, name}`; `ecommerce.{transaction_id, purchase_revenue}`. Chỉ có các trường phễu cần.

`event_date` theo múi giờ giả định cố định UTC−8. `event_timestamp` là micro giây UTC. Giờ trong bảng dưới là giờ địa phương. Thứ tự dòng trong file không phải lúc nào cũng là thứ tự thời gian.

Ký hiệu: S `session_start`, V `view_item`, A `add_to_cart`, B `begin_checkout`, P `purchase`. "Đóng" là số bước phễu đóng đạt được (0–5).

### 3.1 Cách đếm dùng cho đáp án

1. Phiên = (`user_pseudo_id`, `ga_session_id`). Event không có `ga_session_id` không thuộc phiên nào, nhưng vẫn được đếm trong số event và số người.
2. Phễu đóng: khớp lần lượt, mỗi bước lấy event sớm nhất có thời gian **lớn hơn hoặc bằng** bước trước. Event lặp lại được dùng (A, V, A vẫn đạt A).
3. Phiên không có `session_start` không vào phễu đóng, nhưng vẫn là phiên và vẫn vào phễu mở.
4. Phiên qua nửa đêm không bị tách; ngày của phiên là `event_date` của event đầu tiên.
5. Phễu mở: số phiên có event đó.
6. Thiết bị và kênh của phiên lấy ở event đầu tiên. Kênh = `traffic_source.source / medium` (thu hút lần đầu). NULL, chuỗi rỗng, `<Other>`, `(not set)` gộp thành `unknown`, đồng thời đếm riêng từng loại. `(direct) / (none)` là kênh hợp lệ. Fixture chỉ có `(not set)` ở `transaction_id`, chưa có ở thiết bị hay nguồn.
7. Đơn = `transaction_id` khác NULL, rỗng, `<Other>`, `(not set)`; doanh thu mỗi đơn tính một lần (event sớm nhất).
8. "Phiên có mua" = phiên có event `purchase` bất kỳ. Phân phối người chỉ gồm người có ít nhất một phiên.

Các quy tắc này theo định nghĩa ở mục 5 của `docs/SYSTEM_DESIGN.md`.

### 3.2 18 phiên

| # | Người / sid | Ngày | Thiết bị | Kênh | Event theo thời gian | Event | Đóng |
|---|---|---|---|---|---|---:|---:|
| s1 | 01/100 | 1 | mobile | organic | S V A B P(T-001, 50) | 5 | 5 |
| s2 | 01/200 | 2 | mobile | organic | S V | 2 | 2 |
| s3 | 01/300 | 3 | desktop | organic | S V A B P(T-002, 30) | 5 | 5 |
| s4 | 02/100 | 1 | desktop | direct | S V A | 3 | 3 |
| s5 | 02/202 | 2 | desktop | direct | S V A B P(`<Other>`, 10) | 5 | 5 |
| s6 | 03/101 | 1 | desktop | cpc | S V B P(T-003, 20) | 4 | 2 |
| s7 | 04/101 | 1 | mobile | direct | S A V | 3 | 2 |
| s8 | 05/103 | 2 | mobile | organic | S A V A B | 5 | 4 |
| s9 | 06/104 | 2 | desktop | unknown | S, V và A cùng thời điểm | 3 | 3 |
| s10 | 07/105 | 2 | tablet | unknown (NULL) | S V A B P P (T-004, 40, hai lần cùng thời điểm) | 6 | 5 |
| s11 | 08/106 | 1 | rỗng | unknown (rỗng) | S V A B P(T-005, 25) | 5 | 5 |
| s12 | 08/206 | 2 | rỗng | unknown (rỗng) | S P(T-005, 25) | 2 | 1 |
| s13 | 09/107 | 3 | `<Other>` | organic | V A B P(rỗng, 15) P(`(not set)`, 5) | 5 | 0 |
| s14 | 10/108 | 3 | mobile | unknown (`<Other>`) | S V A B P(NULL, 35) | 5 | 5 |
| s15 | 11/109 | 1→2 | desktop | organic | S V (ngày 1, 23:50) A B P(T-006, 60) (ngày 2) | 5 | 5 |
| s16 | 12/110 | 3 | mobile | cpc | S V (kèm một A không có sid) | 2 | 2 |
| s17 | 13/111 | 3 | mobile | cpc | V S A | 3 | 1 |
| s18 | 14/112 | 3 | NULL | direct | S | 1 | 1 |

Event không có sid (4): một `user_engagement` của `user_01` (có key `ga_session_id` nhưng mọi giá trị NULL), một `add_to_cart` của `user_12`, `first_visit` và `page_view` của `user_15` (không có key). `user_15` không có phiên nào.

### 3.3 Tổng

- Event: 69 trong phiên + 4 = **73**. Theo tên: S 17, V 16, A 15 (13 phiên có A, s8 có hai, thêm một không sid), B 10, P 12, ba event khác.
- Theo `event_date`: ngày 1 = 23, ngày 2 = 28, ngày 3 = 22.
- Người **15**, người có phiên 14. Phiên **18**, mỗi ngày 6.
- Phễu đóng: số phiên có cột "Đóng" ≥ 1..5: **17, 14, 10, 8, 7**.
- Phễu mở: **17, 16, 13, 10, 10** (thiếu S: s13; thiếu V: s12, s18; có A: trừ s2, s6, s12, s16, s18; có B: s1, s3, s5, s6, s8, s10, s11, s13, s14, s15; có P: như B nhưng bỏ s8, thêm s12).
- Theo thiết bị, kênh, ngày: cộng cột "Đóng" theo nhóm; đáp án trong `expected.json`.
- Purchase 12 event. Mã hợp lệ: 6 đơn (T-001..T-006) trên 8 event, 2 event trùng. Không mã: 4 (NULL, rỗng, `<Other>`, `(not set)`). Doanh thu đơn: 50+30+20+40+25+60 = **225**; không mã 10+15+5+35 = 65; trùng 40+25 = 65; cộng hết 355.
- (số phiên, số phiên có mua) × người: (1,0) × 6 = u04, 05, 06, 12, 13, 14; (1,1) × 5 = u03, 07, 09, 10, 11; (2,1) = u02; (2,2) = u08; (3,2) = u01. Tổng 14 người, 18 phiên, 10 phiên có mua, tỷ lệ 10/18.

### 3.4 Bẫy

| Người / phiên | Bẫy | Làm sai thì ra |
|---|---|---|
| s2: `event_params` ghi `newsletter / email`, `traffic_source` là `google / organic` | K14 | Phiên chuyển sang kênh `newsletter / email` |
| s9–s14, s18 | K15 | Bỏ nhóm không rõ thì mất 5 phiên theo kênh, 4 theo thiết bị |
| `transaction_id` NULL, rỗng, `<Other>`, `(not set)` | K15, K18 | `count(distinct transaction_id)` ra 9 đơn thay vì 6; chỉ quên `(not set)` thì ra 7 |
| 01/100 và 02/100; 03/101 và 04/101 trùng sid | K16 | Gộp theo sid: 16 phiên; đóng **15, 12, 10, 9, 8** (phiên 101 gộp "hoàn tất" mua mà không ai làm đủ) |
| 4 event không sid | K16 | Coi NULL là một phiên: 21 phiên, mở A = 14 |
| s6 bỏ A; s7 A trước V; s13 không có S; s17 V trước S | K17 | Không xét thứ tự (chỉ cần đủ event): đóng 17, 15, 12, 8, 7 |
| s8: A, V, A, B | Event lặp lại | Chỉ lấy lần đầu của mỗi event: đóng 17, 14, 9, 7, 7 |
| s9: V, A cùng thời điểm | Dấu thời gian bằng nhau | Đòi lớn hơn hẳn: đóng 17, 14, 9, 8, 7 |
| s10 (trùng cùng phiên), s12 (trùng ở phiên sau) | K18 | Cộng mọi event: doanh thu 355 |
| s15 qua nửa đêm | Tách phiên theo ngày | 19 phiên; đóng 17, 14, 9, 7, 6 |
| s15 | Lấy ngày từ timestamp theo UTC | Phiên theo ngày 5, 7, 6 thay vì 6, 6, 6 |
| u01 đổi từ mobile sang desktop | Lấy thiết bị đầu tiên của người thay vì của phiên | s3 bị tính là mobile |
| u01, u08 mua ở hai phiên | Phân phối người theo phiên | Trung bình tỷ lệ từng người là 0,512, khác 10/18 = 0,556 |

Nếu "phiên có mua" là phiên đi hết phễu đóng thì phân phối đổi thành (1,0) × 8, (1,1) × 3, (2,1) × 2, (3,2) × 1.
