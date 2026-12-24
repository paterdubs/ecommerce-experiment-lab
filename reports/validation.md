# Kiểm chứng thư viện thống kê

## Kết luận

- Trong 110 phép kiểm có ngưỡng, kết quả chung là: **không đạt (6/110 phép kiểm)**. Các phép không đạt nằm ở hai hàng của bảng ngưỡng: chẩn đoán λ (mục 4) và đoạn A (mục 6; đoạn này được ghi ở bốn dòng trong file kết quả, gồm hai mức tin cậy và hai cách ước lượng).
- Công thức của thư viện khớp với scipy, statsmodels hoặc công thức viết lại độc lập. Có ba chỗ khác do quy ước công thức, nêu ở mục 1.
- Khoảng tin cậy, biên tuần tự và chẩn đoán λ được đo bằng mô phỏng biết trước đáp án; số đo ở bảng dưới.
- **Đoạn A của bộ Criteo không đạt điều kiện λ** để dùng cho kết luận nhân quả. Ngưỡng không được nới.

Chạy lại (khoảng 40 phút, 3 tiến trình; phần đoạn dữ liệu cần `data/interim/criteo_moments.parquet`):

```bash
uv run python tests/validation/run_validation.py
uv run python tests/validation/render_report.py
```

Seed, số lượt và ngưỡng được chốt trong `tests/validation/plan.py` trước lần chạy đầy đủ. Mỗi phép kiểm là một dòng trong `reports/results/validation_checks.csv`, có số đo, ngưỡng, số lượt, sai số mô phỏng, seed và kết luận.

## Bảng ngưỡng

| Hạng mục và ngưỡng | Số đo | Cỡ kiểm hoặc mô phỏng | Kết luận |
|---|---|---|---|
| Khớp statsmodels/scipy, sai lệch tương đối dưới 1e-8 | lớn nhất 6,5e-12 (sau quy đổi ở mục 1) | 26 phép so trên lưới tham số | đạt |
| Khoảng tin cậy 95% phủ 94,5 đến 95,5% | từ 94,86% đến 95,28% | 22 cấu hình, mỗi cấu hình 20.000 lượt, sai số mô phỏng khoảng 0,15 điểm % | đạt |
| Sai lầm loại I của biên tuần tự 4,85 đến 5,15% | từ 4,90% đến 5,02% | 7 lịch, mỗi lịch 200.000 lượt, sai số mô phỏng khoảng 0,05 điểm % | đạt |
| Biên so với nguồn công bố, lệch dưới 0,002 | 1,1e-04 | 5 lần nhìn đều | đạt |
| Chẩn đoán λ đúng ít nhất 95% lượt; mẫu quá nhỏ trả "không phân biệt được" | từ 67,00% đến 100,00% | 12 trường hợp, mỗi trường hợp 200 lượt | không đạt (2/12 phép kiểm) |
| Đoạn dùng cho kết luận nhân quả: SMD lớn nhất dưới 0,01 và khoảng của λ chứa 1, không chứa 0 | SMD 0,0032; λ 0,962, khoảng 95% [0,9339; 0,9893], khoảng 99% [0,9252; 0,9981] | toàn bộ đoạn A | **không đạt** |

## 1. Đối chiếu công thức

| Phần | Đối chiếu với | Sai lệch tương đối lớn nhất | Kết luận |
|---|---|---|---|
| SRM | scipy `chisquare` | 0 | đạt |
| Khoảng của hiệu hai tỷ lệ | statsmodels, Wald | 0 | đạt |
| Khoảng mức tăng tương đối | statsmodels, log | 5,9e-16 | đạt |
| z và p của hai tỷ lệ | `proportions_ztest` sau quy đổi | 1,4e-15 | đạt |
| Cỡ mẫu | statsmodels | 2,2e-15 | đạt |
| Công suất | statsmodels sau quy đổi | 1,1e-15 | đạt |
| MDE | nghiệm giải độc lập | 8,8e-13 | đạt |
| ITT | statsmodels `CompareMeans` | 5,6e-15 | đạt |
| CACE, ước lượng | statsmodels `IV2SLS` | 3,0e-12 | đạt |
| CACE, sai số chuẩn | công thức delta viết lại | 0 | đạt |
| So sánh ngây thơ | statsmodels `CompareMeans` | 5,8e-16 | đạt |
| CUPED | công thức viết lại, theta gộp trong từng nhóm | 1,1e-14 | đạt |
| Hồi quy Lin, ước lượng | statsmodels OLS có tương tác | 1,7e-13 | đạt |
| Hồi quy Lin, sai số (trung bình cố định) | statsmodels OLS khớp riêng từng nhóm | 6,5e-16 | đạt |
| Chỉ số tỷ lệ, sai số | statsmodels sai số theo cụm (CR1) | 8,2e-14 | đạt |
| SMD và thống kê cân bằng | công thức viết lại | 3,0e-14 | đạt |

