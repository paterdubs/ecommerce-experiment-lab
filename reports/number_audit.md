# Kiểm toán số

Ngày kiểm: 25/12/2026. Mọi số được tính lại bằng mã riêng trong `reports/audit/` (numpy, scipy, pandas), từ `data/raw/` và từ truy vấn BigQuery viết riêng. Mã này không dùng `explab.stats` và không đọc `analysis/`. Phạm vi: README hai ngôn ngữ, `docs/METHODS.md`, `docs/SYSTEM_DESIGN.md`, các báo cáo trong `reports/`, các file `reports/results/`, `data/published/` và số web hiển thị.

Kiểm hai lượt:

- **Lượt 1**, bản mã ở commit `a174c74`: tìm ra hai lỗi tính, hai chỗ công bố cần sửa và sáu điểm nhỏ.
- **Lượt 2**, bản mã ở commit `b662fad` (sửa các phát hiện trên) cộng ba đoạn sửa ở mục 7.1, 7.2 và 7.3 của `docs/SYSTEM_DESIGN.md`, đưa vào cùng báo cáo này: dựng lại thư mục tạm và chạy lại toàn bộ so sánh. Mọi số đếm dưới đây là của lượt 2.

## Kết luận

- **Số chính đứng vững:** đoạn và cân bằng Criteo, λ, ITT, CACE, ngây thơ, độ nhạy, A/A, kết quả ASOS, số kiểm soát và phễu GA4, cỡ mẫu của bản thiết kế thí nghiệm.
- **Các phát hiện của lượt 1 đã được xử lý**, mỗi mục ghi tình trạng bên dưới. Không còn lỗi tính nào chưa xử lý trong phần đã kiểm.
- **Còn 24 ô lệch**, đều là khoảng tin cậy theo phiên trong `d_baseline.csv` (điểm C), được giữ nguyên và ghi rõ trong tài liệu.
- Một nhận xét nhỏ mới (điểm G), đã sửa. Phần chưa kiểm nêu ở mục "Chưa kiểm".

## Cách đếm

So từng ô của 33 file trong `reports/results/` với giá trị tính lại (`reports/audit/compare_results.py`, kết quả ở `reports/audit/out/cells.csv`):

| Kết quả | Lượt 1 | Lượt 2 |
|---|---:|---:|
| Khớp | 54.721 | 54.999 |
| Lệch | 58 | 24 |
| Chưa so trong script này | 4.479 | 4.359 |

Lượt 2 so thêm mọi cột của `c_asos_summary.csv` (kể cả các dòng tập con) và hai cột lưu lượng của `d_sample_size.csv`, nên tổng số ô tăng. Lần chạy đầu của lượt 2 báo 8 ô lệch ở `obf_final` và `obf_lost`, hai cột lượt 1 không so trong script này. Nguyên nhân nằm ở mã kiểm toán: `asos.py` chọn mốc xem khác với quy tắc ở mục 9 của `docs/METHODS.md`. Sau khi sửa theo đúng quy tắc đã ghi, cả 252 ô của bảng đó khớp.

Trong 4.359 ô chưa so ở script này:

- 3.960 ô của `c_asos_pairs.csv` được so riêng bằng `asos_pairs.py`, script này so 7.680 ô theo cặp và 132 ô tổng hợp, khớp hết.
- Phần còn lại nêu ở mục "Chưa kiểm", hoặc là ô không có giá trị công bố để so (không có biên, không có sự kiện, chuỗi in lại của một khoảng đã so bằng số).

Giá trị công bố, giá trị tính lại và kết luận của từng ô nằm trong `reports/audit/out/cells_detail.csv.gz` (31.951 ô). 23.072 ô còn lại là bảng từng mốc ASOS `c_asos_looks.csv`, so trọn trong script và khớp hết, chỉ ghi tổng số.

Số viết trong văn bản được soát theo hai cách: đọc đối chiếu với bảng kết quả, và `reports/audit/doc_numbers.py`. Script tìm từng số (2.431 lần xuất hiện trong 11 tài liệu) trong `reports/results/` và `data/published/`, ghi ở `reports/audit/out/doc_numbers.csv`. 61 lần không thấy trong bảng đã được giải thích: 31 khớp với số đếm lại, 12 là năm, 8 là ngưỡng đặt trước, 3 là tham số, 2 nằm trong sai số mô phỏng, 5 không kiểm. "Thấy trong bảng" chỉ là bằng chứng yếu với số ít chữ số, và không chứng minh số đó được trích đúng chỗ.

