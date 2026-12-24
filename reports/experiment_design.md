# Thiết kế thí nghiệm: tăng tỷ lệ thêm vào giỏ từ trang sản phẩm

**Chưa chạy.** Giả định một cửa hàng có lưu lượng như bộ mẫu GA4 đã làm mờ của Google (26/11/2020–31/01/2021). Chia đôi người xem sản phẩm trong 4 tuần, thêm 2 tuần theo dõi mua: đủ để phát hiện tỷ lệ thêm giỏ tăng 10% (khoảng 2 điểm phần trăm), **không đủ** cho mức tăng 5% trong thời gian hợp lý, cũng không đủ để bảo đảm lượng mua không giảm nhẹ.

## 1. Vấn đề và thay đổi

Sau khi xem sản phẩm, bước thêm vào giỏ mất nhiều **phiên** (lượt ghé) nhất. Tháng 1, 19,6% phiên xem sản phẩm có thêm giỏ. Dữ liệu **không cho biết vì sao**.

- **Giả thuyết của người thiết kế:** một số người không thêm giỏ vì không thấy ngay nút, giá, kích cỡ và tình trạng còn hàng.
- **Thay đổi:** đưa bốn thứ đó lên màn hình đầu tiên của trang sản phẩm, trên mọi thiết bị; không đổi giá. Trước khi dựng, quan sát vài người dùng thật; nếu họ vướng chỗ khác thì sửa chỗ đó, giữ nguyên khung này.

## 2. Phân nhóm và chỉ số

- **Đơn vị phân nhóm:** người (mã trình duyệt), chia 50/50 ở lần đầu xem sản phẩm, giữ nhóm đến hết theo dõi.
- **Chỉ số chính:** phần trăm phiên xem sản phẩm có thêm giỏ sau đó, trong cùng phiên.
- **Sai số:** dùng **delta method** (cách tính cho tỷ lệ theo phiên khi chia theo người). Trên hai nhóm giống nhau chia từ người thật, nó báo động giả 5,2% (mong muốn 5%); coi các phiên độc lập thì 8,6%.

**Vì sao theo phiên:** tỷ lệ người từng thêm giỏ (26,7%) phụ thuộc cửa sổ 67 ngày, và số đã trích không cho tính nền 4 tuần; tỷ lệ theo phiên thì không phụ thuộc và có nền tháng 1. Đổi lại, người ghé nhiều nặng ký hơn, và tỷ lệ có thể đổi chỉ vì người ta quay lại nhiều hay ít hơn, nên vẫn báo kèm tỷ lệ theo người.

## 3. Chỉ số bảo vệ

Là những thứ không được xấu đi; đọc một lần ở cuối.

| Chỉ số | Nền tháng 1 | Mức giảm thấy được 8 trên 10 lần | Khả năng phát hiện mức giảm 10% |
|---|---:|---:|---:|
| Người có mua trong 14 ngày | 3,0% | 23% của nền | 21% |
| Phiên xem sản phẩm đi tới bắt đầu thanh toán | 6,7% | 16% của nền | 41% |

**Chúng không chặn được mức giảm nhỏ:** "không thấy hại" không có nghĩa là không hại. Nền 3,0% chỉ đếm mua trong một phiên đi đủ bước (25,3% phiên có mua nằm ngoài); khi chạy, đếm mọi lượt mua.

## 4. Mức muốn phát hiện, cỡ mẫu, thời gian

**MDE** (mức tăng nhỏ nhất muốn phát hiện): 10% của nền, tức **1,96 điểm phần trăm**, khoảng 100 phiên thêm giỏ mỗi tuần trên toàn lưu lượng. Chọn chủ yếu vì lưu lượng, không từ bài toán lợi nhuận; chủ sản phẩm cần chấp nhận là có thể bỏ lỡ mức tăng nhỏ hơn.

**Kế hoạch theo tháng 1:** nền thấp nhất trong ba kỳ nên cần nhiều mẫu nhất, gần cuối dữ liệu nhất, không có mùa lễ. Theo tuần, nền đi từ 35,4% xuống 17,0%.

| Nền lấy từ | Phiên có thêm giỏ | Phiên cần | Số tuần | Công suất với 20.323 phiên |
|---|---:|---:|---:|---:|
| 26/11–31/12 | 31,1% | 9.342 | 2 | 99% |
| Cả 67 ngày | 26,3% | 11.850 | 3 | 96% |
| **Tháng 1 (kế hoạch)** | **19,6%** | **17.476** | **4** | **86%** |
| Tuần thấp nhất | 17,0% | 20.850 | 5 | 79% |

**Công suất** là khả năng phát hiện khi mức tăng thật đúng 10%. "Phiên cần" (hai nhóm, công suất 80%, ngưỡng 5%) đã nhân 1,28 vì phiên của cùng một người giống nhau, và thêm 2% cho việc xem sớm.

