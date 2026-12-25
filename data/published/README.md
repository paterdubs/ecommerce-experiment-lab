# Số tổng hợp cho web

Tạo bằng `explab export` từ `reports/results/`; không sửa tay. Giấy phép: [LICENSE.md](LICENSE.md). Danh sách file, số dòng, kiểu cột và mã SHA-256: `manifest.json`.

Đọc bằng `explab.export.load_table(tên)`. Ô trống là không có giá trị, không phải 0. Tỷ lệ ở thang 0 đến 1.

## b_effects.csv

Chênh lệch hai nhóm, ITT, diff_over_exposed_share và so sánh ngây thơ theo đoạn.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `n_treatment` | Số người nhóm thử |
| `n_control` | Số người nhóm chứng |
| `n_exposed` | Số người nhóm thử đã thấy quảng cáo |
| `exposed_share_of_treatment` | Tỷ lệ nhóm thử đã thấy quảng cáo |
| `control_rate` | Tỷ lệ ở nhóm chứng |
| `treatment_rate` | Tỷ lệ ở nhóm thử |
| `diff_t_minus_c` | Tỷ lệ nhóm thử trừ nhóm chứng (ITT nếu reading cho phép đọc là hiệu quả) |
| `diff_ci95_low` | Cận dưới khoảng tin cậy 95% của diff_t_minus_c |
| `diff_ci95_high` | Cận trên khoảng tin cậy 95% của diff_t_minus_c |
| `relative_lift` | Chênh lệch chia tỷ lệ nhóm chứng (0,1 = 10%) |
| `relative_lift_ci95_low` | Cận dưới khoảng tin cậy 95% của relative_lift |
| `relative_lift_ci95_high` | Cận trên khoảng tin cậy 95% của relative_lift |
| `diff_over_exposed_share` | Chênh lệch chia tỷ lệ đã thấy; chỉ ở đoạn A mới đọc là CACE |
| `diff_over_exposed_share_ci95_low` | Cận dưới khoảng tin cậy 95% của diff_over_exposed_share |
| `diff_over_exposed_share_ci95_high` | Cận trên khoảng tin cậy 95% của diff_over_exposed_share |
| `naive` | So sánh ngây thơ: người đã thấy trừ mọi người chưa thấy |
| `naive_ci95_low` | Cận dưới khoảng tin cậy 95% của naive |
| `naive_ci95_high` | Cận trên khoảng tin cậy 95% của naive |
| `naive_over_cace` | naive chia diff_over_exposed_share (hoặc cace); ngoài đoạn A không phải mức phóng đại |
| `exposed_rate` | Tỷ lệ kết quả của người đã thấy quảng cáo |
| `would_see_rate_without_ad` | Ước tính tỷ lệ của người đã thấy nếu không có quảng cáo (chỉ đoạn A) |
| `would_see_over_control` | would_see_rate_without_ad chia control_rate (chỉ đoạn A) |
| `warnings` | Cảnh báo của hàm thống kê, cách nhau bằng dấu chấm phẩy; trống là không có |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |
| `itt_sensitivity_low` | Nhỏ nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `itt_sensitivity_high` | Lớn nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_low` | Nhỏ nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_high` | Lớn nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_low` | Nhỏ nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_high` | Lớn nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_low` | Nhỏ nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_high` | Lớn nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_low` | Nhỏ nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_high` | Lớn nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |

## b_rates.csv

Tỷ lệ visit và chuyển đổi của từng nhóm người.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `group` | Nhóm người: control, treatment, exposed (đã thấy quảng cáo), unexposed_treatment (nhóm thử chưa thấy), not_exposed_incl_control (chưa thấy, gồm cả nhóm chứng) |
| `n` | Số người |
| `events` | Số người có kết quả |
| `rate` | Tỷ lệ (0 đến 1) |
| `rate_ci95_low` | Cận dưới khoảng tin cậy 95% của rate |
| `rate_ci95_high` | Cận trên khoảng tin cậy 95% của rate |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |

## b_sensitivity_control.csv