Ba chỗ khác do quy ước, không phải lỗi tính:

1. **p-value của hai tỷ lệ dùng phương sai không gộp.** statsmodels mặc định gộp phương sai. Quy đổi: z của thư viện bằng z của statsmodels nhân sai số gộp chia sai số không gộp. Trước quy đổi, p lệch tương đối tối đa 41% trên lưới kiểm (lưới có cả trường hợp p rất nhỏ). Quy ước này làm p và khoảng tin cậy của hiệu luôn cho cùng kết luận. Cách tính theo phiên cũng dùng quy ước này.
2. **Công suất chỉ tính đuôi cùng chiều với hiệu quả.** statsmodels cộng cả đuôi ngược chiều. Trước quy đổi lệch tương đối tối đa 1,2e-06.
3. **Sai số của hồi quy Lin là sai số OLS cổ điển khớp riêng từng nhóm, cộng phần do ước lượng trung bình**, không phải sai số sandwich như Lin (2013) dùng. So với sandwich HC2, chênh tương đối lớn nhất trên lưới kiểm là 1,5%. Độ phủ ở mục 2 đo đúng khoảng mà thư viện trả về.

## 2. Độ phủ của khoảng 95%

Bộ sinh dữ liệu viết riêng cho phần này. Cấu hình ghi trong `plan.py`.

| Khoảng | Cấu hình | Độ phủ | Kết luận |
|---|---|---|---|
| Hiệu hai tỷ lệ | 5% và 5,5%, 20.000 người mỗi nhóm | 95,25% | đạt |
| Hiệu hai tỷ lệ | 2,2% và 2,45%, chia 85/15 | 95,00% | đạt |
| Mức tăng tương đối | chia đều | 95,28% | đạt |
| Mức tăng tương đối | chia 85/15 | 95,12% | đạt |
| ITT | 200.000 người, 85/15, 4% thấy quảng cáo | 95,10% | đạt |
| ITT | 20.000 người, 50/50, 30% thấy | 95,06% | đạt |
| CACE | 200.000 người, 85/15, 4% thấy | 95,05% | đạt |
| CACE | 20.000 người, 50/50, 30% thấy | 95,02% | đạt |
| CUPED | kết quả liên tục, 50/50 | 95,22% | đạt |
| CUPED | kết quả liên tục, 80/20 | 94,92% | đạt |
| CUPED | kết quả nhị phân, 50/50 | 94,99% | đạt |
| Lin | kết quả liên tục, 50/50 | 95,25% | đạt |
| Lin | kết quả liên tục, 80/20 | 94,92% | đạt |
| Lin | kết quả nhị phân, 50/50 | 95,07% | đạt |
| Chỉ số tỷ lệ, một nhóm | 4.000 người mỗi nhóm | 94,95% | đạt |
| Chỉ số tỷ lệ, một nhóm | 2.000 và 8.000 người | 94,86% | đạt |
| Chỉ số tỷ lệ, hiệu | 4.000 người mỗi nhóm | 94,95% | đạt |
| Chỉ số tỷ lệ, hiệu | 2.000 và 8.000 người | 94,96% | đạt |
| Chỉ số tỷ lệ, mức tăng | 4.000 người mỗi nhóm | 94,97% | đạt |
| Chỉ số tỷ lệ, mức tăng | 2.000 và 8.000 người | 95,05% | đạt |
| Khoảng lặp, phủ đồng thời | 5 lần nhìn | 95,05% | đạt |
| Khoảng lặp, phủ đồng thời | 14 lần nhìn | 95,20% | đạt |

Đối chứng: nếu dùng 1,96 ở mọi lần nhìn thì độ phủ đồng thời chỉ còn 85,8% (5 lần) và 78,1% (14 lần).

## 3. Biên tuần tự

