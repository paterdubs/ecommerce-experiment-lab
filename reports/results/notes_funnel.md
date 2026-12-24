# Phễu mua hàng GA4: mất nhiều ở đâu, và có thử được không

## Tiêu chí chọn bước (viết trước phần kết quả)

> Trong các bước mà người dùng đã xem sản phẩm (view_item → add_to_cart → begin_checkout → purchase), chọn bước mất nhiều PHIÊN nhất ở kỳ chính theo phễu đóng. Bước session_start → view_item mất nhiều nhất về tuyệt đối: báo kèm, nêu rõ lý do không chọn (nhiều lượt ghé không có ý định mua). Thời gian cần để thử được báo riêng, không dùng để đổi bước. Nói thật: tiêu chí ghi sau khi đã thấy số tổng từng bước của cả kỳ chính.

Từ dùng trong bài:

- **Phiên:** một lượt ghé trang. Một người có thể có nhiều phiên.
- **Phễu đóng:** phiên phải đi đủ các bước trước, đúng thứ tự. **Phễu mở:** chỉ hỏi phiên có hành động đó hay không.
- **Kỳ chính:** 26/11/2020–31/01/2021 (67 ngày). Kỳ này có Black Friday và Giáng sinh, nên **không đại diện cho cả năm**.
- **Khoảng [a; b]:** khoảng tin cậy 95%, tức vùng giá trị phù hợp với dữ liệu. Khoảng được tính theo người, vì một người có nhiều phiên.
- **n:** số người đứng sau một tỷ lệ, trừ khi ghi là số phiên.

Đây là số mô tả từ bộ dữ liệu mẫu GA4 đã làm mờ. **Không có con số nào ở đây là hiệu quả nhân quả.**

## Kết luận

1. **Bước được chọn: xem sản phẩm → thêm vào giỏ.** Trong kỳ chính có 54.315 phiên tới bước xem, chỉ 26,3% [25,9; 26,7] thêm giỏ (n = 44.217 người). Mất 40.025 phiên. Hai bước sau mất 9.201 và 2.382 phiên.
2. **Đây không phải bước mất nhiều nhất toàn phễu.** Vào trang → xem sản phẩm mất 213.043 phiên, bằng 80,5% tổng số phiên mất. Không chọn vì nhiều lượt ghé không có ý định mua. Đó là một giả định, dữ liệu không đo được ý định.
3. **Thử được hay không tuỳ chỉ số chính.** Với "người xem sản phẩm có thêm giỏ", muốn thấy tăng 10% tương đối cần 8.884 người (khoảng 2 tuần), tăng 5% cần 35.034 người (8 tuần). Hai số này dùng tỷ lệ nền đo trên cả 67 ngày. Với "người xem sản phẩm có mua trong 14 ngày", tăng 10% cần 14 tuần, tăng 5% cần 48 tuần. [Bản thiết kế thí nghiệm](../experiment_design.md) thận trọng hơn: lấy nền tháng 1 và đo theo phiên, nên cần 4 tuần cho mức tăng 10%.
4. **Tỷ lệ nền của bước này không ổn định.** Theo tuần, nó đi từ 35,4% (tuần đầu) xuống 17,0% (tuần thứ 9). Đừng dùng một số trung bình cho mọi mùa: tính theo tỷ lệ và lưu lượng của tháng 1, thời gian thử dài gấp khoảng 1,5 đến 2,2 lần.
5. **Máy tính bàn, điện thoại, máy tính bảng gần như giống nhau.** Giữa các kênh có khác biệt, nhưng kênh được ghi kém tin cậy và khác biệt đó không cho biết nguyên nhân.
6. **Cách tính khoảng tin cậy theo người đáng dùng.** Khi chia ngẫu nhiên người thật thành hai nhóm giống nhau, nó báo động giả 5,1–5,2% (mức mong muốn 5%). Đếm mỗi phiên như một người độc lập báo động giả tới 9,2%.

## Vì sao chỉ phân tích từ 26/11

Từ 01 đến 25/11, hành động thêm giỏ gần như không được ghi: 18 trên 25 ngày không có phiên nào. Cả 25 ngày chỉ có 602 phiên đi tới thêm giỏ theo phễu đóng, so với 20.949 phiên xem sản phẩm. Phễu đóng khi đó chỉ còn 95 phiên mua, trong khi 1.223 phiên có hành động mua. Nguyên nhân chưa rõ.