Độ nhạy đoạn A, kịch bản nhóm chứng thiếu người (giả thuyết).

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `scenario` | Giá trị λ được giả định |
| `lambda` | λ: 1 là nhóm chứng đủ người 'sẽ thấy quảng cáo', 0 là thiếu hẳn |
| `itt` | ITT dưới kịch bản (ước lượng điểm, không có khoảng tin cậy) |
| `relative_lift` | Chênh lệch chia tỷ lệ nhóm chứng (0,1 = 10%) |
| `cace` | CACE đoạn A dưới kịch bản (ước lượng điểm) |
| `would_see_rate_without_ad` | Ước tính tỷ lệ của người đã thấy nếu không có quảng cáo (chỉ đoạn A) |
| `naive` | So sánh ngây thơ: người đã thấy trừ mọi người chưa thấy |
| `naive_over_cace` | naive chia diff_over_exposed_share (hoặc cace); ngoài đoạn A không phải mức phóng đại |
| `lambda_at_zero_effect` | Giá trị λ mà tại đó hiệu quả bằng 0 |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |
| `itt_sensitivity_low` | Nhỏ nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `itt_sensitivity_high` | Lớn nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_low` | Nhỏ nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_high` | Lớn nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_low` | Nhỏ nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_high` | Lớn nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_low` | Nhỏ nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_high` | Lớn nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_low` | Nhỏ nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_high` | Lớn nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |

## b_sensitivity_sampling.csv

Độ nhạy đoạn A, kịch bản lấy mẫu theo visit (giả thuyết).

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `weight_visit0` | Trọng số của một người không visit so với người có visit (inf: chỉ tính người không visit) |
| `lambda` | λ: 1 là nhóm chứng đủ người 'sẽ thấy quảng cáo', 0 là thiếu hẳn |
| `exposed_share_of_treatment` | Tỷ lệ nhóm thử đã thấy quảng cáo |
| `control_rate` | Tỷ lệ ở nhóm chứng |
| `treatment_rate` | Tỷ lệ ở nhóm thử |
| `itt` | ITT dưới kịch bản (ước lượng điểm, không có khoảng tin cậy) |
| `relative_lift` | Chênh lệch chia tỷ lệ nhóm chứng (0,1 = 10%) |
| `cace` | CACE đoạn A dưới kịch bản (ước lượng điểm) |
| `would_see_rate_without_ad` | Ước tính tỷ lệ của người đã thấy nếu không có quảng cáo (chỉ đoạn A) |
| `naive` | So sánh ngây thơ: người đã thấy trừ mọi người chưa thấy |
| `naive_over_cace` | naive chia diff_over_exposed_share (hoặc cace); ngoài đoạn A không phải mức phóng đại |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |
| `itt_sensitivity_low` | Nhỏ nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `itt_sensitivity_high` | Lớn nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_low` | Nhỏ nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_high` | Lớn nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_low` | Nhỏ nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_high` | Lớn nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_low` | Nhỏ nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_high` | Lớn nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_low` | Nhỏ nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_high` | Lớn nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |

## b_adjustment.csv

Ba cách ước lượng ITT: không hiệu chỉnh, CUPED, Lin.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `method` | Cách ước lượng: unadjusted, cuped, lin |
| `n_treatment` | Số người nhóm thử |
| `n_control` | Số người nhóm chứng |
| `estimate` | Ước lượng chênh lệch thử trừ chứng theo cách đó |
| `change_vs_unadjusted` | Thay đổi tương đối so với không hiệu chỉnh |
| `standard_error` | Sai số chuẩn |
| `standard_error_fixed_mean` | Sai số chuẩn khi bỏ phần do ước lượng trung bình (chỉ Lin) |
| `estimate_ci95_low` | Cận dưới khoảng tin cậy 95% của estimate |
| `estimate_ci95_high` | Cận trên khoảng tin cậy 95% của estimate |
| `variance_reduction` | Tỷ lệ giảm phương sai so với không hiệu chỉnh |
| `people_saved_share` | Tỷ lệ số người tiết kiệm được ở cùng độ chính xác |
| `features_used` | Đặc trưng được dùng để hiệu chỉnh |
| `features_dropped` | Đặc trưng bị loại |
| `warnings` | Cảnh báo của hàm thống kê, cách nhau bằng dấu chấm phẩy; trống là không có |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |
| `itt_sensitivity_low` | Nhỏ nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `itt_sensitivity_high` | Lớn nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_low` | Nhỏ nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_high` | Lớn nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_low` | Nhỏ nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_high` | Lớn nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_low` | Nhỏ nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_high` | Lớn nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_low` | Nhỏ nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_high` | Lớn nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |

## b_pooling.csv

Đóng góp của từng đoạn vào chênh lệch khi gộp 8 đoạn.

