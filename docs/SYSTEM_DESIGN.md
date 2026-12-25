# Thiết kế hệ thống: Phòng thí nghiệm A/B cho thương mại điện tử

Đây là file gốc của dự án. Khi file khác mâu thuẫn với file này, file này đúng.

Quy ước về số trong file này: **đo** là đã tính trên dữ liệu gốc ngày 23/12/2026; **mô phỏng** là chạy trên dữ liệu tự sinh; **có nguồn** là lấy từ tài liệu có link; **chưa đo** là còn phải kiểm chứng.

## 1. Bài toán

**Người dùng:** chuyên viên phân tích sản phẩm hoặc tăng trưởng của một sàn thương mại điện tử.

**Quyết định cần hỗ trợ:** sửa bước nào trong phễu, thử nghiệm cần bao nhiêu người và bao lâu, kết quả có đủ để tung ra không.

Bốn câu hỏi chính:

1. Khách rơi nhiều nhất ở bước nào, trên thiết bị và kênh nào?
2. Muốn phát hiện một mức cải thiện cho trước thì cần bao nhiêu người?
3. Một thí nghiệm có đáng tin không, trước khi bàn đến việc nó thắng hay thua?
4. Các cách phân tích sai phổ biến làm kết luận lệch bao nhiêu?

### Sản phẩm bàn giao

| Sản phẩm | Chứng minh kỹ năng |
|---|---|
| Web "Phòng thí nghiệm A/B": dán số liệu nhận kết luận, tính cỡ mẫu, mô phỏng nhìn trộm | Sản phẩm dùng được ngay |
| Thư viện thống kê `explab.stats`, đối chiếu với statsmodels, scipy và mô phỏng | Hiểu công thức, không chỉ gọi hàm |
| Nghiên cứu "Tỷ lệ chia nhóm đúng chưa chắc thí nghiệm đúng" trên 13,98 triệu người dùng | Suy luận nhân quả, tư duy phản biện |
| Phân tích phễu GA4 bằng BigQuery SQL trên bảng event lồng nhau | SQL nâng cao, chỉ số sản phẩm |
| Bản thiết kế thí nghiệm cho bước rơi lớn nhất; báo cáo khuyến nghị 1–2 trang | Biến phân tích thành hành động |
| README tiếng Việt và tiếng Anh, CI | Chuẩn kỹ thuật |

**Không làm:** nền tảng thí nghiệm hoàn chỉnh, thu thập sự kiện, mô hình uplift và chính sách nhắm mục tiêu, thống kê Bayes, bandit, dashboard Power BI, đăng nhập, API riêng.

**Ba bộ dữ liệu là ba nơi khác nhau.** GA4 không có thí nghiệm. Criteo không có phễu và không có thời gian. ASOS chỉ có số tổng hợp. Dự án không ghép chúng thành một công ty tưởng tượng. Chúng gặp nhau ở phương pháp: tỷ lệ nền và phương sai từ phễu là đầu vào cho máy tính cỡ mẫu.

## 2. Kiến trúc

```mermaid
flowchart LR
    CR[Criteo Uplift v2.1<br/>13.979.592 người dùng] --> RAW[data/raw]
    AS[ASOS Digital Experiments<br/>78 thí nghiệm, 24.153 mốc] --> RAW
    RAW --> BLD[DuckDB: thêm số dòng,<br/>khôi phục 8 đoạn]
    BLD --> CHK[Số kiểm soát]
    LIB[explab.stats<br/>SRM, cân bằng, IV, hiệu chỉnh,<br/>delta, tuần tự, cỡ mẫu] --> ANA
    SIM[explab.simulate<br/>biết trước đáp án] -->|kiểm chứng| LIB
    CHK --> ANA[Phân tích]
    GA[(BigQuery: GA4 mẫu)] -->|trích một lần, có trần dung lượng| PUB
    ANA --> PUB[data/published]
    PUB --> APP[Streamlit Community Cloud]
    LIB --> APP
```

| Thành phần | Chọn | Lý do |
|---|---|---|
| Phễu | BigQuery sandbox, SQL | Dữ liệu GA4 nằm sẵn ở đó; bảng event lồng nhau là kỹ năng nhà tuyển dụng hỏi |
| Xử lý Criteo | DuckDB | Đọc file nén 311 MB với dưới 1 GB RAM |
| Thống kê | numpy, scipy tự cài đặt; statsmodels chỉ dùng trong test | Tự giải thích được; có bên thứ ba để đối chiếu |
| Web | Streamlit, Plotly | Miễn phí, gọi thẳng thư viện của dự án |
| CI | GitHub Actions | Miễn phí cho repo công khai |

Công nghệ mới so với đồ án trước: BigQuery và bộ thư viện thống kê thí nghiệm.

**Chi phí: 0đ.** [BigQuery sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox) không cần thẻ, cho 1 TiB truy vấn mỗi tháng và 10 GiB lưu trữ; bảng tự hết hạn sau 60 ngày. Vì vậy dữ liệu phễu được trích một lần thành Parquet tổng hợp, các bước sau không cần đám mây. App Streamlit [ngủ sau 12 giờ](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app) không có người xem, nên cần video demo.

## 3. Cấu trúc thư mục

```text
03-experiment-lab/
├── README.md, README.en.md, LICENSE, .env.example, pyproject.toml, uv.lock
├── docs/                  # SYSTEM_DESIGN, METHODS, images/
├── src/explab/
│   ├── cli.py, config.py, ingest.py, build.py, check.py, export.py
│   ├── stats/             # power, srm, proportions, balance, iv, adjust, ratio, sequential
│   ├── simulate/          # sinh dữ liệu biết trước đáp án
│   ├── decision.py        # luật tung / không tung / chưa đủ bằng chứng
│   └── ga4/               # client.py, extract.py, check.py
├── sql/ga4/               # truy vấn BigQuery
├── analysis/              # một script cho mỗi câu hỏi
├── app/                   # Streamlit
├── data/
│   ├── raw/, interim/, work/        # không commit
│   └── published/                   # số tổng hợp cho web
├── reports/               # báo cáo, results/, number_audit.md
└── tests/                 # fixtures/ là dữ liệu tự tạo
```