Vignette của gói R [`ldbounds`](https://cran.r-project.org/web/packages/ldbounds/vignettes/ldbounds.pdf) công bố 4,8769; 3,3569; 2,6803; 2,2898; 2,0310 cho 5 lần nhìn. Thư viện cho 4,8769; 3,3570; 2,6803; 2,2898; 2,0310. Các lịch 7, 14, 28 lần và lịch không đều, cho cả O'Brien-Fleming và Pocock, được so với một phép tích phân viết lại độc lập.

| Lịch | Sai lầm loại I mô phỏng | Kết luận |
|---|---|---|
| 5 lần nhìn đều | 4,98% | đạt |
| 7 lần | 4,90% | đạt |
| 14 lần | 4,93% | đạt |
| 28 lần | 4,99% | đạt |
| Không đều, 7 lần | 4,97% | đạt |
| 14 lần, dữ liệu nhị phân 10% | 5,02% | đạt |
| 14 lần, Pocock | 4,95% | đạt |

Công suất mô phỏng tại mức hiệu quả do thư viện tính cho công suất 80%: 79,83% (5 lần), 79,96% (14 lần), 80,05% (lịch không đều).

Nhìn nhiều lần với ngưỡng 1,96 khi không có hiệu quả: báo động giả 16,5% (7 lần), 22,1% (14 lần), 27,5% (28 lần).

## 4. Chẩn đoán λ

Tỷ lệ lượt cho đúng chẩn đoán, 200 lượt mỗi trường hợp, nhóm chứng khoảng 200.000 người trở lên (trừ trường hợp mẫu nhỏ).

| Trường hợp | Bộ sinh của dự án, tỷ lệ thấy mặc định | Bộ sinh của dự án, tỷ lệ thấy 2% | Bộ sinh viết riêng, tỷ lệ thấy 2% |
|---|---|---|---|
| Phân nhóm đúng | 99,5% | 99,5% | 99,0% |
| Nhóm chứng thiếu người | 99,0% | 96,5% | 99,5% |
| Lấy mẫu theo nhãn | 100,0% | 100,0% | 67,0% |
| Tỷ lệ thấy quá nhỏ | 98,5% | | 99,0% |

Mẫu nhỏ (20.000 người): trả "không phân biệt được" ở 77,5% số lượt.

Hai trường hợp không đạt:

- **Mẫu nhỏ, 77,5%.** Trong 200 lượt, 155 lượt trả "không phân biệt được", 44 lượt trả "phù hợp với phân nhóm ngẫu nhiên" (đúng với dữ liệu được sinh, nhưng từ một khoảng rất rộng) và 1 lượt trả "nhóm chứng thiếu người" (sai). Cỡ 20.000 người do bộ kiểm chọn để đại diện cho "quá nhỏ"; số đo cho thấy ở cỡ này chẩn đoán đôi khi vẫn đưa ra kết luận.
- **Lấy mẫu theo nhãn, bộ sinh viết riêng, 67,0%.** 134 lượt trả "bất thường", 66 lượt trả "phù hợp với phân nhóm ngẫu nhiên" (sai). λ ước lượng trung bình là 0,72: kiểu lệch này đẩy λ ra khỏi 1 không đủ xa so với sai số. Ước lượng viết lại cũng cho khoảng 99% chứa 1 ở 66 lượt, nên đây là giới hạn độ mạnh của phép chẩn đoán. Hệ quả: chẩn đoán "phù hợp" không loại trừ được mọi cách lấy mẫu làm lệch dữ liệu.

## 5. Luật kết luận và chỉ số tỷ lệ

Khi không có hiệu quả, tỷ lệ kết luận "tung được" hoặc "đang gây hại" (20.000 lượt, ngưỡng kiểm 4,5 đến 5,5%):

| Cách nhìn | Tổng | Tung được | Đang gây hại | Kết luận |
|---|---|---|---|---|
| 1 lần, chia đều | 5,17% | 2,64% | 2,53% | đạt |
| 1 lần, 85/15 | 5,08% | 2,83% | 2,25% | đạt |
| 14 lần, chia đều | 4,99% | 2,61% | 2,38% | đạt |
| 14 lần, 85/15 | 5,16% | 3,17% | 1,98% | đạt |

Sai lầm loại I của chỉ số "phiên có chuyển đổi trên tổng phiên" khi chia nhóm theo người (10.000 người, 20.000 lượt). Con số phụ thuộc mạnh vào cách dữ liệu được sinh, nên phải đọc kèm cấu hình:

| Cấu hình | Delta method | Coi mỗi phiên độc lập |
|---|---|---|
| 4 phiên mỗi người, tỷ lệ tăng từ 2% đến 12% theo số phiên, nồng độ Beta 5 | 5,12% | 18,99% |
| 2 phiên mỗi người, 6% đến 8%, nồng độ 20 | 5,17% | 6,29% |
| Bộ sinh viết riêng, đuôi số phiên hình học, 2% đến 12% | 4,91% | 18,95% |

## 6. Đoạn dữ liệu Criteo

Số đo trên bộ dữ liệu đã lấy mẫu lại này, tính lại từ tổng và tích chéo đã lưu.

| Đoạn | SMD lớn nhất | λ | Khoảng 95% | Khoảng 99% | Đạt điều kiện |
|---|---|---|---|---|---|
| A | 0,0032 | 0,962 | [0,9339; 0,9893] | [0,9252; 0,9981] | không |
| B | 0,0552 | 0,014 | [-0,0462; 0,075] | [-0,06517; 0,09412] | không |
| C | 0,1300 | 0,036 | [0,01355; 0,05765] | [0,006649; 0,0646] | không |
| D | 0,0846 | -0,022 | [-0,05844; 0,01455] | [-0,06987; 0,02605] | không |
| E | 0,0113 | 0,094 | [-0,5936; 0,7844] | [-0,8109; 1,004] | không |
| F | 0,0140 | 0,106 | [-1,629; 1,955] | [-2,168; 2,578] | không |
| G | 0,0076 | 0,043 | [-7,296; 7,249] | [-10,03; 9,855] | không |
| H | 0,0870 | 0,053 | [0,003346; 0,1023] | [-0,01212; 0,118] | không |

Đoạn A: khoảng của λ không chứa 1 ở cả mức 95% và 99%, nên **không đạt**. Ngưỡng không được nới. Một ước lượng λ viết lại độc lập cho khoảng 99% [0,9252; 0,998], chênh lệch ước lượng điểm lớn nhất với thư viện ở các đoạn A, B, C, D, H là 7,3e-07.

Ở đoạn E, F, G, quá ít người thấy quảng cáo nên khoảng của λ rất rộng. Ở đoạn B, C, D, H, hai nhóm không cân bằng; các hiệu số ở những đoạn này không được đọc là hiệu quả.

## Giới hạn

- Độ độc lập: công thức được viết từ tài liệu thiết kế và tài liệu phương pháp trước khi xem phần cài đặt, nhưng người viết biết chữ ký hàm, kiểu trả về và các số đã công bố trong thiết kế. Phần cài đặt của hồi quy Lin được đọc sau khi đã có số, để tìm nguyên nhân lệch sai số.
- Cách quy đổi ở mục 1 được xác định sau khi thấy lệch; số trước quy đổi vẫn giữ để đối chiếu. Sau lần chạy đầy đủ đầu tiên có thêm các dòng đếm chẩn đoán λ để giải thích hai trường hợp không đạt; chạy lại toàn bộ cho đúng các giá trị cũ.
- Trước lần chạy đầy đủ có vài lượt chạy thử để đo thời gian và sửa lỗi của chính bộ kiểm, dùng một phần nhỏ của một số dòng số ngẫu nhiên. Seed, số lượt và ngưỡng không đổi sau đó.
- Chẩn đoán λ được kiểm trên bộ sinh của dự án và một bộ sinh viết riêng; cả hai đều dựng theo cùng mô hình bốn trường hợp. Kết quả không chứng minh λ đúng khi dữ liệu thật lệch theo cách khác.
- Độ phủ và sai lầm loại I chỉ đúng cho các cấu hình đã mô phỏng. Tỷ lệ rất hiếm hoặc mẫu rất nhỏ chưa được thử.
- Nhiều phép kiểm cùng lúc: với dải ngưỡng rộng khoảng ba lần sai số mô phỏng, một vài số nằm sát mép là bình thường.
- Nguồn công bố bên ngoài chỉ có cho biên O'Brien-Fleming 5 lần nhìn và một ví dụ Haybittle-Peto. Các lịch khác chỉ so với phép tích phân viết lại.
- Chưa kiểm tra: biên mSPRT, `max_smd_reference`, `drift_for_power`, `evaluate_looks`, cảnh báo và kiểm tra đầu vào của các hàm, câu chữ của kết luận và ghi chú, số liệu ASOS.