| Cột | Mô tả |
|---|---|
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `reading` | Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số |
| `n` | Số người |
| `share_of_people` | Tỷ trọng số người của đoạn |
| `diff_t_minus_c` | Tỷ lệ nhóm thử trừ nhóm chứng (ITT nếu reading cho phép đọc là hiệu quả) |
| `weighted_contribution` | share_of_people nhân diff_t_minus_c |
| `pooled_diff` | Chênh lệch khi gộp 8 đoạn; không phải hiệu quả |
| `segment_meets_causal_criterion` | Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; khoảng 99% của λ chứa 1, không chứa 0) |
| `segment_lambda` | λ đo được của đoạn |
| `segment_lambda_ci99_low` | Cận dưới khoảng 99% của λ đoạn |
| `segment_lambda_ci99_high` | Cận trên khoảng 99% của λ đoạn |
| `segment_lambda_diagnosis` | Chẩn đoán λ của đoạn |
| `itt_sensitivity_low` | Nhỏ nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `itt_sensitivity_high` | Lớn nhất của itt qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_low` | Nhỏ nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `relative_lift_sensitivity_high` | Lớn nhất của relative_lift qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_low` | Nhỏ nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `cace_sensitivity_high` | Lớn nhất của cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_low` | Nhỏ nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `naive_over_cace_sensitivity_high` | Lớn nhất của naive_over_cace qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_low` | Nhỏ nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |
| `would_see_rate_without_ad_sensitivity_high` | Lớn nhất của would_see_rate_without_ad qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo (chỉ có ở đoạn A; không phải khoảng tin cậy) |

## a_balance.csv

SRM và cân bằng đặc trưng theo đoạn.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `n_treatment` | Số người nhóm thử |
| `n_control` | Số người nhóm chứng |
| `treatment_share` | Tỷ lệ người ở nhóm thử |
| `srm_statistic` | Thống kê khi bình phương của SRM |
| `srm_p` | p-value của SRM |
| `srm_mismatch` | Có lệch tỷ lệ chia nhóm ở ngưỡng p < 0,001 không |
| `n_exposed` | Số người nhóm thử đã thấy quảng cáo |
| `exposed_share_of_treatment` | Tỷ lệ nhóm thử đã thấy quảng cáo |
| `max_smd` | SMD lớn nhất (trị tuyệt đối) trong 12 đặc trưng, thử so với chứng |
| `max_smd_feature` | Đặc trưng có SMD lớn nhất |
| `balance_statistic` | Thống kê cân bằng gộp 12 đặc trưng |
| `dof` | Bậc tự do |
| `balance_p` | p-value của thống kê cân bằng |
| `random_max_smd_median` | SMD lớn nhất điển hình nếu chia nhóm ngẫu nhiên (trung vị) |
| `random_max_smd_q99` | Phân vị 99% của SMD lớn nhất nếu chia nhóm ngẫu nhiên |
| `control_vs_unexposed_max_smd` | SMD lớn nhất giữa nhóm chứng và người chưa thấy |
| `control_vs_unexposed_feature` | Đặc trưng ứng với SMD đó |
| `control_vs_unexposed_p` | p-value cân bằng giữa nhóm chứng và người chưa thấy |

## a_placebo.csv

Phép chia giả trong riêng nhóm thử, làm mốc cho độ lệch ngẫu nhiên.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `split_from` | Nhóm được chia giả |
| `small_part_share_target` | Tỷ phần dự kiến của phần nhỏ |
| `splits` | Số lần chia giả |
| `seed` | Seed của bộ sinh số ngẫu nhiên |
| `median_max_smd` | Trung vị SMD lớn nhất qua các lần chia giả |
| `largest_max_smd` | SMD lớn nhất cao nhất qua các lần chia giả |
| `median_balance_p` | Trung vị p-value qua các lần chia giả |
| `share_p_below_0_05` | Tỷ lệ lần chia giả có p < 0,05 |
| `real_max_smd` | SMD lớn nhất của phép chia thật |
| `splits_with_max_smd_at_least_real` | Số lần chia giả có SMD lớn nhất từ mức thật trở lên |
| `splits_with_p_at_most_real` | Số lần chia giả có p không quá p thật |

## a_lambda.csv