"Khớp" nghĩa là bằng nhau đến sai số làm tròn, hoặc nằm trong sai số mô phỏng đối với số mô phỏng.

## Lỗi

### 1. Số tuần của cỡ mẫu theo phiên

**Tình trạng: đã sửa ở `b662fad`, đã kiểm lại.** `d_sample_size.csv` thêm cột `units_per_day` (số phiên mỗi ngày với dòng theo phiên, số người mới mỗi ngày với dòng theo người); cả 448 ô của bảng khớp. Bảng theo mùa trong `notes_funnel.md` nay ghi 2 / 7, 2 / 5, 3 / 11 và "14 tuần thay vì 11". Kết luận 4 ("1,5 đến 2,2 lần") khớp: tỷ số số tuần tháng 1 so với cả kỳ là 1,50; 1,57; 2,00; 2,17.

Lỗi gốc:

- **Nơi:** `reports/results/d_sample_size.csv` (16 trên 24 dòng `next_step_per_session`); bảng theo mùa và câu ngay dưới bảng trong `reports/results/notes_funnel.md`.
- **Công bố so với tính lại** (bước xem sản phẩm, tuần cho mức tăng 10% / 5%):

| Nền | Đã công bố | Đúng |
|---|---|---|
| Cả kỳ chính | 2 / 8 | 2 / 7 |
| 26/11–31/12 | 2 / 6 | 2 / 5 |
| Tháng 1 | 4 / 13 | 3 / 11 |

  Câu "mức 5% ở tháng 1 là 14 tuần thay vì 13" phải là "thay vì 11". Ở các bước khác, chênh tới 7 tuần (thêm giỏ, tháng 1, 5%: công bố 32, đúng 25).
- **Nguyên nhân:** số **phiên** cần được chia cho số **người mới** mỗi ngày, thay vì số **phiên** mỗi ngày. Công thức `ceil(tổng phiên / new_users_per_day / 7)` cho ra đúng cả 24 giá trị đã công bố khi đó.
- **Tái hiện:** tháng 1, 5%: 52.522 phiên; `d_traffic.csv` cho 725,84 phiên và 586,52 người mới mỗi ngày; 52.522 / 725,84 / 7 = 10,3, tức 11 tuần.
- **Không bị ảnh hưởng:** `d_plan_sizes.csv`, bản thiết kế thí nghiệm, khuyến nghị và README.

### 2. Phiên mất khi bù thêm giỏ ghi thiếu

**Tình trạng: đã xử lý ở `b662fad` bằng cách gọi đúng tên là cận; số giữ nguyên.** Bảng trích được công bố không cho biết bao nhiêu phiên có cả thanh toán và mua ngoài phễu đóng, nên không tính được hợp từ bảng đó. Phép kiểm nay mang tên `sessions_lost_bound_if_unrecorded_carts_added`; `notes_funnel.md` và trang Phễu mua hàng ghi "còn ít nhất 36.764, bước đứng nhì nhiều nhất 12.462" và nói rõ đây là cận. Cách ghi này đúng: số đếm mỗi phiên một lần là 37.677 (lớn hơn cận dưới) và 11.549 (nhỏ hơn cận trên), và bước được chọn không đổi.

Lỗi gốc:

- **Nơi:** `d_robustness.csv` (cả bản trong `data/published/`), bảng kiểm trong `notes_funnel.md`, trang Phễu mua hàng.
- **Đã công bố** 36.764 và 12.462 như số đếm. **Tính lại:** 37.677 và 11.549.
- **Nguyên nhân:** 2.343 phiên có thanh toán ngoài phễu đóng cộng 918 phiên có mua ngoài phễu đóng, nhưng 913 phiên nằm ở cả hai nhóm nên bị đếm hai lần. Số phiên khác nhau là 2.348, không phải 3.261.
- **Tái hiện:** 40.025 − 36.764 = 3.261. `ga4_stats.py` lấy hợp của hai tập.

