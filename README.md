# Phòng thí nghiệm A/B

[English](README.en.md)

Công cụ giúp chuyên viên phân tích sản phẩm quyết định **một thử nghiệm A/B có đáng tin không, có nên tung bản mới không, và cần bao nhiêu người**. Dự án cũng phân tích một phễu mua hàng để chọn bước đáng thử.

**Dùng thử:** https://ecommerce-experiment-lab.streamlit.app (không cần đăng nhập; nếu web đang ngủ, bấm nút đánh thức rồi chờ một chút)

![Trang kết luận thí nghiệm, mở sẵn với một ví dụ dùng số giả định](docs/images/ket-luan.png)

## Ba phát hiện

**1. Tỷ lệ chia nhóm đúng chưa chắc hai nhóm giống nhau.** Bộ dữ liệu quảng cáo của Criteo được dự án tách thành 8 đoạn (đây là suy luận của dự án, không phải thông tin được công bố). Cả 8 đoạn đều đúng tỷ lệ 85/15 (p từ 0,995 trở lên), vốn là điều gần như chắc chắn vì dữ liệu đã được lấy mẫu lại về tỷ lệ này. Vậy mà ở 4 đoạn B, C, D, H, chênh lệch đặc trưng lớn nhất giữa hai nhóm (SMD, tính theo độ lệch chuẩn) là 0,055 đến 0,130, trong khi 200 lần chia giả ngẫu nhiên ở các đoạn đó không lần nào quá 0,012. Nguyên nhân chưa được chứng minh. [Chi tiết](reports/trustworthiness.md)

**2. So người "đã thấy" với "chưa thấy" quảng cáo phóng đại hiệu quả.** Ở đoạn A, khoảng 3,5 lần trở lên với lượt vào trang và 2,2 lần với chuyển đổi trong mọi kịch bản đã thử. Đoạn A **không đạt tiêu chí λ** (λ đo xem nhóm chứng có đủ những người "sẽ thấy quảng cáo" không; 1 là đủ, đo được 0,962). Vì vậy mỗi con số đi kèm khoảng độ nhạy, tức kết quả đổi đến đâu nếu chỗ lệch là thật (không phải khoảng tin cậy). [Chi tiết](reports/results/notes_effects.md)

| Đoạn A (không đạt tiêu chí λ), lượt vào trang, điểm % | Ước lượng [khoảng tin cậy 95%] | Độ nhạy |
|---|---|---|
| So sánh ngây thơ: đã thấy trừ chưa thấy | 35,44 [35,20; 35,69] | |
| CACE: hiệu quả lên người thật sự thấy | 10,11 [8,90; 11,32] | 6,28 đến 10,11 |
| ITT: hiệu quả tính trên mọi người được bốc thăm | 0,266 [0,234; 0,298] | 0,136 đến 0,266 |

**3. Xem kết quả nhiều lần làm báo động giả tăng.** Chia giả 983.259 người thật thành hai nhóm không hề khác nhau, rồi xem 14 lần với ngưỡng 1,96: 22,3% (vào trang) và 21,8% (chuyển đổi) số lần thấy "có khác biệt", thay vì 5%. Biên tuần tự O'Brien-Fleming (ngưỡng cao lúc đầu, hạ dần) giữ ở 5,1% và 4,8%. Mỗi "ngày" ở đây là giả vì Criteo không có cột thời gian. [Chi tiết](reports/results/notes_peeking.md)

## Kiểm chứng thư viện thống kê

Ngưỡng được đặt trước lần chạy đầy đủ. 104 trong 110 phép kiểm có ngưỡng đạt; hai hạng mục không đạt được giữ nguyên và giải thích.