Chẩn đoán λ theo đoạn.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `n_exposed` | Số người nhóm thử đã thấy quảng cáo |
| `n_unexposed` | Số người nhóm thử chưa thấy quảng cáo |
| `n_control` | Số người nhóm chứng |
| `lambda` | λ: 1 là nhóm chứng đủ người 'sẽ thấy quảng cáo', 0 là thiếu hẳn |
| `ci95_low` | Cận dưới khoảng 95% của λ (trống nếu tập không phải một khoảng) |
| `ci95_high` | Cận trên khoảng 95% của λ |
| `ci95_set` | Tập tin cậy 95% của λ |
| `ci99_low` | Cận dưới khoảng 99% của λ (trống nếu tập không phải một khoảng) |
| `ci99_high` | Cận trên khoảng 99% của λ |
| `ci99_set` | Tập tin cậy 99% của λ |
| `diagnosis` | Kết quả chẩn đoán λ |
| `common_lambda_statistic` | Thống kê kiểm định 12 đặc trưng cùng một λ |
| `common_lambda_dof` | Bậc tự do của kiểm định đó |
| `common_lambda_p` | p-value của kiểm định đó |

## a_f3.csv

Nhóm chứng so với người chưa thấy quảng cáo ở đặc trưng f3.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `f3_mean_treatment` | Trung bình f3 của nhóm thử |
| `f3_mean_unexposed` | Trung bình f3 của người chưa thấy trong nhóm thử |
| `f3_mean_control` | Trung bình f3 của nhóm chứng |
| `u_minus_c_expected` | Hiệu f3 (chưa thấy trừ chứng) phải có nếu phân nhóm đúng |
| `u_minus_c_observed` | Hiệu f3 (chưa thấy trừ chứng) đo được |
| `u_minus_c_expected_smd` | u_minus_c_expected theo đơn vị độ lệch chuẩn |
| `u_minus_c_observed_smd` | u_minus_c_observed theo đơn vị độ lệch chuẩn |

## a_label_sampling.csv

Thử giả thuyết lấy mẫu theo visit: có trọng số nào làm hai nhóm cân bằng không.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `weights_tried` | Số trọng số đã thử |
| `f3_smd_unweighted` | SMD của f3 (thử trừ chứng) khi chưa đặt trọng số |
| `f3_smd_smallest_abs` | Trị tuyệt đối SMD f3 nhỏ nhất đạt được |
| `f3_best_weight` | Trọng số cho SMD f3 nhỏ nhất |
| `f3_gap_changes_sign` | Hiệu f3 có đổi dấu trong dải trọng số không |
| `max_smd_unweighted` | SMD lớn nhất khi chưa đặt trọng số |
| `max_smd_smallest` | SMD lớn nhất nhỏ nhất đạt được |
| `max_smd_best_weight` | Trọng số đạt mức đó |

## a_reweighted_lambda.csv

λ của đoạn A khi tính lại trọng số người không visit (giả thuyết).

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `weight_visit0` | Trọng số của một người không visit so với người có visit (inf: chỉ tính người không visit) |
| `lambda` | λ: 1 là nhóm chứng đủ người 'sẽ thấy quảng cáo', 0 là thiếu hẳn |
| `max_smd` | SMD lớn nhất (trị tuyệt đối) trong 12 đặc trưng, thử so với chứng |

## c_aa.csv

A/A trên người dùng thật: tỷ lệ báo động giả theo số lần xem và quy tắc.

| Cột | Mô tả |
|---|---|
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `looks` | Số lần xem |
| `rule` | Quy tắc dừng: every_look_1_96, final_look_only, obrien_fleming, pocock |
| `false_alarm_rate` | Tỷ lệ báo động giả đo được |
| `mc_standard_error` | Sai số chuẩn do mô phỏng |
| `half_width_95` | Nửa độ rộng khoảng 95% do mô phỏng |
| `exact_rate` | Tỷ lệ theo lý thuyết |
| `runs` | Số lượt mô phỏng |
| `seed` | Seed của bộ sinh số ngẫu nhiên |
| `people` | Số người được chia giả |
| `successes` | Số người có kết quả |

## c_aa_by_look.csv

A/A: tỷ lệ báo động giả cộng dồn sau mỗi lần xem, kèm biên.

| Cột | Mô tả |
|---|---|
| `outcome` | Kết quả đo: visit (vào trang) hoặc conversion (mua) |
| `looks` | Số lần xem |
| `rule` | Quy tắc dừng: every_look_1_96, final_look_only, obrien_fleming, pocock |
| `look` | Thứ tự lần xem |
| `information_fraction` | Phần thông tin đã có (0 đến 1) |
| `z_bound` | Biên trên trị tuyệt đối của z; trống là không xem ở lần này |
| `false_alarm_rate_so_far` | Tỷ lệ đã báo động giả tính đến lần xem này |
| `runs` | Số lượt mô phỏng |

## c_design.csv