Số phiên theo từng bước, để đối chiếu:

| Bước | Kỳ chính, đóng | Kỳ chính, mở | 01–25/11, đóng | 01–25/11, mở | Cả kỳ, đóng | Cả kỳ, mở |
|---|---:|---:|---:|---:|---:|---:|
| Vào trang (`session_start`) | 267.358 | 267.358 | 87.499 | 87.499 | 354.857 | 354.857 |
| Xem sản phẩm (`view_item`) | 54.315 | 55.498 | 20.949 | 21.522 | 75.264 | 77.020 |
| Thêm giỏ (`add_to_cart`) | 14.290 | 14.576 | 602 | 612 | 14.892 | 15.188 |
| Bắt đầu thanh toán (`begin_checkout`) | 5.089 | 7.432 | 236 | 3.674 | 5.325 | 11.106 |
| Mua (`purchase`) | 2.707 | 3.625 | 95 | 1.223 | 2.802 | 4.848 |
| Mọi phiên | 271.105 | 271.105 | 89.024 | 89.024 | 360.129 | 360.129 |

## Tỷ lệ qua từng bước

Phễu đóng (phiên qua được trên phiên tới bước trước):

| Bước | Kỳ chính | n | Cả kỳ | n | Khoảng đúng rộng gấp (kỳ chính) |
|---|---|---:|---|---:|---:|
| Vào trang → xem | 20,3% [20,1; 20,5] | 207.629 | 21,2% [21,1; 21,4] | 267.116 | 1,15 |
| Xem → thêm giỏ | 26,3% [25,9; 26,7] | 44.217 | 19,8% [19,5; 20,1] | 59.980 | 1,13 |
| Thêm giỏ → thanh toán | 35,6% [34,8; 36,4] | 11.800 | 35,8% [35,0; 36,6] | 12.317 | 1,03 |
| Thanh toán → mua | 53,2% [51,8; 54,6] | 4.569 | 52,6% [51,3; 54,0] | 4.784 | 1,02 |
| Vào trang → mua | 1,01% [0,97; 1,05] | 207.629 | 0,79% [0,76; 0,82] | 267.116 | 1,05 |

Cột cuối so khoảng tính theo người với khoảng tính theo phiên. Ví dụ 1,15 nghĩa là khoảng theo phiên quá hẹp: khoảng đúng rộng gấp 1,15 lần. Bình phương của số này gọi là **hệ số thiết kế** (1,33 ở bước đầu): số phiên cần nhiều gấp bấy nhiêu lần so với khi các phiên độc lập.

Phễu mở (phần trăm mọi phiên có hành động đó):

| Hành động | Kỳ chính (n = 209.907) | Cả kỳ (n = 270.154) |
|---|---|---|
| Vào trang | 98,6% [98,6; 98,7] | 98,5% [98,5; 98,6] |
| Xem sản phẩm | 20,5% [20,3; 20,6] | 21,4% [21,2; 21,5] |
| Thêm giỏ | 5,38% [5,28; 5,48] | 4,22% [4,14; 4,29] |
| Bắt đầu thanh toán | 2,74% [2,67; 2,81] | 3,08% [3,02; 3,15] |
| Mua | 1,34% [1,29; 1,38] | 1,35% [1,31; 1,39] |

## Chọn bước và thử các cách giải thích khác

| Kỳ chính, phễu đóng | Phiên mất | Phần trăm tổng phiên mất | Người chưa từng qua | Xét chọn |
|---|---:|---:|---:|---|
| Vào trang → xem | 213.043 | 80,5% | 163.412 | không (chưa xem sản phẩm) |
| **Xem → thêm giỏ** | **40.025** | 15,1% | 32.417 | **được chọn** |
| Thêm giỏ → thanh toán | 9.201 | 3,5% | 7.231 | hạng 2 |
| Thanh toán → mua | 2.382 | 0,9% | 2.018 | hạng 3 |

Cả kỳ cũng chọn đúng bước này (60.372 phiên mất, sau đó 9.567 và 2.523).