| Ngưỡng đặt trước | Đo được | Kết luận |
|---|---|---|
| Khớp statsmodels/scipy, sai lệch tương đối dưới 1e-8 | lớn nhất 6,5e-12 (sau quy đổi quy ước công thức) | đạt |
| Khoảng 95% phủ 94,5 đến 95,5% (22 cấu hình, mỗi cấu hình 20.000 lượt) | 94,86% đến 95,28% | đạt |
| Sai lầm loại I của biên tuần tự 4,85 đến 5,15% (200.000 lượt) | 4,90% đến 5,02% | đạt |
| Biên tuần tự lệch nguồn công bố dưới 0,002 | 1,1e-04 | đạt |
| Chẩn đoán λ đúng ít nhất 95% lượt trên dữ liệu mô phỏng | 67% đến 100% | **không đạt** (2/12 trường hợp) |
| Đoạn dùng để kết luận nhân quả: SMD dưới 0,01 và khoảng của λ chứa 1 | SMD 0,0032; λ 0,962, khoảng 99% [0,925; 0,998] | **không đạt** (đoạn A, 4 dòng kiểm) |

Bảng đầy đủ: [reports/validation.md](reports/validation.md). Công thức và lý do: [docs/METHODS.md](docs/METHODS.md). Khuyến nghị cho người ra quyết định: [reports/recommendations.md](reports/recommendations.md).

CI trên GitHub chạy 1.187 test nhanh; 44 test mô phỏng dài chạy riêng hằng tuần; 24 test cần tài khoản BigQuery không nằm trong CI. Độ phủ mã 98,67%, riêng phần thống kê và luật kết luận 99,53% (đo trên một bản clone sạch; CI đòi ít nhất 85% và 95%).

## Phễu mua hàng và một thí nghiệm nên thử

Phễu cho biết bao nhiêu **phiên** (lượt ghé) đi tiếp từ bước này sang bước sau. Số ở đây là **mô tả**, không phải nhân quả, từ bộ GA4 mẫu đã làm mờ của Google, kỳ 26/11/2020–31/01/2021. Trước đó hành động thêm giỏ gần như không được ghi nên không dùng.

- **Bước được chọn: xem sản phẩm → thêm vào giỏ.** Trong 54.315 phiên xem sản phẩm, 26,3% [25,9; 26,7] thêm giỏ (44.217 người). Bước này mất 40.025 phiên, hai bước sau mất 9.201 và 2.382.
- Vào trang → xem sản phẩm mất nhiều hơn (213.043 phiên) nhưng không chọn, vì giả định nhiều lượt ghé không có ý định mua. Tiêu chí chọn được ghi sau khi đã thấy số tổng từng bước.
- **Khoảng tin cậy phải tính theo người**, vì một người có nhiều phiên. Chia giả người thật thành hai nhóm, 20.000 lần mỗi chỉ số: tính theo người báo động giả 5,1 đến 5,2% (mong muốn 5%), coi mỗi phiên là một người thì tới 9,2%.
- **Thí nghiệm đề xuất, chưa chạy:** nhận người 4 tuần (7 tuần cả chạy thử và chờ mua) để có ít nhất 80% cơ hội phát hiện tỷ lệ phiên có thêm giỏ tăng 10% tương đối (khoảng 2 điểm %). Cách tính: **theo phiên, nền tháng 1** (19,6%). Mức tăng 5% cần 14 tuần theo cùng cách tính. Tính **theo người** (người xem sản phẩm có thêm giỏ), **nền cả 67 ngày** (26,7%) và chỉ xem một lần thì mức 10% khoảng 2 tuần; bản thiết kế lấy tháng 1 cho thận trọng.

15 số kiểm soát GA4, mỗi số tính bằng hai truy vấn viết độc lập, đều khớp. Chi tiết: [phân tích phễu](reports/results/notes_funnel.md), [bản thiết kế thí nghiệm](reports/experiment_design.md).

![Trang phễu mua hàng: bước xem sản phẩm đến thêm giỏ được chọn](docs/images/pheu.png)

## Web có gì

| Trang | Bạn làm được gì |
|---|---|
| Kết luận thí nghiệm | Dán số người và số chuyển đổi hai nhóm, nhận một trong năm kết luận |
| Cần bao nhiêu người | Nhập tỷ lệ nền và mức muốn phát hiện, nhận cỡ mẫu và số tuần |
| Nhìn trộm | Chọn số lần xem, thấy báo động giả tăng và biên tuần tự giữ nó |
| Thí nghiệm thật | So ba cách đo trên Criteo, xem đoạn nào không dùng được |
| Phễu mua hàng | Xem bước nào mất nhiều phiên nhất, lọc theo thiết bị hoặc kênh, mang tỷ lệ nền sang trang cỡ mẫu |
| Phương pháp và giới hạn | Công thức, bảng kiểm chứng, nguồn |