Cái giá về cỡ mẫu của biên tuần tự (tính từ công thức).

| Cột | Mô tả |
|---|---|
| `looks` | Số lần xem |
| `rule` | Quy tắc dừng: every_look_1_96, final_look_only, obrien_fleming, pocock |
| `alpha` | Mức ý nghĩa hai phía |
| `power` | Công suất thiết kế |
| `inflation_factor` | Cỡ mẫu tối đa chia cỡ mẫu khi chỉ xem một lần |
| `final_z_bound` | Biên ở lần xem cuối |
| `average_share_of_maximum_with_effect` | Cỡ mẫu trung bình trên cỡ tối đa khi có hiệu quả |
| `average_share_of_maximum_no_effect` | Cỡ mẫu trung bình trên cỡ tối đa khi không có hiệu quả |
| `average_vs_single_look_with_effect` | Cỡ mẫu trung bình so với xem một lần, khi có hiệu quả |
| `average_vs_single_look_no_effect` | Cỡ mẫu trung bình so với xem một lần, khi không có hiệu quả |

## c_asos_summary.csv

Đếm các cặp so sánh ASOS theo chỉ số.

| Cột | Mô tả |
|---|---|
| `metric_id` | Mã chỉ số của ASOS (1 đến 4) |
| `binary` | Chỉ số nhị phân không; chỉ số khác nhị phân thì biên chỉ là xấp xỉ |
| `subset` | Tập cặp so sánh được đếm: all hoặc theo số lần xem |
| `comparisons` | Số cặp so sánh |
| `comparisons_without_usable_rows` | Số cặp không có dòng dùng được |
| `rows` | Số mốc thời gian |
| `bad_rows` | Số mốc bị loại do phương sai trống hoặc bằng 0 |
| `comparisons_last_row_left_out` | Số cặp bị loại mốc cuối |
| `looks_min` | Số lần xem ít nhất |
| `looks_median` | Số lần xem trung vị |
| `looks_max` | Số lần xem nhiều nhất |
| `naive_ever` | Từng vượt 1,96 ở ít nhất một mốc |
| `naive_final` | Vượt 1,96 ở mốc cuối |
| `naive_lost` | Từng vượt 1,96 nhưng mốc cuối thì không (không có nghĩa là báo động giả) |
| `obf_ever` | Từng vượt biên O'Brien-Fleming |
| `obf_final` | Vượt biên O'Brien-Fleming ở mốc cuối |
| `obf_lost` | Từng vượt biên O'Brien-Fleming nhưng mốc cuối thì không |
| `new_data_ever` | Như naive_ever, chỉ tính mốc có thêm người |
| `new_data_lost` | Như naive_lost, chỉ tính mốc có thêm người |
| `both_directions` | Có mốc z từ 1,96 trở lên và có mốc từ -1,96 trở xuống |
| `naive_lost_first_before_half` | Trong số naive_lost, số vượt lần đầu khi chưa được nửa số người |
| `obf_ever_but_final_not_1_96` | Vượt biên O'Brien-Fleming nhưng cuối không vượt 1,96 |
| `final_1_96_but_obf_never` | Cuối vượt 1,96 nhưng chưa bao giờ vượt biên O'Brien-Fleming |

## c_asos_pairs.csv

Một dòng cho mỗi cặp so sánh và chỉ số ASOS.

| Cột | Mô tả |
|---|---|
| `metric_id` | Mã chỉ số của ASOS (1 đến 4) |
| `binary` | Chỉ số nhị phân không; chỉ số khác nhị phân thì biên chỉ là xấp xỉ |
| `experiment_id` | Mã thí nghiệm do ASOS ẩn danh (chuỗi, giữ số 0 ở đầu) |
| `variant_id` | Mã biến thể |
| `rows` | Số mốc thời gian |
| `bad_rows` | Số mốc bị loại do phương sai trống hoặc bằng 0 |
| `valid_rows` | Số mốc dùng được |
| `last_row_left_out` | Mốc cuối có bị loại không |
| `schedule_looks` | Số mốc dùng làm lần xem cho biên tuần tự |
| `last_time` | Số ngày tại mốc cuối dùng được |
| `final_people` | Số người tại mốc cuối (cả hai nhóm) |
| `final_z` | z tại mốc cuối |
| `max_abs_z` | Trị tuyệt đối z lớn nhất |
| `both_directions` | Có mốc z từ 1,96 trở lên và có mốc từ -1,96 trở xuống |
| `naive_ever` | Từng vượt 1,96 ở ít nhất một mốc |
| `naive_significant_looks` | Số mốc vượt 1,96 |
| `naive_final` | Vượt 1,96 ở mốc cuối |
| `naive_lost` | Từng vượt 1,96 nhưng mốc cuối thì không (không có nghĩa là báo động giả) |
| `naive_first_fraction` | Phần số người khi vượt 1,96 lần đầu; trống là chưa từng |
| `new_data_ever` | Như naive_ever, chỉ tính mốc có thêm người |
| `new_data_lost` | Như naive_lost, chỉ tính mốc có thêm người |
| `obf_ever` | Từng vượt biên O'Brien-Fleming |
| `obf_significant_looks` | Số lần xem vượt biên O'Brien-Fleming |
| `obf_final` | Vượt biên O'Brien-Fleming ở mốc cuối |
| `obf_lost` | Từng vượt biên O'Brien-Fleming nhưng mốc cuối thì không |
| `obf_first_fraction` | Phần thông tin khi vượt biên lần đầu; trống là chưa từng |