**Chốt tối đa 20.323 phiên** (4 tuần tháng 1, khoảng 16.422 người). **Lịch 7 tuần:** 1 tuần **A/A** (hai nhóm cùng thấy trang cũ, để kiểm phân nhóm, việc ghi thêm giỏ và đo lại nền; nền khác nhiều thì tính lại cỡ mẫu trước khi bắt đầu), 4 tuần thí nghiệm, 2 tuần chờ mua.

## 5. Lịch xem và biên dừng

Xem nhiều lần với ngưỡng thường làm báo động giả tăng (thử trên dữ liệu Criteo, một nguồn khác: xem 14 lần thành 22,3%). Dùng biên **O'Brien-Fleming**, khắt khe lúc đầu rồi nới dần. z là chênh lệch chia sai số của nó.

| Xem vào cuối tuần | 2 | 3 | 4 |
|---|---:|---:|---:|
| Phiên dự kiến | 10.162 | 15.243 | 20.323 |
| Vượt biên khi z (không kể dấu) từ | 2,96 | 2,36 | 2,01 |

Tuần 1 không xem hiệu quả. Số phiên thật khác dự kiến thì tính lại biên theo tỷ lệ trên 20.323 (quá thì tính là 1). Hết tuần 4 còn thiếu thì chạy thêm trọn tuần, tối đa 6; lần cuối luôn tính tỷ lệ là 1.

## 6. Kiểm tra phân nhóm

**SRM** kiểm số người hai nhóm có đúng 50/50 không, chạy mỗi tuần. Báo lỗi khi p < 0,001 (chia đúng thì chỉ 1 trong 1.000 lần lệch đến vậy): với 4.106 người, khi một nhóm từ 2.159 (52,6%); với 16.422 người, từ 8.422 (51,3%). Đúng tỷ lệ chưa chứng minh hai nhóm giống nhau, nên so thêm thiết bị, kênh và tỷ lệ người đã ghé trước thí nghiệm.

## 7. Luật quyết định, viết trước

**Khoảng** (vùng giá trị còn hợp với dữ liệu) là chênh lệch (mới trừ cũ) cộng trừ biên nhân sai số. Xét theo thứ tự, dừng ở điều đúng đầu tiên; lần xem sớm chỉ áp luật 1, 2 và 5.

1. SRM báo lỗi hoặc ghi thêm giỏ hỏng: **bỏ kết quả**, sửa rồi chạy lại.
2. Cả khoảng dưới 0: **dừng, không tung**.
3. Một chỉ số bảo vệ có khoảng tin cậy 95% nằm hẳn dưới 0: **không tung**.
4. Tỷ lệ người xem sản phẩm từ 2 phiên trở lên khác nhau (p < 0,001) **và** tỷ lệ theo phiên, theo người ngược chiều: **chưa đủ bằng chứng**.
5. Cả khoảng trên 0: **tung**. Cận dưới nhỏ hơn 1,96 điểm thì ghi "có thể nhỏ hơn mức cần". Thắng sớm thì chốt chỉ số chính, nhưng vẫn chạy đủ 4 tuần, chờ mua và qua luật 3 rồi mới tung.
6. Ở lần cuối, cận trên dưới 1,96 điểm: **không tung**.
7. Còn lại: **chưa đủ bằng chứng**. Không kéo dài để vớt; muốn biết thêm thì thiết kế thí nghiệm mới.

## 8. Khi lưu lượng không đủ (theo nền tháng 1)

- **Thêm giỏ tăng 5%:** 14 tuần. Không nên: dài hơn 67 ngày dữ liệu, mã trình duyệt dễ mất. Mức 7,5% cần 7 tuần.
- **Mua hàng làm chỉ số chính:** tăng 10% cần 28 tuần, tăng 5% cần 104 tuần. Không khả thi.
- **Chạy vào mùa đông khách:** thấy mức tăng 10% sau 2 tuần, nhưng hiệu quả có thể không giữ sau mùa.

## 9. Rủi ro

- **Thêm giỏ không phải mua:** giỏ có thể tăng mà doanh thu không tăng.
- **Ghi dữ liệu:** đổi bố cục có thể làm hỏng việc ghi nút (bộ mẫu có 18 ngày trong 01–25/11/2020 không phiên nào đi tới thêm giỏ).
- **Mới lạ** (hiệu quả đầu kỳ có thể không giữ) và **một người nhiều trình duyệt** (thấy cả hai bản, làm chênh lệch nhỏ đi).
- **Xấp xỉ:** hệ số 1,28 đo trên 67 ngày và được dùng tạm cho cả dòng thanh toán ở mục 3; biên dừng chưa được mô phỏng cho người quay lại nhiều lần.

*Số lấy từ `reports/results/`; phần riêng của bản này: `uv run python analysis/d_plan.py`.*
