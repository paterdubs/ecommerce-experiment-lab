# Kiểm chứng thư viện thống kê

## Kết luận

- Trong {{count.ALL}} phép kiểm có ngưỡng, kết quả chung là: **{{verdict.ALL}}**. Các phép không đạt nằm ở hai hàng của bảng ngưỡng: chẩn đoán λ (mục 4) và đoạn A (mục 6; đoạn này được ghi ở bốn dòng trong file kết quả, gồm hai mức tin cậy và hai cách ước lượng).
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
| Khớp statsmodels/scipy, sai lệch tương đối dưới 1e-8 | lớn nhất {{max.R-:sci}} (sau quy đổi ở mục 1) | {{count.R-}} phép so trên lưới tham số | {{verdict.R-}} |
| Khoảng tin cậy 95% phủ 94,5 đến 95,5% | từ {{min.C-:pct2}} đến {{max.C-:pct2}} | {{count.C-}} cấu hình, mỗi cấu hình 20.000 lượt, sai số mô phỏng khoảng 0,15 điểm % | {{verdict.C-}} |
| Sai lầm loại I của biên tuần tự 4,85 đến 5,15% | từ {{min.T-:pct2}} đến {{max.T-:pct2}} | {{count.T-}} lịch, mỗi lịch 200.000 lượt, sai số mô phỏng khoảng 0,05 điểm % | {{verdict.T-}} |
| Biên so với nguồn công bố, lệch dưới 0,002 | {{B-PUB:sci}} | 5 lần nhìn đều | {{B-PUB.verdict}} |
| Chẩn đoán λ đúng ít nhất 95% lượt; mẫu quá nhỏ trả "không phân biệt được" | từ {{min.L-:pct2}} đến {{max.L-:pct2}} | {{count.L-}} trường hợp, mỗi trường hợp 200 lượt | {{verdict.L-}} |
| Đoạn dùng cho kết luận nhân quả: SMD lớn nhất dưới 0,01 và khoảng của λ chứa 1, không chứa 0 | SMD {{G-SMD:f4}}; λ {{seg.A.lambda_library:f3}}, khoảng 95% {{G-LAMBDA95:vn}}, khoảng 99% {{G-LAMBDA99:vn}} | toàn bộ đoạn A | **không đạt** |

## 1. Đối chiếu công thức

| Phần | Đối chiếu với | Sai lệch tương đối lớn nhất | Kết luận |
|---|---|---|---|
| SRM | scipy `chisquare` | {{R-SRM:sci}} | {{R-SRM.verdict}} |
| Khoảng của hiệu hai tỷ lệ | statsmodels, Wald | {{R-PROP-CI:sci}} | {{R-PROP-CI.verdict}} |
| Khoảng mức tăng tương đối | statsmodels, log | {{R-PROP-REL:sci}} | {{R-PROP-REL.verdict}} |
| z và p của hai tỷ lệ | `proportions_ztest` sau quy đổi | {{R-PROP-P:sci}} | {{R-PROP-P.verdict}} |
| Cỡ mẫu | statsmodels | {{R-POW-N:sci}} | {{R-POW-N.verdict}} |
| Công suất | statsmodels sau quy đổi | {{R-POW-PW:sci}} | {{R-POW-PW.verdict}} |
| MDE | nghiệm giải độc lập | {{R-POW-MDE:sci}} | {{R-POW-MDE.verdict}} |
| ITT | statsmodels `CompareMeans` | {{R-ITT:sci}} | {{R-ITT.verdict}} |
| CACE, ước lượng | statsmodels `IV2SLS` | {{R-CACE:sci}} | {{R-CACE.verdict}} |
| CACE, sai số chuẩn | công thức delta viết lại | {{R-CACE-SE:sci}} | {{R-CACE-SE.verdict}} |
| So sánh ngây thơ | statsmodels `CompareMeans` | {{R-NAIVE:sci}} | {{R-NAIVE.verdict}} |
| CUPED | công thức viết lại, theta gộp trong từng nhóm | {{R-CUPED:sci}} | {{R-CUPED.verdict}} |
| Hồi quy Lin, ước lượng | statsmodels OLS có tương tác | {{R-LIN:sci}} | {{R-LIN.verdict}} |
| Hồi quy Lin, sai số (trung bình cố định) | statsmodels OLS khớp riêng từng nhóm | {{R-LIN-SE:sci}} | {{R-LIN-SE.verdict}} |
| Chỉ số tỷ lệ, sai số | statsmodels sai số theo cụm (CR1) | {{R-RATIO-CR:sci}} | {{R-RATIO-CR.verdict}} |
| SMD và thống kê cân bằng | công thức viết lại | {{R-BAL:sci}} | {{R-BAL.verdict}} |