![Trang thí nghiệm thật: so sánh ngây thơ với CACE ở đoạn A](docs/images/thi-nghiem-that.png)

![Trang nhìn trộm: mô phỏng báo động giả theo số lần xem](docs/images/nhin-tron.png)

## Cách chạy

Cần Git và [uv](https://docs.astral.sh/uv/) (uv tự dùng Python 3.12). Web chạy trên máy của bạn.

```bash
git clone https://github.com/paterdubs/ecommerce-experiment-lab.git
cd ecommerce-experiment-lab
uv sync
uv run streamlit run app/Home.py
```

Mở được ngay sau khi clone: số tổng hợp đã nằm sẵn trong `data/published/`, không cần tải dữ liệu gốc hay tài khoản nào.

Muốn tính lại từ đầu:

```bash
uv run explab all
```

Lệnh này tải dữ liệu gốc (Criteo khoảng 311 MB, ASOS khoảng 2,7 MB), dựng bảng, đối chiếu số kiểm soát, phân tích và xuất số; ghi đè `reports/results/` và `data/published/`, mất vài phút. Phần phễu được tính lại từ số tổng hợp có sẵn trong `data/published/ga4/`, không cần BigQuery.

Chỉ khi muốn **trích lại** số GA4 từ BigQuery mới cần tài khoản Google Cloud của riêng bạn:

```bash
cp .env.example .env                              # điền Project ID của bạn
uv run --env-file .env explab ga4 login           # đăng nhập trên trình duyệt
uv run --env-file .env explab ga4 dry-run         # ước lượng dung lượng quét, chưa chạy truy vấn
uv run --env-file .env explab ga4 check           # đối chiếu số kiểm soát
uv run --env-file .env explab ga4 extract         # ghi data/published/ga4/
```

Mỗi truy vấn đều có trần dung lượng. File `.env` không được commit.

Kiểm tra mã:

```bash
uv run ruff check .
uv run pytest -m "not slow and not cloud"
```

## Kiến trúc

```mermaid
flowchart LR
    RAW[Criteo, ASOS<br/>dữ liệu gốc] --> DB[DuckDB<br/>số kiểm soát, tổng hợp]
    BQ[GA4 mẫu<br/>trên BigQuery] -- truy vấn có trần dung lượng --> AGG[data/published/ga4<br/>số tổng hợp]
    DB --> ANA[Script phân tích]
    AGG --> ANA
    LIB[explab.stats] --> ANA
    SIM[Mô phỏng biết trước đáp án] -. kiểm chứng .-> LIB
    ANA --> RES[reports/results] --> PUB[data/published]
    PUB --> APP[Web Streamlit]
    LIB --> APP
```

```text
src/explab/     thư viện: stats/, simulate/, ga4/, decision.py, các lệnh explab
analysis/       script phân tích: a_ độ tin cậy, b_ hiệu quả, c_ xem sớm, d_ phễu
app/            web Streamlit
sql/ga4/        truy vấn BigQuery cho phễu
data/published/ số tổng hợp cho web; ga4/ là bảng trích của phễu
reports/        báo cáo, bản thiết kế thí nghiệm và results/
tests/          test, dữ liệu tự tạo, bộ kiểm chứng
docs/           METHODS, thiết kế
```

## Đánh đổi chính

| Đã chọn | Đã bỏ | Cái giá |
|---|---|---|
| Biên O'Brien-Fleming cho việc xem nhiều lần | Pocock, mSPRT | Phải định trước cỡ mẫu tối đa; cỡ này lớn hơn 4,2% so với chỉ xem một lần (14 lần xem). Pocock cần thêm 25,8% |
| Tự cài công thức bằng numpy, scipy | Gọi thẳng statsmodels | Phải tự kiểm chứng; statsmodels chỉ dùng để đối chiếu trong test |
| Tính từ tổng và tích chéo của từng nhóm | Nạp 14 triệu dòng vào bộ nhớ | Không có mômen bậc bốn, nên sai số của hồi quy Lin là OLS cổ điển, không phải sandwich |
| Giữ ngưỡng λ đã đặt, báo đoạn A là không đạt kèm độ nhạy | Nới ngưỡng cho đoạn A qua | Kết luận chính yếu hơn và phải ghi chú ở mọi nơi |
| Trích số tổng hợp GA4 một lần, web và phân tích đọc file | Truy vấn BigQuery mỗi lần dùng | Web chỉ cho chọn thiết bị hoặc kênh: ô ghép thiết bị × kênh có số phiên nhưng không có phân phối theo người, nên không tính được khoảng tin cậy |

## Hạn chế

- Chỉ đoạn A được dùng để nói quảng cáo gây ra thay đổi, và đoạn A không đạt tiêu chí λ. Ở B, C, D, H chỉ có chênh lệch giữa hai nhóm.
- Dữ liệu Criteo đã được lấy mẫu lại khi công bố. Số tuyệt đối thuộc bộ dữ liệu này, không phải hiệu quả quảng cáo của Criteo.
- "Chẩn đoán phù hợp" không phải bằng chứng là không lệch: có kiểu lấy mẫu mà phép chẩn đoán chỉ bắt đúng 67% lượt mô phỏng.
- Việc tách 8 đoạn là suy luận. Criteo không có mã người dùng (dòng trùng được giữ nguyên) và không có thời gian.
- Trên ASOS, 20 cặp so sánh từng vượt ngưỡng 1,96 rồi mất ý nghĩa. Không biết đáp án thật nên không gọi đó là báo động giả.
- Độ phủ và sai lầm loại I chỉ đúng cho các cấu hình đã mô phỏng.
- Phễu chỉ cho biết người dùng dừng ở đâu, không cho biết vì sao. Dữ liệu đã làm mờ, chỉ 67 ngày, có mùa lễ. Tỷ lệ xem → thêm giỏ theo tuần đi từ 35,4% xuống 17,0%.
- GA4 ghi thiếu: trong kỳ dùng, 25,3% phiên có mua nằm ngoài phễu đóng (không đi đủ các bước trước); 33,1% phiên không rõ kênh.
- Thí nghiệm ở bản thiết kế **chưa chạy**. Thêm giỏ tăng không bảo đảm doanh thu tăng.
- Chưa có link web công khai.

## Nguồn dữ liệu và giấy phép

Đây là dữ liệu của những công ty khác nhau, không ghép thành một câu chuyện. Repo không chứa dữ liệu gốc.

| Nguồn | Dùng để | Giấy phép |
|---|---|---|
| [Criteo Uplift v2.1](https://huggingface.co/datasets/criteo/criteo-uplift). Diemert, Betlei, Renaudin, Amini, *A Large Scale Benchmark for Uplift Modeling*, AdKDD 2018 | Suy luận nhân quả, chia giả | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): **phi thương mại**; số suy ra giữ cùng giấy phép |
| [ASOS Digital Experiments](https://osf.io/64jsb/). Liu, Cardoso, Couturier, McCoy (2021) | Xem sớm trên mốc thời gian thật | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [GA4 mẫu](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) | Phễu, thiết kế thí nghiệm | **Chưa xác minh**: trang chính thức không ghi giấy phép dữ liệu. Repo chỉ chứa số tổng hợp, không có mã người dùng |

Giấy phép [MIT](LICENSE) áp cho mã nguồn. Số dẫn xuất từ các bộ dữ liệu, kể cả số trong tài liệu và ảnh, theo giấy phép của nguồn, không theo MIT. Chi tiết theo thư mục: [data/published/](data/published/LICENSE.md), [reports/results/](reports/results/LICENSE.md), [reports/audit/out/](reports/audit/out/LICENSE.md). Các tác giả nguồn không bảo trợ hay xác nhận dự án này.
