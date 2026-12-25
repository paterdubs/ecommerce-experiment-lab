# Giấy phép của dữ liệu trong thư mục này

Thư mục này **chỉ chứa số tổng hợp**: số đếm, tỷ lệ, ước lượng và kết quả mô phỏng.
Không có mã người dùng và không có dữ liệu gốc. Đây là số đếm tổng hợp, nhưng một số
nhóm chỉ gồm một người (có dòng `users = 1` trong `ga4/step_user_ratio.parquet` và
`ga4/user_ratio.parquet`). Giấy phép được tách theo nguồn. Giấy phép MIT của mã nguồn
không áp dụng cho số suy ra từ Criteo, ASOS và GA4.

## Criteo Uplift v2.1: CC BY-NC-SA 4.0

Các file: `b_effects.csv`, `b_rates.csv`, `b_sensitivity_control.csv`, `b_sensitivity_sampling.csv`, `b_adjustment.csv`, `b_pooling.csv`, `a_balance.csv`, `a_placebo.csv`, `a_lambda.csv`, `a_f3.csv`, `a_label_sampling.csv`, `a_reweighted_lambda.csv`, `c_aa.csv`, `c_aa_by_look.csv`, `validation_checks.csv`, `validation_segments.csv`.

- Nguồn: <https://huggingface.co/datasets/criteo/criteo-uplift> (commit `2424920`).
- Ghi công: Eustache Diemert, Artem Betlei, Christophe Renaudin, Massih-Reza Amini,
  "A Large Scale Benchmark for Uplift Modeling", AdKDD 2018 Workshop (KDD 2018).
- Giấy phép: <https://creativecommons.org/licenses/by-nc-sa/4.0/>. Phải ghi công,
  dẫn giấy phép và nói rõ đã thay đổi gì; **không dùng cho mục đích thương mại**; bản
  sửa đổi hoặc phái sinh phải chia sẻ theo **cùng giấy phép**.
- Đã biến đổi: từ dữ liệu từng người, dự án tách lại 8 đoạn (suy luận của dự án, không
  phải thông tin được công bố) rồi tính số đếm, tỷ lệ, hiệu quả, chẩn đoán cân bằng và
  phép chia giả. Các số này là bản phái sinh và giữ CC BY-NC-SA 4.0.
- Criteo cho biết dữ liệu đã được lấy mẫu lại không đều, nên các số ở đây không phản ánh
  hiệu quả quảng cáo thật của Criteo.
- `validation_checks.csv` gồm cả phép kiểm bằng mô phỏng lẫn số đo trên Criteo; cả file
  được công bố theo CC BY-NC-SA 4.0.

## ASOS Digital Experiments Dataset: CC BY 4.0

Các file: `c_asos_summary.csv`, `c_asos_pairs.csv`, `c_asos_looks.csv`.

- Nguồn: <https://osf.io/64jsb/>.
- Ghi công: C. H. Bryan Liu, Ângelo Cardoso, Paul Couturier, Emma J. McCoy,
  "ASOS Digital Experiments Dataset" (2021).
- Giấy phép: <https://creativecommons.org/licenses/by/4.0/>. Phải ghi công, dẫn giấy
  phép và nói rõ đã thay đổi gì.
- Đã biến đổi: từ số tổng hợp theo mốc thời gian, dự án tính z, biên tuần tự, rồi tóm
  tắt theo cặp so sánh và theo chỉ số. Mã thí nghiệm là mã ẩn danh của nguồn.

## Bảng không suy ra từ Criteo, ASOS hay GA4

Các file: `c_design.csv`, `a_limits.csv`, `a_literature.csv`.

Đây là số tính từ công thức hoặc mô phỏng bằng mã nguồn của dự án (mã nguồn: giấy phép
MIT, xem `LICENSE` ở gốc kho), và vài con số trích từ công trình đã công bố, có đường
dẫn ngay trong bảng.

## GA4: giấy phép dữ liệu chưa xác minh

Các file: `d_period_totals.csv`, `d_funnel_rates.csv`, `d_dropoff.csv`, `d_robustness.csv`, `d_weekly.csv`, `d_segments.csv`, `d_segment_compare.csv`, `d_baseline.csv`, `d_traffic.csv`, `d_data_quality.csv`, `d_aa.csv`.

Thư mục con `ga4/` chứa số tổng hợp của phễu, do `explab ga4 extract` tạo (danh sách file
và mã SHA-256 trong `ga4/manifest.json`). Các file `d_*.csv` ở trên được tính từ thư mục đó.

- Nguồn: bộ GA4 mẫu công khai của Google
  (`bigquery-public-data.ga4_obfuscated_sample_ecommerce`), mô tả tại
  <https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset>.
- Giấy phép dữ liệu: **chưa xác minh**. Trang chính thức không ghi giấy phép dữ liệu, nên
  dự án không khẳng định giấy phép nào; ở đây chỉ có số tổng hợp, có ghi nguồn. Giấy phép
  MIT của mã nguồn không được hiểu là giấy phép cho các số này.
- Đã biến đổi: từ số đếm theo ngày, thiết bị, kênh và số người, dự án tính tỷ lệ phễu,
  khoảng tin cậy, tỷ lệ nền và phép chia giả.
- Dữ liệu nguồn đã bị Google làm mờ; các số này không phải số thật của một cửa hàng.
- Không có `user_pseudo_id` hay mã định danh nào.

Các tác giả nguồn không bảo trợ hay xác nhận dự án này.