## Chỗ công bố cần sửa

### 3. Ảnh chụp còn gọi chuyển đổi của Criteo là "mua hàng"

**Tình trạng: đã sửa ở `b662fad`.** `docs/images/thi-nghiem-that.png` được chụp lại, tiêu đề ghi "(chuyển đổi)"; các số trên ảnh (3,5 và 2,2 lần; 3,5 đến 4,4; 2,2 đến 2,4; 35,44; 10,11; 6,28; 2,63%; 0,136 đến 0,266) khớp.

Lỗi gốc: ảnh nhúng trong `README.md` và `README.en.md` được chụp trước khi câu chữ trên web được sửa, nên còn ghi "(mua hàng)".

### 4. Bảng so cách nhìn ở mục 7.3 của `docs/SYSTEM_DESIGN.md` không có nguồn

**Tình trạng: giữ bảng, thêm ghi chú ngay dưới bảng** nói đây là mô phỏng khám phá lúc thiết kế, không có file nguồn, kèm kết quả tính lại. Không file nào trong `reports/results/`, `data/published/`, `tests/` hay `src/` chứa bảng này. Tính lại bằng tích phân số và 1.000.000 lượt mô phỏng:

| Cách làm | Công bố: sai lầm / power / cỡ mẫu | Tính lại (tích phân số) | Tính lại (mô phỏng) |
|---|---|---|---|
| Một lần | 5,1 / 79,9 / 100% | 5,0 / 80,0 / 100% | 5,0 / 80,0 / 100% |
| Mỗi ngày, 1,96 | 22,1% | 21,96% | 22,07% |
| O'Brien–Fleming | 5,0 / 78,2 / 76% | 5,0 / 78,3 / 76% | 5,0 / 78,3 / 76% |
| Pocock | 5,0 / 69,6 / 69% | 5,0 / 69,7 / 68% | 5,0 / 69,8 / 68% |
| mSPRT | 1,0 / 48,3 / 83% | 1,0 / 48,4 / 83% | 1,0 / 48,4 / 83% |

Kết luận chọn O'Brien–Fleming không đổi. Tham số trộn của mSPRT không được ghi; giá trị tính lại dùng phương sai trộn bằng bình phương hiệu quả thiết kế.

## Điểm nhỏ

- **A. "Ít nhất 3,5 lần".** Giá trị nhỏ nhất trong các kịch bản đã thử là 3,495 (w = 2; w = 1,5 cho 3,499). **Đã sửa** ở `b662fad` thành "khoảng 3,5 lần trở lên" trong hai README, `recommendations.md` và `notes_effects.md`.
- **B. Mục 7.2 của thiết kế** viết "mức phóng đại giữ nguyên ở mọi kịch bản", thực tế đi từ 3,5 đến 4,4 (visit) và 2,2 đến 2,4 (chuyển đổi). **Đã sửa**: nay ghi đúng hai khoảng này.
- **C. Khoảng của chỉ số theo phiên trong `d_baseline.csv`** coi mỗi phiên là một người độc lập (12 dòng, 24 ô). Ví dụ xem → thêm giỏ cả kỳ: công bố [25,94; 26,68], tính theo người [25,89; 26,73]. **Giữ nguyên số**; `notes_funnel.md` nay ghi đây là khoảng theo phiên, hơi hẹp. Web không hiển thị các dòng này.
- **D. `c_asos_summary.csv`:** ở các dòng tập con, cột `rows` và `bad_rows` là tổng của cả chỉ số; cột cặp bị loại cũng vậy. Ví dụ chỉ số 1, tập "dưới 5 mốc": đã ghi 6.039 dòng và 2 dòng lỗi, tập con thật có 14 dòng và 0 dòng lỗi. **Đã sửa** ở `b662fad`, đã tính lại khớp cả bốn cột. Cột `comparisons_last_row_left_out` của chỉ số 2 đến 4 (dòng tất cả) đổi từ 5 thành 0: năm cặp đó không có dòng nào dùng được và đã được đếm ở `comparisons_without_usable_rows`. Lưu ý khi đọc: trong `c_asos_pairs.csv`, năm cặp này vẫn mang cờ `last_row_left_out`, nên cộng cột cờ ở bảng cặp sẽ không ra số ở bảng tổng hợp.
- **E. Mục 7.1 của thiết kế** ghi CACE và ngây thơ ở dạng phân số (0,351; 0,348). **Đã sửa** thành 35,1 và 34,8 điểm %, khớp.
- **F. Hai quy tắc của ASOS chưa ghi trong tài liệu.** **Đã ghi** ở mục 9 của `docs/METHODS.md`. Kiểm lại bằng cách làm đúng theo lời văn (`asos_rules.py`): các mốc trùng từng cặp với `c_asos_looks.csv`, số mốc bị bỏ là 269, ngưỡng 1,96 trên mọi mốc cho 46 và 20 cặp, trên các mốc được giữ cho 45 và 19 cặp.
- **G. Ghi chú mới ở mục 7.3**, bản đầu nói sai lầm loại I và power "chênh tối đa khoảng 0,14 điểm %" so với cả hai cách tính lại. Mức đó chỉ đúng với tích phân số (lớn nhất 0,14); so với mô phỏng 1.000.000 lượt thì lớn nhất là 0,18 (power của Pocock: 69,6 so với 69,8), vẫn trong khoảng hai sai số mô phỏng của 200.000 lượt. **Đã sửa** câu thành "so với tích phân số". Số 68% thay vì 69% khớp cả hai cách.