## c_asos_looks.csv

Đường đi của z và biên O'Brien-Fleming, chỉ số nhị phân của ASOS.

| Cột | Mô tả |
|---|---|
| `metric_id` | Mã chỉ số của ASOS (1 đến 4) |
| `binary` | Chỉ số nhị phân không; chỉ số khác nhị phân thì biên chỉ là xấp xỉ |
| `experiment_id` | Mã thí nghiệm do ASOS ẩn danh (chuỗi, giữ số 0 ở đầu) |
| `variant_id` | Mã biến thể |
| `look` | Thứ tự lần xem |
| `time_since_start` | Số ngày từ khi bắt đầu |
| `information_fraction` | Phần thông tin đã có (0 đến 1) |
| `z` | Thống kê z cộng dồn |
| `obf_bound` | Biên O'Brien-Fleming ở lần xem này |

## validation_checks.csv

Bảng kiểm chứng thư viện thống kê.

| Cột | Mô tả |
|---|---|
| `code` | Mã phép kiểm |
| `group` | Nhóm người: control, treatment, exposed (đã thấy quảng cáo), unexposed_treatment (nhóm thử chưa thấy), not_exposed_incl_control (chưa thấy, gồm cả nhóm chứng) |
| `description` | Nội dung phép kiểm |
| `value` | Số đo (dạng chữ nếu là khoảng) |
| `threshold` | Ngưỡng đặt trước; trống là chỉ ghi nhận |
| `runs` | Số lượt mô phỏng |
| `mc_error` | Sai số mô phỏng |
| `seed` | Seed của bộ sinh số ngẫu nhiên |
| `verdict` | Kết luận: đạt, không đạt, ghi nhận |

## validation_segments.csv

Đối chiếu độc lập SMD và λ của 8 đoạn.

| Cột | Mô tả |
|---|---|
| `segment` | Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn |
| `n_treatment` | Số người nhóm thử |
| `n_control` | Số người nhóm chứng |
| `n_exposed` | Số người nhóm thử đã thấy quảng cáo |
| `max_smd_own` | SMD lớn nhất tính bằng công thức viết lại |
| `max_smd_library` | SMD lớn nhất tính bằng thư viện |
| `lambda_own` | λ tính bằng công thức viết lại |
| `lambda_library` | λ tính bằng thư viện |
| `diagnosis_library` | Chẩn đoán của thư viện |
| `own99_low` | Cận dưới khoảng 99% của λ, công thức viết lại |
| `own99_high` | Cận trên khoảng 99% của λ, công thức viết lại |
| `library99` | Khoảng 99% của λ, thư viện |
| `meets_95` | Đạt tiêu chí nhân quả với khoảng 95% (có, không) |
| `meets_99` | Đạt tiêu chí nhân quả với khoảng 99% (có, không) |

## d_period_totals.csv

Phễu GA4: số phiên tới từng bước theo kỳ, phễu đóng và mở.

| Cột | Mô tả |
|---|---|
| `period` | Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ) |
| `first_date` | Ngày đầu (YYYYMMDD) |
| `last_date` | Ngày cuối (YYYYMMDD) |
| `days` | Số ngày |
| `funnel` | closed: phiên đi đủ bước theo thứ tự; open: phiên có hành động đó |
| `step_number` | Thứ tự bước, 1 đến 5 |
| `step_name` | Bước: session_start, view_item, add_to_cart, begin_checkout, purchase |
| `sessions` | Số phiên |
| `all_sessions` | Số phiên của cả kỳ đó |
| `days_without_step` | Số ngày không phiên nào tới bước này |