Nói rõ về tiêu chí: đếm số phiên mất vốn ưu tiên bước đứng trước. Bước thêm giỏ → thanh toán nhiều nhất chỉ mất được 14.290 phiên, tức không thể vượt 40.025. Dù vậy, xem → thêm giỏ cũng có tỷ lệ qua thấp nhất trong ba bước được xét, nên chọn theo tỷ lệ cũng ra cùng bước.

Có thể lựa chọn này chỉ là do dữ liệu. Đã kiểm:

| Cách giải thích khác | Phép kiểm | Kết quả |
|---|---|---|
| Do vài ngày đột biến | Đếm số ngày bước này mất nhiều nhất trong ba bước | 67 trên 67 ngày |
| Do một số ít người ghé rất nhiều | Bỏ người có hơn 5 phiên ở bước đó | 39.046 phiên mất, bước đứng nhì 9.126 |
| Do thêm giỏ bị ghi thiếu | Coi mọi phiên thanh toán hoặc mua nằm ngoài phễu đóng là phiên thêm giỏ bị mất, cộng cả hai nhóm (cận) | còn ít nhất 36.764, bước đứng nhì nhiều nhất 12.462 |
| Như trên, mức thiếu lớn hơn | Cần bao nhiêu phiên thêm giỏ bị mất để đổi lựa chọn | 15.413, nhiều hơn cả 14.290 phiên đã ghi |
| Do một thiết bị hay kênh | Kiểm riêng 3 thiết bị và 5 kênh | 8 trên 8 nhóm chọn cùng bước |

Hai số ở hàng ghi thiếu là **cận**, không phải số đếm. Một phiên có thể vừa thanh toán vừa mua ngoài phễu đóng, và bảng trích không cho biết có bao nhiêu phiên như vậy. Phép cộng đếm chúng hai lần, tức lấy tình huống bất lợi nhất cho lựa chọn. [Kiểm toán số](../number_audit.md) đếm mỗi phiên một lần bằng truy vấn riêng; lựa chọn bước không đổi.

Phép kiểm ghi thiếu chỉ thấy được những phiên còn dấu vết ở bước sau. Phiên thêm giỏ bị mất mà không đi tiếp thì không đếm được.

**Điều chưa giải thích được:** tỷ lệ xem → thêm giỏ giảm dần theo tuần, còn thêm giỏ → thanh toán lại tăng ở hai tuần cuối.

| Tuần bắt đầu | 26/11 | 03/12 | 10/12 | 17/12 | 24/12 | 31/12 | 07/01 | 14/01 | 21/01 | 28/01 (4 ngày) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Xem → thêm giỏ (%) | 35,4 | 32,4 | 33,3 | 26,7 | 22,3 | 20,1 | 21,9 | 21,8 | 17,0 | 18,1 |
| Số phiên xem | 6.787 | 7.981 | 7.528 | 5.942 | 3.197 | 3.480 | 4.645 | 5.035 | 6.772 | 2.948 |

Mùa mua sắm kết thúc là một giả thuyết. Thay đổi cách ghi dữ liệu là một giả thuyết khác. Dữ liệu này không phân biệt được hai điều đó. Khoảng tin cậy theo tuần có trong `d_weekly.csv`; chúng tính theo phiên nên hơi hẹp.

## Thiết bị và kênh

Hai câu hỏi khác nhau:

- **Nhóm nào qua bước kém hơn?** Xem tỷ lệ.
- **Nhóm nào chiếm nhiều phiên mất hơn?** Xem phần trăm phiên mất. Nhóm đông mất nhiều dù tỷ lệ bình thường.

"Kênh" là kênh ghi ở `traffic_source`. Đây không phải nguồn của riêng phiên đó, và cũng không cố định theo người.

Bước xem → thêm giỏ, kỳ chính:

| Nhóm | Tỷ lệ qua | n | Phiên xem | Phiên mất | Phần phiên xem | Phần phiên mất |
|---|---|---:|---:|---:|---:|---:|
| Máy tính bàn | 26,1% [25,5; 26,6] | 26.209 | 31.713 | 23.439 | 58,4% | 58,6% |
| Điện thoại | 26,7% [26,0; 27,3] | 17.781 | 21.405 | 15.694 | 39,4% | 39,2% |
| Máy tính bảng | 25,5% [22,8; 28,2] | 1.033 | 1.197 | 892 | 2,2% | 2,2% |
| `unknown` (kênh không rõ) | 27,3% [26,6; 28,0] | 16.260 | 18.177 | 13.210 | 33,5% | 33,0% |
| `google / organic` | 24,4% [23,7; 25,1] | 15.922 | 16.845 | 12.734 | 31,0% | 31,8% |
| `(direct) / (none)` | 26,5% [25,7; 27,3] | 11.763 | 12.498 | 9.184 | 23,0% | 22,9% |
| `shop.googlemerchandisestore.com / referral` | 29,8% [28,4; 31,2] | 4.279 | 4.549 | 3.193 | 8,4% | 8,0% |
| `google / cpc` | 24,1% [22,4; 25,9] | 2.238 | 2.246 | 1.704 | 4,1% | 4,3% |

- **Thiết bị:** so với máy tính bàn, chưa đủ bằng chứng là điện thoại hay máy tính bảng khác, ở cả bốn bước liền nhau và cả đường vào trang → mua. Cả mười khoảng của hiệu số đều chứa 0. Phiên mất chia theo đúng độ đông.
- **Kênh đông nhất trong phiên mất:** `unknown` và `google / organic`. Đó là vì đông phiên, không phải vì qua bước kém hẳn.
- **Kênh qua bước khác:** so với `google / organic`, kênh `shop.googlemerchandisestore.com / referral` cao hơn ở cả bốn bước (bước xem → thêm giỏ: cao hơn 5,4 điểm phần trăm [3,9; 6,9]). Kênh `unknown` cao hơn 2,9 [2,0; 3,9] và `(direct)` cao hơn 2,1 [1,1; 3,1] ở bước này. `google / cpc` thấp hơn 1,1 điểm ở bước vào trang → xem [0,3; 1,8].

So sánh giữa các nhóm chỉ là xấp xỉ. Một người có thể nằm ở nhiều nhóm: số lượt người cộng theo kênh nhiều hơn số người 14,1% ở bước xem, theo thiết bị là 1,8%. Đã làm 30 phép so, nên vài khoảng không chứa 0 có thể do ngẫu nhiên. Người ở mỗi kênh cũng khác nhau sẵn, nên đây không phải tác dụng của kênh.

## Tỷ lệ nền, lưu lượng và cỡ mẫu

Đơn vị phân nhóm là **người** (mã trình duyệt `user_pseudo_id`). Bước vào là bước mà một người được đưa vào thí nghiệm. "Người mới" là người **lần đầu trong kỳ chính** tới bước đó, không phải khách mới của cửa hàng.

Hai chỉ số, đều là phần trăm số người:

- **Mua trong 14 ngày:** đi đủ phễu đóng trong một phiên, trong 14 ngày kể từ lần đầu tới bước vào. Chỉ dùng người vào từ 26/11 đến 18/01, là những ngày theo dõi đủ.
- **Qua bước kế:** ít nhất một phiên đi từ bước vào sang bước sau. Số này đo trên cả 67 ngày, không phải trên một cửa sổ cố định.

| Bước vào | Người mới mỗi ngày | Mua trong 14 ngày (n) | Qua bước kế (n) |
|---|---:|---|---|
| Vào trang | 3.099 | 1,15% [1,10; 1,21] (170.804) | 21,3% [21,1; 21,5] (207.629) |
| **Xem sản phẩm** | 660 | 5,79% [5,54; 6,03] (34.769) | 26,7% [26,3; 27,1] (44.217) |
| Thêm giỏ | 176 | 20,1% [19,3; 20,9] (10.177) | 38,7% [37,8; 39,6] (11.800) |
| Bắt đầu thanh toán | 68 | 54,3% [52,7; 55,9] (3.833) | 55,8% [54,4; 57,3] (4.569) |

Phương sai mỗi người (độ nhiễu dùng trong công thức cỡ mẫu) có ở cột `variance_per_unit` của `d_baseline.csv`.