## Quy ước đã gặp (không phải lỗi)

- Khoảng của một tỷ lệ dùng phương sai mẫu p(1 − p)/(n − 1); không công bố khoảng khi không có sự kiện.
- SMD của lưới trọng số chia n, còn SMD của bảng cân bằng chia n − 1. Chỉ khác đáng kể khi nhóm chứng còn vài người.
- Cỡ mẫu và số phiên dự kiến được làm tròn lên.

## Đã kiểm theo từng tài liệu

| Tài liệu | Kết quả ở lượt 2 |
|---|---|
| `README.md`, `README.en.md` | Hai bản mang cùng bộ số, khớp |
| `docs/SYSTEM_DESIGN.md` mục 4, 7, 9 | Bảng 8 đoạn, số kiểm soát Criteo, ASOS, GA4, SHA-256, f0 quanh ranh giới, K1–K19, bảng λ, ITT/CACE, cỡ mẫu 71.981 và 281.239: khớp. Xem phát hiện 4 và điểm G cho mục 7.3 |
| `docs/METHODS.md` | Khớp, kể cả hai quy tắc ASOS mới ghi |
| `reports/recommendations.md`, `experiment_design.md` | Khớp |
| `reports/trustworthiness.md`, `notes_effects.md`, `notes_peeking.md` | Khớp |
| `reports/results/notes_funnel.md` | Khớp |
| `reports/validation.md` | Số đếm 104/110 khớp; xem hai mục dưới |
| Web | Chạy sáu trang không lỗi; số viết cứng ("một phần ba số phiên không rõ kênh") khớp 33,1%. Ví dụ cỡ mẫu 143.962 người, 3 tuần, MDE 8,25% và ví dụ kết luận +0,38 [+0,23; +0,53] điểm % khớp. Trang Phễu hiển thị phép kiểm ghi thiếu là cận |

Về câu chữ: không tìm thấy chỗ nào gọi hiệu số ở đoạn B, C, D, H là hiệu quả nhân quả, nói nhân quả từ số GA4, hay ghép ba bộ dữ liệu thành một công ty. Câu nhân quả chỉ gắn với đoạn A và đi kèm ghi chú không đạt tiêu chí λ. Nguyên nhân lệch được viết là giả thuyết. Không thấy chỗ lẫn phần trăm với điểm phần trăm.

## Mô phỏng chạy lại với seed khác