## d_funnel_rates.csv

Phễu GA4: tỷ lệ qua bước của mọi người, khoảng tin cậy tính theo người.

| Cột | Mô tả |
|---|---|
| `period` | Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ) |
| `funnel` | closed: phiên đi đủ bước theo thứ tự; open: phiên có hành động đó |
| `dimension` | Cách chia nhóm: all, device (thiết bị), channel (kênh ghi ở traffic_source) |
| `value` | Nhóm (all: mọi người) |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `sessions_from` | Số phiên tới bước xuất phát |
| `sessions_to` | Số phiên đi tiếp tới bước đến |
| `n_users` | Số người đứng sau tỷ lệ |
| `rate` | Tỷ lệ (0 đến 1) |
| `ci_low` | Cận dưới khoảng tin cậy 95% |
| `ci_high` | Cận trên khoảng tin cậy 95% |
| `design_effect` | Hệ số thiết kế: phương sai tính theo người chia phương sai tính theo phiên |
| `reliable` | Đủ dữ liệu để khoảng tin cậy đáng dùng không |

## d_dropoff.csv

Phễu đóng: số phiên mất ở mỗi bước và bước được chọn để thử.

| Cột | Mô tả |
|---|---|
| `period` | Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ) |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `sessions_from` | Số phiên tới bước xuất phát |
| `sessions_to` | Số phiên đi tiếp tới bước đến |
| `sessions_lost` | Số phiên không đi tiếp |
| `people_reached` | Số người từng tới bước xuất phát |
| `eligible` | Bước có được xét chọn không (người dùng đã xem sản phẩm) |
| `chosen` | Bước được chọn để thử |

## d_robustness.csv

Các phép kiểm xem lựa chọn bước có đổi theo cách giải thích khác không.

| Cột | Mô tả |
|---|---|
| `check` | Tên phép kiểm |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `chosen_step_value` | Giá trị của bước được chọn trong phép kiểm |
| `compared_value` | Giá trị đem so trong phép kiểm |
| `holds` | Lựa chọn bước có còn đứng không |

## d_weekly.csv

Tỷ lệ qua bước theo tuần, kỳ chính.

| Cột | Mô tả |
|---|---|
| `week` | Tuần thứ mấy của kỳ chính |
| `first_date` | Ngày đầu (YYYYMMDD) |
| `last_date` | Ngày cuối (YYYYMMDD) |
| `days` | Số ngày |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `sessions_from` | Số phiên tới bước xuất phát |
| `sessions_to` | Số phiên đi tiếp tới bước đến |
| `rate` | Tỷ lệ (0 đến 1) |

## d_segments.csv

Phễu đóng chia một chiều: theo thiết bị hoặc theo kênh ghi ở traffic_source (số phiên ghép hai chiều nằm ở ga4/funnel.parquet).

| Cột | Mô tả |
|---|---|
| `period` | Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ) |
| `funnel` | closed: phiên đi đủ bước theo thứ tự; open: phiên có hành động đó |
| `dimension` | Cách chia nhóm: all, device (thiết bị), channel (kênh ghi ở traffic_source) |
| `value` | Thiết bị hoặc kênh; unknown là kênh không rõ |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `sessions_from` | Số phiên tới bước xuất phát |
| `sessions_to` | Số phiên đi tiếp tới bước đến |
| `n_users` | Số người đứng sau tỷ lệ |
| `rate` | Tỷ lệ (0 đến 1) |
| `ci_low` | Cận dưới khoảng tin cậy 95% |
| `ci_high` | Cận trên khoảng tin cậy 95% |
| `reliable` | Đủ dữ liệu để khoảng tin cậy đáng dùng không |
| `sessions_lost` | Số phiên không đi tiếp |
| `share_of_sessions_from` | Phần của nhóm trong số phiên tới bước xuất phát |
| `share_of_sessions_lost` | Phần của nhóm trong số phiên mất |

## d_segment_compare.csv

So mỗi nhóm với nhóm mốc, kỳ chính (chỉ mô tả, xấp xỉ).