Ba chỗ khác do quy ước, không phải lỗi tính:

1. **p-value của hai tỷ lệ dùng phương sai không gộp.** statsmodels mặc định gộp phương sai. Quy đổi: z của thư viện bằng z của statsmodels nhân sai số gộp chia sai số không gộp. Trước quy đổi, p lệch tương đối tối đa {{R-PROP-PRAW:pct0}} trên lưới kiểm (lưới có cả trường hợp p rất nhỏ). Quy ước này làm p và khoảng tin cậy của hiệu luôn cho cùng kết luận. Cách tính theo phiên cũng dùng quy ước này.
2. **Công suất chỉ tính đuôi cùng chiều với hiệu quả.** statsmodels cộng cả đuôi ngược chiều. Trước quy đổi lệch tương đối tối đa {{R-POW-PWRAW:sci}}.
3. **Sai số của hồi quy Lin là sai số OLS cổ điển khớp riêng từng nhóm, cộng phần do ước lượng trung bình**, không phải sai số sandwich như Lin (2013) dùng. So với sandwich HC2, chênh tương đối lớn nhất trên lưới kiểm là {{R-LIN-HC2:pct1}}. Độ phủ ở mục 2 đo đúng khoảng mà thư viện trả về.

## 2. Độ phủ của khoảng 95%

Bộ sinh dữ liệu viết riêng cho phần này. Cấu hình ghi trong `plan.py`.