| Đại lượng | Công bố | Tính lại |
|---|---|---|
| Độ phủ hiệu hai tỷ lệ, mức tăng tương đối, ITT, CACE (200.000 lượt) | 95,00–95,28% | 94,90–95,06% |
| Khoảng lặp, 5 và 14 lần nhìn (100.000 lượt) | 95,05%; 95,20% | 94,87%; 95,09% |
| Đối chứng 1,96 mọi lần | 85,8%; 78,1% | 85,6%; 78,1% |
| Báo động giả của luật kết luận, bốn cấu hình | 5,17; 5,08; 4,99; 5,16% | 5,04; 4,95; 4,98; 5,13% |
| Delta method / coi phiên độc lập, 4 phiên | 5,12 / 18,99% | 4,91 / 19,44% |
| Như trên, 2 phiên | 5,17 / 6,29% | 5,00 / 6,26% |
| Chẩn đoán λ, lấy mẫu theo nhãn (2.000 lượt) | đúng 67% | đúng 64,9% |
| Chẩn đoán λ, mẫu 20.000 người (2.000 lượt) | "không phân biệt được" 77,5% | 78,1% |

Phép chia giả ở đoạn E: công bố 19 trên 200 lần có SMD lớn bằng hoặc hơn, tính lại 7 trên 200; 4.000 lần cho 7,0%. Hai số 200 lượt đều hợp với tỷ lệ này.

## Chạy lại bằng mã của dự án (không phải phép tính độc lập)

Chạy trên một bản clone sạch.

- Bộ kiểm chứng (ở `a174c74`; mã thư viện và bộ kiểm chứng không đổi ở `b662fad`): 217 phép kiểm cho đúng từng giá trị, seed và kết luận trong `validation_checks.csv`; `validation.md` dựng lại không đổi một byte. Điều này cho biết số công bố đúng là do mã sinh ra, không thay cho các phép tính lại độc lập ở trên.
- Số test (ở `b662fad`): 1.187 nhanh, 44 chậm, 24 cần BigQuery. Cả 1.187 test nhanh đạt.
- Độ phủ mã (ở `b662fad`): 98,67%; `stats/` và `decision.py`: 99,53%.

## Chưa kiểm

- Tính độc lập cho một phần bảng kiểm chứng: sai lệch tương đối so với statsmodels/scipy (6,5e-12, 41%, 1,2e-06, 1,5%), độ phủ của CUPED, Lin và chỉ số tỷ lệ, sai lầm loại I mô phỏng của bảy lịch biên. Các số này mới được chạy lại bằng mã của dự án; riêng biên đã được dựng lại bằng tích phân viết riêng và khớp.
- Các test chậm và test BigQuery.
- Số lấy từ tài liệu ngoài: p = 0,137 và AUC 0,509; các phát biểu trích từ bài báo gốc, thẻ dữ liệu và trang của Google.
- "15 số kiểm soát, mỗi số tính bằng hai truy vấn viết độc lập": đã khớp số bằng truy vấn riêng, không kiểm quy trình của hai truy vấn kia.
- Cấu hình mô phỏng viết trong văn bản (2.000 và 8.000 người, 10.000 người): không đối chiếu với mã sinh ra chúng.
- Các yêu cầu ở mục 10 của thiết kế (trang mở dưới 3 giây, bộ nhớ dưới 500 MB, WCAG) không phải số đo.
- Các cột phụ thuộc seed của lần chia giả đầu tiên trong `a_placebo.csv` và phân vị 99% của phép chia giả trong `a_balance.csv`; vài cột mô tả (trọng số tốt nhất, cờ đổi dấu) trong `a_label_sampling.csv`; 60 ô của `ga4_traps.csv` không được tài liệu nào dẫn; `variance_per_unit` trong `d_baseline.csv`.

## Chạy lại kiểm toán

Đặt `EXPLAB_WORK` là một thư mục tạm, rồi chạy `uv run python reports/audit/<tên file>` theo thứ tự: `criteo_load.py`, `criteo_stats.py`, `criteo_placebo.py`, `criteo_aa.py`, `sequential_checks.py`, `asos.py`, `asos_looks.py`, `asos_pairs.py`, `asos_rules.py`, `ga4_bigquery.py`, `ga4_stats.py`, `validation_own.py`, `compare_results.py`, `doc_numbers.py`. Riêng `ga4_bigquery.py` cần BigQuery: thêm `--env-file .env` sau `uv run`, chạy thử với `--dry-run` trước; mỗi lần chạy thật quét khoảng 2,2 GiB. Chỉ số tổng hợp được ghi vào `reports/audit/out/`.