**Lệnh chính:** `uv run explab <ingest|build|check|analyze|export|all>`. `all` không cần tài khoản đám mây.
**Lệnh phễu:** `uv run explab ga4 <login|dry-run|extract|check>`.

Đường dẫn làm việc lấy từ biến `EXPLAB_WORK`, mặc định `data/interim`.

## 4. Dữ liệu

| Nguồn | Nội dung | Giấy phép | Dùng để |
|---|---|---|---|
| [criteo/criteo-uplift](https://huggingface.co/datasets/criteo/criteo-uplift), commit `2424920` | 13.979.592 người dùng, 12 đặc trưng, `treatment`, `exposure`, `visit`, `conversion` | CC BY-NC-SA 4.0 (thẻ dataset) | Suy luận nhân quả, A/A |
| [ASOS Digital Experiments](https://osf.io/64jsb/) | 78 thí nghiệm, 99 cặp so sánh, 4 chỉ số, 24.153 mốc tích lũy | CC BY 4.0 (trang OSF) | Nhìn trộm trên mốc thời gian thật |
| [GA4 mẫu](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) `bigquery-public-data.ga4_obfuscated_sample_ecommerce` | Event từ 01/11/2020 đến 31/01/2021 | **Chưa xác minh:** trang chính thức không ghi giấy phép dữ liệu | Phễu |

ASOS được thêm vì đúng một lý do: Criteo không có cột thời gian, nên không thể trả lời "nếu dừng sớm thì kết luận có đổi không" bằng dữ liệu thật.

Quy tắc công bố:

- Không commit dữ liệu gốc. `data/published/` chỉ có số tổng hợp.
- Số liệu suy ra từ Criteo giữ CC BY-NC-SA 4.0, ghi trong `data/published/LICENSE.md`. Mã nguồn dùng MIT.
- Dữ liệu GA4 chỉ công bố ở dạng tổng hợp, có ghi nguồn. Không công bố `user_pseudo_id`.
- Không suy đoán đoạn nào thuộc nhà quảng cáo nào. Criteo đã cố ý ẩn thông tin đó.
- Criteo lấy mẫu lại dữ liệu nên [mức hiệu quả gốc không suy ra được](https://huggingface.co/datasets/criteo/criteo-uplift). Mọi hiệu quả trong dự án là của **bộ dữ liệu đã công bố**, không phải của quảng cáo Criteo.

### Số kiểm soát (đo)

Tính bằng DuckDB, rồi tính lại bằng pyarrow đọc thẳng file nén. `explab check` phải ra đúng các số này.

| Toàn bộ Criteo | Giá trị |
|---|---:|
| Số dòng | 13.979.592 |
| Nhóm thử / nhóm chứng | 11.882.655 / 2.096.937 |
| `visit` / `conversion` / `exposure` bằng 1 | 656.929 / 40.774 / 428.212 |
| `exposure = 1` ở nhóm chứng | 0 |
| `conversion = 1` nhưng `visit = 0` | 0 |

| Đoạn | Dòng cuối | Thử | Chứng | Visit thử / chứng | Chuyển đổi thử / chứng | Đã thấy quảng cáo |
|---|---:|---:|---:|---:|---:|---:|
| A | 6.555.058 | 5.571.799 | 983.259 | 139.410 / 21.983 | 26.522 / 3.389 | 146.766 |
| B | 8.206.083 | 1.403.372 | 247.653 | 88.248 / 12.569 | 2.050 / 178 | 39.108 |
| C | 10.219.736 | 1.711.605 | 302.048 | 146.916 / 18.049 | 3.574 / 205 | 127.234 |
| D | 12.110.763 | 1.607.373 | 283.654 | 138.283 / 18.966 | 2.545 / 131 | 70.903 |
| E | 12.622.820 | 435.249 | 76.808 | 371 / 37 | 26 / 2 | 1.152 |
| F | 12.759.992 | 116.597 | 20.575 | 21 / 1 | 1 / 0 | 432 |
| G | 13.025.373 | 225.574 | 39.807 | 29 / 0 | 9 / 0 | 98 |
| H | 13.979.592 | 811.086 | 143.133 | 63.546 / 8.500 | 1.984 / 158 | 42.519 |

ASOS: 24.153 dòng, 78 thí nghiệm, 99 cặp so sánh, 788 dòng có phương sai trống hoặc bằng 0 ở ít nhất một nhóm.

GA4, toàn kỳ 01/11/2020–31/01/2021. Mỗi số tính bằng hai truy vấn viết độc lập và khớp nhau (`uv run --env-file .env explab ga4 check`):

| Chỉ số | Giá trị |
|---|---:|
| Event | 4.295.584 |
| Người (`user_pseudo_id`) | 270.154 |
| Ngày | 92 |
| Phiên | 360.129 |
| Đơn có `transaction_id` rõ ràng | 4.451 |
| Doanh thu các đơn đó (USD) | 307.640 |

| Bước (số phiên) | Phễu đóng | Phễu mở |
|---|---:|---:|
| `session_start` | 354.857 | 354.857 |
| `view_item` | 75.264 | 77.020 |
| `add_to_cart` | 14.892 | 15.188 |
| `begin_checkout` | 5.325 | 11.106 |
| `purchase` | 2.802 | 4.848 |

Các số trên để kiểm dữ liệu, **không dùng làm tỷ lệ phễu**: `add_to_cart` gần như không được ghi tới hết 25/11 (K19).

SHA-256: file Criteo `2716e1bf…16dc`, file ASOS (CSV) `aa0cc3f8…ce22`. Mã đầy đủ đặt trong `config.py`.

### Khôi phục 8 đoạn

File Criteo xếp thành 13 khối liên tiếp, mỗi khối chỉ gồm nhóm thử hoặc nhóm chứng. [Bài báo gốc](https://ar5iv.labs.arxiv.org/html/2111.10106) nói bộ dữ liệu ghép từ nhiều thí nghiệm, tất cả được lấy mẫu lại về cùng tỷ lệ 85%. Áp tỷ lệ này lên độ dài các khối thì chia được đúng 8 đoạn, lệch dưới 1 người mỗi đoạn. Riêng tỷ lệ 85/15 chưa đủ để xác định cách chia, vì gộp hai đoạn cạnh nhau vẫn ra đúng tỷ lệ đó. Cách chia ở đây thêm hai quy ước: mỗi đoạn gồm đúng một dải nhóm thử và một dải nhóm chứng, và điểm cắt giữa khối được làm tròn tới người gần nhất, đi từ đầu file. Vì vậy điểm cắt giữa khối có thể lệch khoảng một người. Hai bằng chứng độc lập:

- Cả 8 đoạn đều đạt đúng 85/15 dù chỉ có 3 điểm cắt được tự chọn; 5 đẳng thức còn lại khớp mà không cần chỉnh gì.
- Tại ba ranh giới nằm giữa một khối, đặc trưng đổi đột ngột. Ví dụ quanh dòng 6.555.058, trung bình `f0` của 5.000 dòng trước là 21,7 và 5.000 dòng sau là 17,0.

Đây là suy luận, không phải thông tin Criteo công bố.

### Bẫy

| # | Bẫy | Bằng chứng | Cách xử lý bắt buộc |
|---|---|---|---|
| K1 | **Tỷ lệ chia nhóm đúng nhưng hai nhóm không giống nhau** | SRM hoàn hảo (z = 0,001) vì tỷ lệ được dựng lại. Nhưng ở đoạn B, C, D, H, chênh lệch chuẩn hóa lớn nhất là 0,055–0,130, trong khi đoạn A chỉ 0,003 | SRM không thay được kiểm tra cân bằng. Kết luận nhân quả chính chỉ dùng đoạn A |
| K2 | **Nhóm chứng ở B, C, D, H trông như thiếu những người "sẽ thấy quảng cáo"** | Xem mục 7.1 | Không gọi hiệu số ở các đoạn này là hiệu quả nhân quả; chỉ dùng làm ví dụ chẩn đoán |
| K3 | So sánh "đã thấy" với "chưa thấy" quảng cáo | Đoạn A: ra +35,4 điểm % visit, trong khi CACE là 10,1. Phóng đại 3,5 lần | Báo ITT và CACE; so sánh ngây thơ chỉ để minh họa |
| K4 | So nhầm hai đại lượng khác nhau | Cùng số 35,4 đó gấp 133 lần ITT, vì ITT tính trên mọi người còn chỉ 2,6% thấy quảng cáo | So ngây thơ với CACE, không khoe con số 133 |
| K5 | File xếp theo nhóm | 5.571.799 dòng đầu đều là nhóm thử | Không đọc `n` dòng đầu làm mẫu; không coi thứ tự dòng là thời gian |
| K6 | Gộp các đoạn làm hiệu quả phình to | ITT visit gộp 1,034 điểm %, đoạn A chỉ 0,266 | Luôn báo theo đoạn trước |
| K7 | Nhìn kết quả mỗi ngày | A/A trên người dùng thật, 14 lần nhìn: 22,3% (visit) và 21,8% (chuyển đổi) báo động giả thay vì 5% | Biên tuần tự (mục 7.3) |
| K8 | Dòng trùng nhau hoàn toàn | 12.720.047 dòng khác nhau trên 13.979.592 | Không khử trùng: không có mã người dùng nên không biết là một người hay nhiều người giống nhau. Ghi vào hạn chế |
| K9 | Thẻ dataset ghi mâu thuẫn | Phần mô tả ghi "25M rows", "11 features"; file có 13,98 triệu dòng, 12 đặc trưng | Tin file, ghi SHA-256 |
| K10 | Đơn vị phân tích khác đơn vị phân nhóm | Mô phỏng: tính theo phiên khi chia theo người làm sai lầm loại I lên 19,0% (4 phiên mỗi người, tỷ lệ tăng theo số phiên) hoặc 6,3% (2 phiên, tỷ lệ gần đều); delta method 5,1% và 5,2% | Mọi chỉ số tỷ lệ dùng delta method |
| K11 | ASOS: tỷ lệ chia dự kiến không được công bố | 4 cặp không gần 50/50; trong 95 cặp còn lại, 8 cặp có p < 0,001 nếu giả định 50/50 | Chỉ nói "nghi SRM nếu thiết kế là 50/50" |
| K12 | ASOS: chỉ số tích lũy theo người | Phương sai và trung bình đổi theo thời gian; lượng thông tin chỉ tăng đều ở 12% số chuỗi | Kết quả tuần tự trên ASOS là xấp xỉ; kết luận chính lấy từ chỉ số nhị phân |
| K13 | Phần thông tin quá nhỏ ở lần nhìn đầu | Ngưỡng O'Brien–Fleming ở mốc 1/14 vượt giới hạn số thực, làm hàm tìm nghiệm hỏng (đã gặp khi thử) | Dùng `norm.sf`/`isf`, chặn trên biên ở z = 10, có test riêng |
| K14 | GA4: `traffic_source` không phải nguồn của phiên, và trong bộ mẫu này cũng không cố định theo người | [Google ghi](https://support.google.com/analytics/answer/7029846) đây là nguồn đầu tiên của người dùng, nhưng 42.260 người (15,6%) có hơn một giá trị; bỏ các giá trị đã làm mờ thì vẫn còn 20.224 người (7,5%) | Gọi là "kênh ghi ở `traffic_source`", lấy ở event đầu của phiên. Chỉ mô tả, không gán công cho kênh |
| K15 | GA4: dữ liệu đã làm mờ | [Google cảnh báo](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) có giá trị `<Other>`, NULL, chuỗi rỗng và tính nhất quán bị hạn chế. Kênh không rõ ở 119.526 phiên (33,2%); thiết bị luôn rõ | Đếm từng loại, hiện nhóm "không rõ" riêng |
| K16 | GA4: phiên cần ghép hai khóa | `ga_session_id` chỉ duy nhất trong một người. Dùng một mình thì gộp nhầm 10.584 phiên (2,9%). Không event nào thiếu khóa; 5.272 phiên (1,5%) không có `session_start` | Khóa phiên là (`user_pseudo_id`, `ga_session_id`); đếm phần thiếu |
| K17 | GA4: phễu mở và phễu đóng cho số khác nhau | Bước mua: đóng 2.802, mở 4.848 phiên. 2.000 trong 2.046 phiên chênh nhau không có `add_to_cart`, phần lớn do K19 | Báo cả hai, chọn phễu đóng có thứ tự thời gian làm chính |
| K18 | GA4: một đơn có thể bị ghi nhiều lần | Cộng mọi event mua ra 362.165 USD thay vì 307.640: 22.708 là event trùng, 31.817 là 906 event không có mã đơn rõ (có thể là đơn thật). 15 mã đơn dùng chung giữa hai người | Đếm đơn theo `transaction_id`, báo phần trùng và phần trống. Phễu đếm theo phiên nên không bị ảnh hưởng |
| K19 | GA4: `add_to_cart` gần như không được ghi từ 01 đến 25/11/2020 | 18 ngày bằng 0; phễu đóng của đoạn này chỉ có 95 phiên mua trong khi 1.223 phiên có event mua. Từ 26/11 ngày nào cũng có. Nguyên nhân chưa rõ | Phân tích phễu trên 26/11/2020–31/01/2021, luôn kèm số cả kỳ để đối chiếu (xem §5) |

## 5. Định nghĩa

| Khái niệm | Định nghĩa |
|---|---|
| Nhóm thử T, nhóm chứng C | `treatment` bằng 1, 0 |
| Đã thấy E, chưa thấy U | Trong nhóm thử: `exposure` bằng 1, 0. Biến này xảy ra **sau** khi chia nhóm |
| ITT | Trung bình T trừ trung bình C, bất kể có thấy quảng cáo hay không |
| CACE | ITT chia tỷ lệ đã thấy trong nhóm thử |
| So sánh ngây thơ | Trung bình người đã thấy trừ trung bình mọi người chưa thấy, kể cả nhóm chứng |
| Mức tăng tương đối | ITT chia trung bình nhóm chứng |
| SMD | Hiệu trung bình chia căn của trung bình hai phương sai nhóm |
| MDE | Mức thay đổi nhỏ nhất muốn phát hiện, do người dùng chọn vì lý do kinh doanh |
| Phiên GA4 | (`user_pseudo_id`, `ga_session_id`) |
| Phễu GA4 | `session_start` → `view_item` → `add_to_cart` → `begin_checkout` → `purchase`, đúng thứ tự thời gian trong một phiên |

**Quy ước đếm phễu GA4:**

- Hai event cùng dấu thời gian được tính là đúng thứ tự (so sánh "lớn hơn hoặc bằng").
- Mỗi bước của phễu đóng lấy event sớm nhất không trước bước liền trước, nên chuỗi "thêm giỏ, xem hàng, thêm giỏ" vẫn đạt bước thêm giỏ.
- Phiên không có `session_start` không vào phễu đóng, nhưng vẫn được đếm trong phễu mở. Phễu mở là số phiên có event đó, không xét bước trước.
- Phiên qua nửa đêm không bị tách. Ngày, thiết bị và kênh ghi ở `traffic_source` của phiên lấy ở event đầu tiên. Kênh là `source / medium`.
- "Không rõ" gồm NULL, chuỗi rỗng, `<Other>`, `(not set)` và `(data deleted)`. Các loại này gộp thành một nhóm khi báo cáo và được đếm riêng khi kiểm tra dữ liệu. Kênh là "không rõ" khi `source` hoặc `medium` không rõ.
- Đơn hàng cần `transaction_id` rõ ràng. Doanh thu của một đơn tính một lần, lấy ở event sớm nhất. Event mua hàng không có mã được báo riêng.
- **Kỳ phân tích chính: 26/11/2020–31/01/2021 (67 ngày)**, theo ngày bắt đầu phiên. Quy tắc: ngày đầu tiên mà từ đó trở đi, ngày nào số event `add_to_cart` cũng đạt ít nhất 5% số event `view_item`. Quy tắc đặt sau khi xem số event theo ngày, trước khi tính tỷ lệ phễu theo thiết bị hay kênh. Kỳ này có Black Friday và Giáng sinh nên tỷ lệ không đại diện cho cả năm.
- "Phiên có mua" trong `ga4_user_ratio` là phiên có event `purchase`, không đòi đi hết phễu đóng.

Mặc định: kiểm định hai phía, α = 0,05, power 80%. SRM dùng ngưỡng p < 0,001 vì kiểm tra lặp lại nhiều lần.

### Luật kết luận của web

Xét theo thứ tự, dừng ở điều kiện đúng đầu tiên. Khoảng tin cậy dùng biên tuần tự nếu người dùng nói đã nhìn nhiều lần.

1. SRM p < 0,001 → **Không dùng kết quả**, đi tìm lỗi phân nhóm.
2. Cận trên của khoảng tin cậy < 0 → **Không tung**: đang gây hại.
3. Cận dưới > 0 → **Tung được**. Nếu cận dưới còn nhỏ hơn MDE thì ghi thêm "có thể nhỏ hơn mức bạn cần".
4. Cận trên < MDE → **Không tung**: nếu có lợi thì cũng nhỏ hơn mức cần.
5. Còn lại → **Chưa đủ bằng chứng**, kèm số người còn thiếu.

## 6. Mô hình dữ liệu

| Bảng | Mỗi dòng là | Nơi lưu |
|---|---|---|
| `criteo.parquet` | 1 người dùng, thêm `rn` (số dòng gốc) và `segment` | `data/interim/`, khoảng 200 MB |
| `criteo_moments.parquet` | đoạn × T/C × E/U: số lượng, tổng, tích chéo 12 đặc trưng và 2 kết quả | `data/interim/` |
| `asos.parquet` | thí nghiệm × biến thể × chỉ số × mốc thời gian | `data/interim/` |
| `ga4_funnel` | ngày × thiết bị × kênh thu hút lần đầu × bước | `data/published/` |
| `ga4_user_ratio` | phân phối (số phiên, số phiên có mua) × số người | `data/published/` |

`criteo_moments` là ý chính về hiệu năng: mọi ước lượng của Criteo (ITT, cân bằng, hồi quy) tính được từ tổng và tích chéo, nên chỉ quét 14 triệu dòng một lần. `ga4_user_ratio` đủ để tính delta method mà không cần dữ liệu từng người.

## 7. Lõi khó

Mỗi phương pháp có ba phần: công thức, vì sao đúng, cách kiểm chứng. `docs/METHODS.md` viết đầy đủ; dưới đây là bản rút gọn.

### 7.1 Thí nghiệm có đáng tin không

**SRM.** Kiểm định khi bình phương giữa số người thực tế và số người theo thiết kế.

**Cân bằng.** Với vector chênh lệch trung bình $d$ của 12 đặc trưng và ma trận hiệp phương sai $V = S_T/n_T + S_C/n_C$, thống kê $d^\top V^{-1} d$ xấp xỉ $\chi^2_{12}$ nếu phân nhóm ngẫu nhiên. Với hàng triệu người, sai lệch rất nhỏ cũng có p nhỏ, nên luôn đọc kèm SMD và một phép chia nhóm giả làm đối chứng.

**Nhóm chứng có thiếu người không.** Trong một thí nghiệm đúng, nhóm chứng chứa cả những người *sẽ* thấy quảng cáo nếu được vào nhóm thử. Vì vậy C phải giống T = U ∪ E, và **không** giống riêng U. Với đặc trưng $j$, trọng số của nhóm E làm hai bên cân bằng là

$$\lambda_j = \frac{n_U(\bar x_{C,j} - \bar x_{U,j})}{n_E(\bar x_{E,j} - \bar x_{C,j})}$$

Thí nghiệm đúng cho $\lambda = 1$. Nhóm chứng thiếu hẳn những người đó cho $\lambda = 0$. Đặc trưng có $\bar x_E \approx \bar x_C$ thì không cho thông tin về $\lambda$. Bản chính thức không lấy trung bình các $\lambda_j$ mà tìm một $\lambda$ chung khớp cả 12 đặc trưng, có tính tương quan giữa chúng, và báo khoảng tin cậy vẫn đúng khi ít người thấy quảng cáo (công thức ở mục 3 của `docs/METHODS.md`). Phép kiểm “mọi đặc trưng cùng một $\lambda$” được báo kèm nhưng không tham gia chẩn đoán, vì có thể rất yếu. Chẩn đoán dùng khoảng 99%.

Kết quả đo (cột U–C tính theo đơn vị SMD):

| Đoạn | SMD lớn nhất T–C | U–C ở `f3`: kỳ vọng nếu đúng | U–C ở `f3`: thực tế | Visit của U và C | Kết luận |
|---|---:|---:|---:|---|---|
| A | 0,003 | 0,078 | 0,075 | 1,57% và 2,24% | λ = 0,962, khoảng 99% [0,925; 0,998]: gần 1 nhưng không chứa 1, không đạt tiêu chí ở §9 |
| B | 0,055 | 0,060 | 0,001 | 5,16% và 5,08% | λ gần 0 |
| C | 0,130 | 0,150 | 0,007 | 6,00% và 5,98% | λ gần 0 (0,036), nhưng khoảng 99% không chứa 0 |
| D | 0,085 | 0,091 | −0,001 | 6,67% và 6,69% | λ gần 0 |
| H | 0,087 | 0,097 | 0,006 | 6,00% và 5,94% | λ gần 0 |
| E, F, G | ≤ 0,014 | ≤ 0,008 | trong sai số | gần 0% | Quá ít người thấy quảng cáo để phân biệt |

Hệ quả: khi $\lambda = 0$ thì ITT = tỷ lệ thấy × (E − C), tức CACE tự động bằng so sánh ngây thơ. Dữ liệu khớp: ở C, với visit, CACE là 35,1 điểm % và ngây thơ là 34,8 điểm %. Nhìn thì tưởng so sánh ngây thơ đúng, thật ra cả hai cùng sai.

**Mức chắc chắn.** Số đo là chắc. Nguyên nhân là giả thuyết: có thể do cách ghi nhận hoặc cách lấy mẫu khi công bố. Giả thuyết khác, là lấy mẫu theo nhãn `visit` với cùng một tỷ lệ ở hai nhóm, đã thử và không giải thích được: không trọng số nào cân bằng được `f3` ở B, C, D, H. Riêng đoạn A thì giả thuyết này giải thích được: tính người không visit 1,5 lần thì λ = 1,001 (`reports/trustworthiness.md`). Trọng số đó chọn sau khi xem số nên chỉ là giả thuyết, nhưng độ nhạy của hiệu quả đoạn A phải xét cả trường hợp này. [Bài báo gốc](https://ar5iv.labs.arxiv.org/html/2111.10106) báo cáo kiểm tra tính ngẫu nhiên không bác bỏ (p = 0,137), và [một bài năm 2026](https://arxiv.org/html/2604.06123) dựa vào AUC 0,509 để kết luận gần ngẫu nhiên. AUC trên toàn bộ dữ liệu dễ bỏ sót vấn đề này vì chỉ 3,6% nhóm thử thấy quảng cáo. Không viết "lần đầu phát hiện"; viết "chưa tìm thấy tài liệu nào nhắc tới".

**Kiểm chứng:** mô phỏng bốn trường hợp (đúng; thiếu người ở nhóm chứng; lấy mẫu theo nhãn; tỷ lệ thấy quá nhỏ) và đo tỷ lệ chẩn đoán đúng.

### 7.2 Hiệu quả thật là bao nhiêu

**ITT** không lệch nhờ phân nhóm ngẫu nhiên. **CACE** dùng phân nhóm làm biến công cụ:

$$\text{CACE} = \frac{\bar Y_T - \bar Y_C}{\bar E_T - \bar E_C}$$

Ba giả định: phân nhóm ngẫu nhiên; việc *được chọn* chỉ ảnh hưởng kết quả thông qua *được thấy*; nhóm chứng không thấy quảng cáo (đo: 0 trường hợp). Khoảng tin cậy dùng delta method, vì mẫu số cũng là ước lượng.

Kết quả đo ở đoạn A, 6.555.058 người:

| | Visit | Chuyển đổi |
|---|---:|---:|
| Nhóm chứng | 2,236% | 0,345% |
| ITT (điểm %), khoảng 95% | 0,266 [0,234; 0,298] | 0,131 [0,118; 0,144] |
| Tăng tương đối | 11,9% | 38,1% |
| CACE (điểm %), khoảng 95% | 10,1 [8,9; 11,3] | 4,99 [4,50; 5,47] |
| So sánh ngây thơ (điểm %) | 35,4 | 10,98 |
| Ngây thơ gấp CACE | **3,5 lần** | **2,2 lần** |

Lý do phóng đại: người thấy quảng cáo vốn đã hay vào trang. Không có quảng cáo thì họ vẫn có tỷ lệ visit ước tính 27%, gấp 12 lần nhóm chứng. Khoảng của CACE đã tính cả sai số mẫu số. Vì đoạn A không đạt tiêu chí λ, các số này luôn đi kèm độ nhạy (`reports/results/notes_effects.md`): ITT visit 0,136 đến 0,266, ITT chuyển đổi 0,067 đến 0,131; ở mọi kịch bản đã thử, dấu vẫn dương và so sánh ngây thơ vẫn gấp CACE nhiều lần (visit 3,5 đến 4,4; chuyển đổi 2,2 đến 2,4).

**Giảm phương sai.** So ba cách trên đoạn A: không hiệu chỉnh; CUPED với một biến; hồi quy đầy đủ có tương tác theo Lin (2013), trong đó hồi quy riêng từng nhóm rồi dự đoán tại trung bình chung. Thử nhanh: hồi quy giảm phương sai 28% với visit và 15% với chuyển đổi, ước lượng gần như không đổi (0,266 → 0,263). Trên dữ liệu gộp, cùng phép hiệu chỉnh làm ITT visit giảm 25% (1,034 → 0,773): hiệu chỉnh mà ước lượng nhảy mạnh là dấu hiệu nhóm không cân bằng.

**Chỉ số tỷ lệ.** Với $R = \sum X_i / \sum S_i$ khi chia nhóm theo người:

$$\widehat{\mathrm{Var}}(R) = \frac{1}{n\ \bar S^2}\ \widehat{\mathrm{Var}}(X_i - R\ S_i)$$

Kiểm chứng bằng mô phỏng trước; khi có GA4 thì chia người dùng thật thành hai nhóm giả nhiều lần để đo lại sai lầm loại I.

### 7.3 Nhìn kết quả sớm mà không tự lừa mình

Thống kê tích lũy qua $K$ lần nhìn giống một chuyển động Brown. Nhìn nhiều lần với cùng ngưỡng 1,96 là cho mình nhiều cơ hội báo động giả.

Phương pháp chính: **alpha spending của Lan–DeMets, dạng O'Brien–Fleming**. Tại phần thông tin $t$, tổng sai lầm được phép dùng là

$$\alpha(t) = 4\left[1 - \Phi\left(\frac{z_{\alpha/4}}{\sqrt t}\right)\right]$$

Biên $c_k$ tìm lần lượt sao cho xác suất vượt biên lần đầu ở lần nhìn $k$ đúng bằng $\alpha(t_k) - \alpha(t_{k-1})$. Mật độ của phần chưa dừng được cập nhật bằng tích phân số đệ quy. Khoảng tin cậy sau khi nhìn nhiều lần dùng $\hat\delta \pm c_k \cdot SE$.

So sánh đã thử, mô phỏng 200.000 lượt, 14 lần nhìn đều nhau:

| Cách làm | Sai lầm loại I | Power | Cỡ mẫu trung bình khi có hiệu quả |
|---|---:|---:|---:|
| Chỉ nhìn một lần ở cuối | 5,1% | 79,9% | 100% |
| Nhìn mỗi ngày, ngưỡng 1,96 | **22,1%** | không so được | không so được |
| Alpha spending, O'Brien–Fleming | 5,0% | 78,2% | 76% |
| Alpha spending, Pocock | 5,0% | 69,6% | 69% |
| mSPRT | 1,0% | 48,3% | 83% |

Bảng này là mô phỏng khám phá lúc thiết kế và không có file nguồn trong repo. Kiểm toán số (`reports/number_audit.md`) tính lại bằng tích phân số và 1.000.000 lượt mô phỏng: sai lầm loại I và power chênh tối đa khoảng 0,14 điểm % so với tích phân số, cỡ mẫu trung bình của Pocock là 68% thay vì 69%. Tham số trộn của mSPRT không được ghi; lần tính lại dùng phương sai trộn bằng bình phương hiệu quả thiết kế.

Chọn O'Brien–Fleming: gần như không mất power mà dừng sớm hơn. Cái giá là phải định trước cỡ mẫu tối đa. mSPRT không cần định trước nhưng yếu hơn nhiều trong tình huống này; giữ nó trong mô phỏng để so, không đưa vào công cụ kết luận.

Bằng chứng trên dữ liệu thật:

- **Criteo, A/A:** xáo ngẫu nhiên 983.259 người nhóm chứng đoạn A thành hai nhóm giả và 14 "ngày" giả, 20.000 lượt. Nhìn mỗi ngày báo động giả 22,3% ± 0,6 (visit) và 21,8% ± 0,6 (chuyển đổi), lý thuyết 22,0%; chỉ nhìn cuối là 4,9% và 4,8%; biên O'Brien–Fleming 5,1% và 4,8%.
- **ASOS, chỉ số nhị phân, 99 cặp:** 46 cặp từng có ý nghĩa ở ít nhất một mốc, 26 cặp có ý nghĩa ở mốc cuối; 20 cặp "thắng" giữa chừng rồi mất. Với biên O'Brien–Fleming là 27 cặp. Không biết đáp án thật nên không gọi 20 cặp đó là báo động giả. Một trong 20 cặp chỉ vượt ngưỡng ở mốc mà số người không tăng; bỏ các mốc như vậy thì còn 45 và 19.

Biên với 5 lần nhìn đều nhau tính được là 4,877; 3,357; 2,680; 2,290; 2,031. Phải đối chiếu với một nguồn đã công bố (ví dụ tài liệu gói R `ldbounds` hoặc `gsDesign`) trước khi dùng.

### 7.4 Cỡ mẫu

$$n_C = \frac{(z_{1-\alpha/2} + z_{1-\beta})^2}{\delta^2}\left[p_C(1-p_C) + \frac{p_T(1-p_T)}{k}\right], \quad n_T = k\ n_C$$

Ví dụ đã tính: nền 2,236%, muốn thấy tăng tương đối 10%, chia 50/50 cần 71.981 người mỗi nhóm; muốn thấy 5% cần 281.239 (luôn làm tròn lên). Chia 85/15 tốn tổng số người gấp 1,9 lần chia đều. Thời gian = số người cần / số người đủ điều kiện mỗi ngày, làm tròn lên tuần tròn.

## 8. Phân tích

**A. Thí nghiệm có đáng tin không (Criteo)**
- A1. Khôi phục đoạn, SRM và cân bằng từng đoạn, kèm phép chia giả.
- A2. λ theo đoạn có khoảng tin cậy; đối chiếu các giả thuyết.

**B. Hiệu quả và các cách tính sai (Criteo, đoạn A)**
- B1. Ngây thơ, ITT, CACE; vì sao lệch.
- B2. Ba cách giảm phương sai; quy đổi thành số người tiết kiệm được.
- B3. Kết luận đổi thế nào nếu gộp cả 8 đoạn.

**C. Nhìn trộm**
- C1. A/A trên người dùng thật với 7, 14, 28 lần nhìn.
- C2. 99 cặp so sánh của ASOS.

**D. Phễu (GA4)**
- D1. Tỷ lệ qua từng bước, phễu mở và đóng, kèm khoảng tin cậy tính theo người.
- D2. Theo thiết bị và kênh ghi ở `traffic_source`. Phân biệt "nhóm này tệ hơn" với "nhóm này đông hơn".
- D3. Tỷ lệ nền, phương sai và số người mỗi ngày để đưa vào bản thiết kế thí nghiệm.
- D4. A/A trên người dùng thật để kiểm tra delta method.

## 9. Ngưỡng chất lượng

| Hạng mục | Ngưỡng |
|---|---|
| Khớp statsmodels/scipy với phần trùng chức năng | Sai lệch tương đối < 1e-8 |
| Khoảng tin cậy 95% trong mô phỏng, 20.000 lượt | Phủ 94,5–95,5% |
| Sai lầm loại I của biên tuần tự, 200.000 lượt | 4,85–5,15% |
| Biên tuần tự so với nguồn công bố | Lệch < 0,002 |
| Chẩn đoán λ trên bốn trường hợp mô phỏng | Đúng ≥ 95% lượt khi tỷ lệ thấy ≥ 2% và mỗi nhóm ≥ 200.000 người; trả "không phân biệt được" khi quá nhỏ |
| Đoạn được dùng cho kết luận nhân quả | SMD lớn nhất < 0,01 và khoảng tin cậy của λ chứa 1, không chứa 0 |

Không đạt thì công bố số thật và giải thích, không nới ngưỡng.

**Đoạn A không đạt hàng cuối, sát mép:** SMD lớn nhất là 0,003 nhưng λ = 0,962, khoảng tin cậy 99% [0,925; 0,998], không chứa 1. Ngưỡng giữ nguyên. Hiệu quả của đoạn A vẫn được báo, nhưng ở mọi nơi phải ghi rõ là đoạn này không đạt tiêu chí λ và kèm khoảng độ nhạy: tính lại ITT, CACE và mức phóng đại với giả định nhóm chứng thiếu người đúng bằng mức mà λ cho phép (từ λ = 1 xuống tới cận dưới của khoảng 99%).

**Chẩn đoán λ không đạt ở 2 trong 12 trường hợp kiểm chứng** (`reports/validation.md`). Lấy mẫu theo nhãn, bộ sinh viết riêng, tỷ lệ thấy 2%: đúng 67%, phần còn lại trả "phù hợp". Mẫu 20.000 người: trả "không phân biệt được" 77,5%. Vì vậy "phù hợp với phân nhóm ngẫu nhiên" chỉ có nghĩa là chưa thấy dấu hiệu lệch, không phải bằng chứng là không lệch, và luôn phải kèm khoảng tin cậy.

## 10. Web

| Trang | Người dùng làm được gì |
|---|---|
| 1. Kết luận thí nghiệm | Dán số người và số chuyển đổi hai nhóm, nhận kết luận theo mục 5 |
| 2. Cần bao nhiêu người | Nhập tỷ lệ nền, MDE, số người mỗi ngày; nhận cỡ mẫu, số tuần, đường cong MDE theo thời gian |
| 3. Nhìn trộm | Chọn số lần nhìn, xem báo động giả tăng; so với biên tuần tự |
| 4. Thí nghiệm thật | Ngây thơ, ITT, CACE; và vì sao 4 đoạn không dùng được |
| 5. Phễu | Chọn thiết bị, kênh; xem bước rơi lớn nhất; bấm để mang tỷ lệ nền sang trang 2 |
| 6. Phương pháp và giới hạn | Công thức, bảng kiểm chứng, nguồn, hạn chế |

- Trang 1 mở sẵn với một ví dụ đã điền, để người lạ thấy kết quả ngay. Ví dụ ghi rõ là số giả định.
- Chưa có dữ liệu GA4 thì trang 5 nói rõ là chưa có; năm trang kia vẫn chạy.
- Đầu vào nằm trong URL để chia sẻ được. Nhập sai thì báo lỗi dễ hiểu, không hiện traceback.
- Mỗi kết luận có một câu tiếng Việt thường và phần "xem cách tính".
- Dùng tốt ở 375 px, điều khiển được bằng bàn phím, tương phản đạt WCAG AA.
- Trang mở dưới 3 giây khi app đang thức; bộ nhớ dưới 500 MB. Mô phỏng trên web chạy dưới 2 giây.

## 11. Kiểm thử và CI

- Độ phủ `src/explab` từ 85%; `stats/` và `decision.py` từ 95%.
- Test đối chiếu với statsmodels, scipy; test tính chất (đổi chỗ hai nhóm thì đổi dấu; nhân đôi mẫu thì sai số giảm đúng); test mô phỏng có seed cố định.
- Test mô phỏng dài chạy riêng bằng nhãn `slow`, CI chạy bản rút gọn.
- Fixture tự tạo mô phỏng cấu trúc Criteo (khối xếp theo nhóm, 3 đoạn, 1 đoạn hỏng), ASOS và GA4.
- SQL GA4 được kiểm tra bằng fixture nạp qua `unnest` trong chính BigQuery khi đã đăng nhập; phần tính sau khi trích chạy được không cần mạng.
- Streamlit `AppTest` cho mọi trang.
- CI gồm ruff, pytest và kiểm tra `data/` không có dữ liệu gốc. CI không tải dữ liệu thật và không cần secret. Test bị bỏ qua thì CI báo lỗi, trừ nhóm cần đám mây.

## 12. Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Kết luận K2 bị hiểu là cáo buộc Criteo | Cao | Viết "số đo cho thấy", nêu là giả thuyết, nêu dữ liệu đã được lấy mẫu lại |
| 8 đoạn là suy luận | Trung bình | Hai bằng chứng độc lập ở mục 4; kết luận A/B vẫn báo cả số gộp |
| Không đăng nhập được BigQuery | Trung bình | Bản tối thiểu không cần nó. Phương án dự phòng: chạy SQL ngay trên trang BigQuery và tải CSV tổng hợp |
| Vượt hạn mức quét miễn phí | Thấp | Luôn `dry-run` trước; `maximum_bytes_billed` ở mọi truy vấn, mặc định 5 GB |
| Dữ liệu GA4 đã làm mờ, cũ (2020–2021) | Trung bình | Không suy rộng ra thị trường Việt Nam; trình bày như bài mẫu về phương pháp |
| Giấy phép GA4 chưa rõ | Trung bình | Chỉ công bố số tổng hợp, ghi nguồn |
| Người đọc hiểu nhầm phi thương mại | Thấp | Ghi điều kiện của Criteo trên web và README |
| Hết RAM | Trung bình | DuckDB giới hạn 1 GB, 3 luồng; tính qua `criteo_moments` |

## 13. Tiêu chí hoàn thành

**Bản tối thiểu demo được** (không cần BigQuery):
- [x] `explab all` chạy xong và đạt mọi số kiểm soát Criteo, ASOS.
- [x] Trang 1, 2, 3, 4, 6 dùng được.
- [x] Mọi ngưỡng mục 9 đã được đo; hàng nào không đạt thì công bố số thật và lý do (104/110 phép kiểm đạt, xem `reports/validation.md`).

**Bản đầy đủ:**
- [x] Từ bản clone mới, `uv sync` rồi `uv run explab all` ra cùng số.
- [x] CI xanh, độ phủ đạt mục 11.
- [x] Phễu GA4 có số kiểm soát, trang 5 dùng được, có bản thiết kế thí nghiệm cho bước rơi lớn nhất sau khi người dùng đã xem sản phẩm (xem sản phẩm → thêm giỏ). Bước vào trang → xem sản phẩm mất nhiều phiên hơn, được báo kèm nhưng không chọn vì giả định nhiều lượt ghé không định mua.
- [x] Mọi số công bố khớp trong `reports/number_audit.md`, trừ 24 ô khoảng tin cậy theo phiên của `d_baseline.csv` (coi các phiên là độc lập nên hơi hẹp; đã ghi rõ, web không hiển thị). Phần chưa kiểm độc lập nêu trong báo cáo.
- [x] Báo cáo tối đa 2 trang, 3–5 khuyến nghị.
- [ ] README hai ngôn ngữ, bản phát hành v1.0, web mở được bằng link công khai trên máy tính và điện thoại.
- [x] Không có dữ liệu gốc, mã người dùng hay thông tin đăng nhập trong repo.
- [ ] Chủ dự án giải thích được các quyết định và công thức khi được hỏi, và có video 2–3 phút.