| Khoảng | Cấu hình | Độ phủ | Kết luận |
|---|---|---|---|
| Hiệu hai tỷ lệ | 5% và 5,5%, 20.000 người mỗi nhóm | {{C-DIFF-balanced:pct2}} | {{C-DIFF-balanced.verdict}} |
| Hiệu hai tỷ lệ | 2,2% và 2,45%, chia 85/15 | {{C-DIFF-rare_85_15:pct2}} | {{C-DIFF-rare_85_15.verdict}} |
| Mức tăng tương đối | chia đều | {{C-LIFT-balanced:pct2}} | {{C-LIFT-balanced.verdict}} |
| Mức tăng tương đối | chia 85/15 | {{C-LIFT-rare_85_15:pct2}} | {{C-LIFT-rare_85_15.verdict}} |
| ITT | 200.000 người, 85/15, 4% thấy quảng cáo | {{C-ITT-rare_85_15:pct2}} | {{C-ITT-rare_85_15.verdict}} |
| ITT | 20.000 người, 50/50, 30% thấy | {{C-ITT-balanced:pct2}} | {{C-ITT-balanced.verdict}} |
| CACE | 200.000 người, 85/15, 4% thấy | {{C-CACE-rare_85_15:pct2}} | {{C-CACE-rare_85_15.verdict}} |
| CACE | 20.000 người, 50/50, 30% thấy | {{C-CACE-balanced:pct2}} | {{C-CACE-balanced.verdict}} |
| CUPED | kết quả liên tục, 50/50 | {{C-CUPED-continuous_50_50:pct2}} | {{C-CUPED-continuous_50_50.verdict}} |
| CUPED | kết quả liên tục, 80/20 | {{C-CUPED-continuous_80_20:pct2}} | {{C-CUPED-continuous_80_20.verdict}} |
| CUPED | kết quả nhị phân, 50/50 | {{C-CUPED-binary_50_50:pct2}} | {{C-CUPED-binary_50_50.verdict}} |
| Lin | kết quả liên tục, 50/50 | {{C-LIN-continuous_50_50:pct2}} | {{C-LIN-continuous_50_50.verdict}} |
| Lin | kết quả liên tục, 80/20 | {{C-LIN-continuous_80_20:pct2}} | {{C-LIN-continuous_80_20.verdict}} |
| Lin | kết quả nhị phân, 50/50 | {{C-LIN-binary_50_50:pct2}} | {{C-LIN-binary_50_50.verdict}} |
| Chỉ số tỷ lệ, một nhóm | 4.000 người mỗi nhóm | {{C-RARM-balanced:pct2}} | {{C-RARM-balanced.verdict}} |
| Chỉ số tỷ lệ, một nhóm | 2.000 và 8.000 người | {{C-RARM-unbalanced:pct2}} | {{C-RARM-unbalanced.verdict}} |
| Chỉ số tỷ lệ, hiệu | 4.000 người mỗi nhóm | {{C-RDIFF-balanced:pct2}} | {{C-RDIFF-balanced.verdict}} |
| Chỉ số tỷ lệ, hiệu | 2.000 và 8.000 người | {{C-RDIFF-unbalanced:pct2}} | {{C-RDIFF-unbalanced.verdict}} |
| Chỉ số tỷ lệ, mức tăng | 4.000 người mỗi nhóm | {{C-RLIFT-balanced:pct2}} | {{C-RLIFT-balanced.verdict}} |
| Chỉ số tỷ lệ, mức tăng | 2.000 và 8.000 người | {{C-RLIFT-unbalanced:pct2}} | {{C-RLIFT-unbalanced.verdict}} |
| Khoảng lặp, phủ đồng thời | 5 lần nhìn | {{C-RCI-K5:pct2}} | {{C-RCI-K5.verdict}} |
| Khoảng lặp, phủ đồng thời | 14 lần nhìn | {{C-RCI-K14:pct2}} | {{C-RCI-K14.verdict}} |

Đối chứng: nếu dùng 1,96 ở mọi lần nhìn thì độ phủ đồng thời chỉ còn {{C-NAIVECI-K5:pct1}} (5 lần) và {{C-NAIVECI-K14:pct1}} (14 lần).

## 3. Biên tuần tự