**MDE** là mức thay đổi nhỏ nhất muốn phát hiện. MDE tương đối 10% của tỷ lệ nền 26,7% là thêm khoảng 2,7 điểm phần trăm. Cỡ mẫu dưới đây là tổng hai nhóm, chia 50/50, kiểm định hai phía 5%, công suất 80% (xác suất phát hiện khi mức tăng đúng bằng MDE).

| Bước vào | Chỉ số | Tăng 10%: người / tuần | Tăng 5%: người / tuần |
|---|---|---:|---:|
| Vào trang | Mua 14 ngày | 282.060 / 16 | 1.101.716 / 53 |
| Vào trang | Qua bước kế | 12.012 / 1 | 47.242 / 3 |
| **Xem sản phẩm** | Mua 14 ngày | 53.498 / 14 | 209.240 / 48 |
| **Xem sản phẩm** | Qua bước kế | 8.884 / 2 | 35.034 / 8 |
| Thêm giỏ | Mua 14 ngày | 12.954 / 13 | 50.920 / 44 |
| Thêm giỏ | Qua bước kế | 5.046 / 5 | 20.044 / 17 |
| Bắt đầu thanh toán | Mua 14 ngày | 2.604 / 8 | 10.508 / 25 |
| Bắt đầu thanh toán | Qua bước kế | 2.436 / 6 | 9.854 / 21 |

Số tuần của "mua 14 ngày" đã gồm 2 tuần theo dõi sau khi nhận người cuối cùng.

Theo mùa, riêng bước xem sản phẩm:

| Tỷ lệ nền lấy từ | Mua 14 ngày: tỷ lệ, tuần cho 10% / 5% | Thêm giỏ theo phiên: tỷ lệ, tuần cho 10% / 5% |
|---|---|---|
| Cả kỳ chính | 5,79%, 14 / 48 | 26,3%, 2 / 7 |
| 26/11–31/12 | 6,72%, 12 / 38 | 31,1%, 2 / 5 |
| Tháng 1 | 3,00%, 28 / 104 | 19,6%, 3 / 11 |

Cột thêm giỏ theo phiên là số thay thế, vì bảng trích không có số người theo mùa. Trên cả kỳ chính, tỷ lệ theo phiên (26,3%) gần tỷ lệ theo người (26,7%). Khoảng tin cậy của các dòng theo phiên (`next_step_per_session`) trong `d_baseline.csv` tính như thể mỗi phiên là một người độc lập, nên hơi hẹp. Số tuần ở cột này lấy số phiên cần chia cho số phiên mỗi ngày, và chưa nhân hệ số thiết kế; [bản thiết kế thí nghiệm](../experiment_design.md) có nhân và cộng phần xem sớm, nên mức 5% ở tháng 1 là 14 tuần thay vì 11.

Đọc bảng tuần với bốn lưu ý:

- Giả định mọi người mới đều được đưa vào thí nghiệm, và lượng người không đổi.
- Chưa tính phần cỡ mẫu cộng thêm nếu muốn nhìn kết quả nhiều lần.
- Dữ liệu chỉ có 67 ngày. Kế hoạch dài hơn khoảng 9 tuần là ngoại suy. Mã trình duyệt cũng dễ mất theo thời gian.
- "Mua 14 ngày" đếm thiếu người mua: 25,3% phiên có mua trong kỳ chính nằm ngoài phễu đóng.

Nếu cần chỉ số chính là mua hàng, lưu lượng này không đủ để thấy mức tăng 5% trong một thời gian hợp lý.

## Kiểm tra cách tính trên người thật (A/A)

**A/A** là chia người thành hai nhóm không nhận gì khác nhau. Mọi chênh lệch "có ý nghĩa" đều là báo động giả. Tỷ lệ báo động giả gọi là **sai lầm loại I**, mức đặt ra là 5%. Người của kỳ chính được chia ngẫu nhiên 20.000 lần cho mỗi chỉ số. Sai số mô phỏng khoảng ±0,3 đến ±0,4 điểm phần trăm.

| Chỉ số (theo phiên) | Tính theo người (delta method) | Coi phiên độc lập | Hệ số thiết kế |
|---|---:|---:|---:|
| Phiên có mua / mọi phiên | 5,1% | 6,5% | 1,13 |
| Vào trang → xem | 5,2% | 9,2% | 1,33 |
| Xem → thêm giỏ | 5,2% | 8,6% | 1,28 |
| Thêm giỏ → thanh toán | 5,1% | 5,8% | 1,07 |
| Thanh toán → mua | 5,1% | 5,5% | 1,03 |