| Cột | Mô tả |
|---|---|
| `dimension` | Cách chia nhóm: all, device (thiết bị), channel (kênh ghi ở traffic_source) |
| `value` | Nhóm được so |
| `reference` | Nhóm mốc |
| `step_from_name` | Bước xuất phát (all_sessions: mọi phiên, phễu mở) |
| `step_to_name` | Bước đến |
| `rate` | Tỷ lệ (0 đến 1) |
| `n_users` | Số người đứng sau tỷ lệ |
| `reference_rate` | Tỷ lệ của nhóm mốc |
| `reference_n_users` | Số người của nhóm mốc |
| `difference` | Tỷ lệ của nhóm trừ tỷ lệ của nhóm mốc (mô tả, không phải tác động) |
| `ci_low` | Cận dưới khoảng tin cậy 95% |
| `ci_high` | Cận trên khoảng tin cậy 95% |
| `ci_excludes_zero` | Khoảng của hiệu số có không chứa 0 không |

## d_baseline.csv

Tỷ lệ nền để lên kế hoạch thử, theo bước vào.

| Cột | Mô tả |
|---|---|
| `metric` | Chỉ số: next_step (người có đi sang bước kế), next_step_per_session (tính theo phiên), purchase_14d (người mua trong 14 ngày) |
| `scenario` | Giai đoạn: all (cả kỳ chính), holiday (26/11–31/12), january |
| `entry_step` | Bước mà người được đưa vào thí nghiệm, 1 đến 4 |
| `step_name` | Bước: session_start, view_item, add_to_cart, begin_checkout, purchase |
| `first_date` | Ngày đầu (YYYYMMDD) |
| `last_date` | Ngày cuối (YYYYMMDD) |
| `days` | Số ngày |
| `unit` | Đơn vị của tỷ lệ: person (người) hoặc session (phiên) |
| `n` | Số người, hoặc số phiên khi unit là session |
| `rate` | Tỷ lệ (0 đến 1) |
| `ci_low` | Cận dưới khoảng tin cậy 95%; dòng theo phiên (unit là session) coi các phiên là độc lập nên khoảng hơi hẹp |
| `ci_high` | Cận trên khoảng tin cậy 95%; dòng theo phiên (unit là session) coi các phiên là độc lập nên khoảng hơi hẹp |

## d_traffic.csv

Lượng người mới tới mỗi bước mỗi ngày.

| Cột | Mô tả |
|---|---|
| `scenario` | Giai đoạn: all (cả kỳ chính), holiday (26/11–31/12), january |
| `entry_step` | Bước mà người được đưa vào thí nghiệm, 1 đến 4 |
| `step_name` | Bước: session_start, view_item, add_to_cart, begin_checkout, purchase |
| `first_date` | Ngày đầu (YYYYMMDD) |
| `last_date` | Ngày cuối (YYYYMMDD) |
| `new_users_per_day` | Số người lần đầu trong kỳ chính tới bước đó, trung bình mỗi ngày |

## d_data_quality.csv

Số đo về dữ liệu GA4 bị làm mờ hoặc ghi thiếu.

| Cột | Mô tả |
|---|---|
| `issue` | Vấn đề dữ liệu được đếm |
| `period` | Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ) |
| `count` | Số trường hợp |
| `of` | Trên tổng số |
| `share` | count chia of |
| `source` | Nguồn của số đếm: funnel hoặc bảng kiểm dữ liệu |

## d_aa.csv

A/A trên người dùng GA4: tỷ lệ báo động giả của hai cách tính sai số.

| Cột | Mô tả |
|---|---|
| `metric` | Chỉ số: next_step (người có đi sang bước kế), next_step_per_session (tính theo phiên), purchase_14d (người mua trong 14 ngày) |
| `method` | delta_method (tính theo người) hoặc sessions_as_independent |
| `alpha` | Mức ý nghĩa hai phía |
| `false_alarm_rate` | Tỷ lệ báo động giả đo được |
| `mc_standard_error` | Sai số chuẩn do mô phỏng |
| `runs` | Số lượt mô phỏng |
| `seed` | Seed của bộ sinh số ngẫu nhiên |

## a_limits.csv

Giới hạn đo được của chẩn đoán λ (mô phỏng).

| Cột | Mô tả |
|---|---|
| `code` | Mã phép kiểm |
| `description` | Nội dung phép kiểm |
| `value` | Số đo (dạng chữ nếu là khoảng) |
| `runs` | Số lượt mô phỏng |
| `mc_error` | Sai số mô phỏng |

## a_literature.csv

Số trích từ công trình đã công bố.

| Cột | Mô tả |
|---|---|
| `source` | Công trình |
| `url` | Đường dẫn |
| `item` | Đại lượng được trích |
| `value` | Số đo (dạng chữ nếu là khoảng) |
| `what_was_tested` | Công trình đã kiểm tra điều gì |