Vignette của gói R [`ldbounds`](https://cran.r-project.org/web/packages/ldbounds/vignettes/ldbounds.pdf) công bố 4,8769; 3,3569; 2,6803; 2,2898; 2,0310 cho 5 lần nhìn. Thư viện cho {{B-PUB1:f4}}; {{B-PUB2:f4}}; {{B-PUB3:f4}}; {{B-PUB4:f4}}; {{B-PUB5:f4}}. Các lịch 7, 14, 28 lần và lịch không đều, cho cả O'Brien-Fleming và Pocock, được so với một phép tích phân viết lại độc lập.

| Lịch | Sai lầm loại I mô phỏng | Kết luận |
|---|---|---|
| 5 lần nhìn đều | {{T-K5:pct2}} | {{T-K5.verdict}} |
| 7 lần | {{T-K7:pct2}} | {{T-K7.verdict}} |
| 14 lần | {{T-K14:pct2}} | {{T-K14.verdict}} |
| 28 lần | {{T-K28:pct2}} | {{T-K28.verdict}} |
| Không đều, 7 lần | {{T-irregular:pct2}} | {{T-irregular.verdict}} |
| 14 lần, dữ liệu nhị phân 10% | {{T-binary_K14:pct2}} | {{T-binary_K14.verdict}} |
| 14 lần, Pocock | {{T-pocock_K14:pct2}} | {{T-pocock_K14.verdict}} |

Công suất mô phỏng tại mức hiệu quả do thư viện tính cho công suất 80%: {{P-K5:pct2}} (5 lần), {{P-K14:pct2}} (14 lần), {{P-irregular:pct2}} (lịch không đều).

Nhìn nhiều lần với ngưỡng 1,96 khi không có hiệu quả: báo động giả {{PEEK-K7:pct1}} (7 lần), {{PEEK-K14:pct1}} (14 lần), {{PEEK-K28:pct1}} (28 lần).

## 4. Chẩn đoán λ

Tỷ lệ lượt cho đúng chẩn đoán, 200 lượt mỗi trường hợp, nhóm chứng khoảng 200.000 người trở lên (trừ trường hợp mẫu nhỏ).

| Trường hợp | Bộ sinh của dự án, tỷ lệ thấy mặc định | Bộ sinh của dự án, tỷ lệ thấy 2% | Bộ sinh viết riêng, tỷ lệ thấy 2% |
|---|---|---|---|
| Phân nhóm đúng | {{L-lib_correct:pct1}} | {{L-lib2_correct:pct1}} | {{L-own_correct:pct1}} |
| Nhóm chứng thiếu người | {{L-lib_missing_exposed:pct1}} | {{L-lib2_missing_exposed:pct1}} | {{L-own_missing_exposed:pct1}} |
| Lấy mẫu theo nhãn | {{L-lib_label_sampled:pct1}} | {{L-lib2_label_sampled:pct1}} | {{L-own_label_sampled:pct1}} |
| Tỷ lệ thấy quá nhỏ | {{L-lib_rare_exposure:pct1}} | | {{L-own_rare_exposure:pct1}} |

Mẫu nhỏ (20.000 người): trả "không phân biệt được" ở {{L-lib_small_n:pct1}} số lượt.

Hai trường hợp không đạt:

- **Mẫu nhỏ, {{L-lib_small_n:pct1}}.** Trong 200 lượt, {{L-lib_small_n-nodist:int}} lượt trả "không phân biệt được", {{L-lib_small_n-cons:int}} lượt trả "phù hợp với phân nhóm ngẫu nhiên" (đúng với dữ liệu được sinh, nhưng từ một khoảng rất rộng) và {{L-lib_small_n-miss:int}} lượt trả "nhóm chứng thiếu người" (sai). Cỡ 20.000 người do bộ kiểm chọn để đại diện cho "quá nhỏ"; số đo cho thấy ở cỡ này chẩn đoán đôi khi vẫn đưa ra kết luận.
- **Lấy mẫu theo nhãn, bộ sinh viết riêng, {{L-own_label_sampled:pct1}}.** {{L-own_label_sampled-anom:int}} lượt trả "bất thường", {{L-own_label_sampled-cons:int}} lượt trả "phù hợp với phân nhóm ngẫu nhiên" (sai). λ ước lượng trung bình là {{L-own_label_sampled-mean:f2}}: kiểu lệch này đẩy λ ra khỏi 1 không đủ xa so với sai số. Ước lượng viết lại cũng cho khoảng 99% chứa 1 ở {{L-own_label_sampled-alt:int}} lượt, nên đây là giới hạn độ mạnh của phép chẩn đoán. Hệ quả: chẩn đoán "phù hợp" không loại trừ được mọi cách lấy mẫu làm lệch dữ liệu.

## 5. Luật kết luận và chỉ số tỷ lệ

Khi không có hiệu quả, tỷ lệ kết luận "tung được" hoặc "đang gây hại" (20.000 lượt, ngưỡng kiểm 4,5 đến 5,5%):

| Cách nhìn | Tổng | Tung được | Đang gây hại | Kết luận |
|---|---|---|---|---|
| 1 lần, chia đều | {{D-one_look_50_50:pct2}} | {{D-one_look_50_50-ship:pct2}} | {{D-one_look_50_50-harm:pct2}} | {{D-one_look_50_50.verdict}} |
| 1 lần, 85/15 | {{D-one_look_85_15:pct2}} | {{D-one_look_85_15-ship:pct2}} | {{D-one_look_85_15-harm:pct2}} | {{D-one_look_85_15.verdict}} |
| 14 lần, chia đều | {{D-looks14_50_50:pct2}} | {{D-looks14_50_50-ship:pct2}} | {{D-looks14_50_50-harm:pct2}} | {{D-looks14_50_50.verdict}} |
| 14 lần, 85/15 | {{D-looks14_85_15:pct2}} | {{D-looks14_85_15-ship:pct2}} | {{D-looks14_85_15-harm:pct2}} | {{D-looks14_85_15.verdict}} |

Sai lầm loại I của chỉ số "phiên có chuyển đổi trên tổng phiên" khi chia nhóm theo người (10.000 người, 20.000 lượt). Con số phụ thuộc mạnh vào cách dữ liệu được sinh, nên phải đọc kèm cấu hình:

| Cấu hình | Delta method | Coi mỗi phiên độc lập |
|---|---|---|
| 4 phiên mỗi người, tỷ lệ tăng từ 2% đến 12% theo số phiên, nồng độ Beta 5 | {{S-default-delta:pct2}} | {{S-default-naive:pct2}} |
| 2 phiên mỗi người, 6% đến 8%, nồng độ 20 | {{S-mild-delta:pct2}} | {{S-mild-naive:pct2}} |
| Bộ sinh viết riêng, đuôi số phiên hình học, 2% đến 12% | {{S-own-delta:pct2}} | {{S-own-naive:pct2}} |

## 6. Đoạn dữ liệu Criteo

Số đo trên bộ dữ liệu đã lấy mẫu lại này, tính lại từ tổng và tích chéo đã lưu.

| Đoạn | SMD lớn nhất | λ | Khoảng 95% | Khoảng 99% | Đạt điều kiện |
|---|---|---|---|---|---|
| A | {{seg.A.max_smd_own:f4}} | {{seg.A.lambda_library:f3}} | {{seg.A.library95:vn}} | {{seg.A.library99:vn}} | {{seg.A.meets_99}} |
| B | {{seg.B.max_smd_own:f4}} | {{seg.B.lambda_library:f3}} | {{seg.B.library95:vn}} | {{seg.B.library99:vn}} | {{seg.B.meets_99}} |
| C | {{seg.C.max_smd_own:f4}} | {{seg.C.lambda_library:f3}} | {{seg.C.library95:vn}} | {{seg.C.library99:vn}} | {{seg.C.meets_99}} |
| D | {{seg.D.max_smd_own:f4}} | {{seg.D.lambda_library:f3}} | {{seg.D.library95:vn}} | {{seg.D.library99:vn}} | {{seg.D.meets_99}} |
| E | {{seg.E.max_smd_own:f4}} | {{seg.E.lambda_library:f3}} | {{seg.E.library95:vn}} | {{seg.E.library99:vn}} | {{seg.E.meets_99}} |
| F | {{seg.F.max_smd_own:f4}} | {{seg.F.lambda_library:f3}} | {{seg.F.library95:vn}} | {{seg.F.library99:vn}} | {{seg.F.meets_99}} |
| G | {{seg.G.max_smd_own:f4}} | {{seg.G.lambda_library:f3}} | {{seg.G.library95:vn}} | {{seg.G.library99:vn}} | {{seg.G.meets_99}} |
| H | {{seg.H.max_smd_own:f4}} | {{seg.H.lambda_library:f3}} | {{seg.H.library95:vn}} | {{seg.H.library99:vn}} | {{seg.H.meets_99}} |

Đoạn A: khoảng của λ không chứa 1 ở cả mức 95% và 99%, nên **không đạt**. Ngưỡng không được nới. Một ước lượng λ viết lại độc lập cho khoảng 99% {{G-OWN99:vn}}, chênh lệch ước lượng điểm lớn nhất với thư viện ở các đoạn A, B, C, D, H là {{G-LAMGAP:sci}}.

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