**Delta method** là cách tính sai số cho một tỷ lệ theo phiên khi chia nhóm theo người. Nó giữ đúng mức 5% trong phạm vi sai số mô phỏng. Không có ô nào thấp bất thường. Cách coi phiên độc lập sai ít hay nhiều tuỳ số phiên mỗi người: hệ số thiết kế càng lớn thì báo động giả càng nhiều.

20.000 lượt đều chia cùng một tập người: đó là 20.000 cách phân nhóm, không phải 20.000 thí nghiệm mới.

## Dữ liệu mờ làm yếu kết luận nào

| Vấn đề | Đo được | Ảnh hưởng |
|---|---|---|
| Kênh không rõ | 89.644 trên 271.105 phiên kỳ chính (33,1%). Thiết bị: 0 phiên không rõ | **Yếu đi nhiều** các câu về kênh: một phần ba phiên không biết thuộc đâu |
| `traffic_source` không cố định theo người | 42.260 trên 270.154 người (15,6%) có hơn một giá trị, tính trên cả kỳ | **Yếu đi** các câu về kênh |
| Thêm giỏ bị ghi thiếu | Gần như trống tới 25/11. Trong kỳ chính, 31,5% phiên có bắt đầu thanh toán và 25,3% phiên có mua nằm ngoài phễu đóng | Lựa chọn bước vẫn đứng theo các phép kiểm trên. **Mức** tỷ lệ xem → thêm giỏ và thêm giỏ → thanh toán kém chắc hơn. Phần nằm ngoài phễu đóng không phải đều do ghi thiếu |
| Phiên không có `session_start` | 3.747 phiên kỳ chính (1,4%) | Không vào phễu đóng, vẫn được đếm trong phễu mở. Ảnh hưởng nhỏ |
| Hành động mua không có mã đơn | 906 trên 5.692 (15,9%), cả kỳ | Không đổi số phiên trong phễu. Không kiểm được đó có phải đơn thật |
| Dữ liệu đã làm mờ | [Google cảnh báo](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) tính nhất quán bị hạn chế | Không đo được hết. Đừng coi các tỷ lệ là số thật của một cửa hàng |

## Giới hạn khác

- Đây là quan sát. Phễu cho biết người dùng dừng ở đâu, không cho biết vì sao, cũng không cho biết sửa bước đó có làm tăng doanh thu hay không.
- "Khả năng tác động" chỉ được xét bằng một điều kiện: người dùng đã xem sản phẩm. Chưa đo bước nào dễ cải thiện hơn.
- Một người dùng hai thiết bị hay trình duyệt được đếm là hai người.
- Phễu đóng chỉ tính trong một phiên. Người thêm giỏ hôm nay và mua hôm sau không được tính là đi đủ phễu.

## Nguồn số

Chạy lại, không cần mạng: `uv run python analysis/d_funnel.py`. Dữ liệu vào là số tổng hợp trong `data/published/ga4/`, trích từ bộ công khai `bigquery-public-data.ga4_obfuscated_sample_ecommerce` của Google.

| File | Nội dung |
|---|---|
| `d_period_totals.csv` | Số phiên từng bước theo kỳ |
| `d_funnel_rates.csv` | Tỷ lệ phễu đóng và mở, khoảng tin cậy, hệ số thiết kế |
| `d_dropoff.csv`, `d_robustness.csv` | Số phiên mất, lựa chọn bước, các phép kiểm |
| `d_weekly.csv` | Tỷ lệ qua bước theo tuần |
| `d_segments.csv`, `d_segment_compare.csv` | Theo thiết bị và kênh |
| `d_baseline.csv`, `d_traffic.csv`, `d_sample_size.csv` | Tỷ lệ nền, lưu lượng, cỡ mẫu |
| `d_aa.csv` | A/A trên người thật |
| `d_data_quality.csv` | Các con số về dữ liệu mờ (hai dòng cuối lấy từ `ga4_traps.csv`, `ga4_control.csv`) |
