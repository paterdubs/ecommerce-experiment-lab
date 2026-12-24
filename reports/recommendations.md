# Năm việc nên làm với thí nghiệm A/B

**Trả lời ngắn:** đừng tin một con số "thắng" khi chưa biết hai nhóm được chọn ra sao, kết quả xem lúc nào. Nếu có lưu lượng như bộ mẫu GA4 (giả định), hãy thử bước thêm vào giỏ trước.

| Nên làm (việc 1–4 xếp theo ưu tiên) | Đáng tin tới đâu |
|---|---|
| 1. So hai nhóm bốc thăm | Chiều sai rõ, độ lớn tùy dữ liệu |
| 2. Kiểm hai nhóm có giống nhau | Độ lệch đo rõ, nguyên nhân chưa biết |
| 3. Chốt lịch xem và ngưỡng dừng | Đã thử trên nhóm chia giả |
| 4. Dùng thông tin có từ trước | Mới đo trên một đoạn dữ liệu |
| 5. Thử sửa trang sản phẩm | Chỗ rơi đã đo; cách sửa là giả thuyết |

**Nguồn.** Ba bộ dữ liệu công khai, **không phải của một công ty**: Criteo (quảng cáo; việc 1–4), ASOS (thời trang; việc 3), dữ liệu mẫu GA4 của Google (cửa hàng trực tuyến; việc 5). Criteo đã được lấy mẫu lại, nên tỷ lệ dưới đây không phải kết quả chiến dịch thật. Chúng tôi suy ra từ đó 8 **đoạn** (A đến H), coi mỗi đoạn là một thí nghiệm.

Chỉ đoạn A được dùng để nói quảng cáo **gây ra** thay đổi. Nó vẫn **không đạt tiêu chí λ** (kiểm xem nhóm không được xem quảng cáo có đủ người "lẽ ra sẽ thấy" không; 1 là đủ, đo được 0,962), nên đi kèm **độ nhạy**: kết quả đổi bao nhiêu nếu chỗ lệch là thật. Độ nhạy không phải khoảng tin cậy.

## 1. So hai nhóm bốc thăm, không so người thấy với người không thấy

Trước khi chạy, bốc thăm giữ lại một nhóm không được xem quảng cáo. Đoạn A có 5.571.799 người ở nhóm được xem (146.766 người thật sự thấy) và 983.259 người ở nhóm giữ lại. **Visit** là vào trang nhà quảng cáo, **chuyển đổi** là một hành động được tính là thành công (nguồn không nói là gì). **Điểm %** là hiệu hai tỷ lệ (2% lên 3% là 1 điểm %). Trong ngoặc là **khoảng 95%**, vùng sai số do ngẫu nhiên.

| Đoạn A (không đạt λ), điểm % | Visit | Chuyển đổi |
|---|---|---|
| Người đã thấy trừ người chưa thấy | 35,44 [35,20; 35,69] | 10,98 [10,82; 11,14] |
| Hiệu quả trên người đã thấy, tính từ bốc thăm | 10,11 [8,90; 11,32] | 4,99 [4,50; 5,47] |
| — độ nhạy | 6,28 đến 10,11 | 3,07 đến 4,99 |

Cách so đầu phóng đại **ít nhất 3,5 lần với visit và 2,2 lần với chuyển đổi** trong mọi kịch bản đã thử, vì người thấy quảng cáo vốn đã hay vào trang.

**Hạn chế và cái giá:** một nhóm không được xem quảng cáo. Cách tính từ bốc thăm còn giả định việc được chọn chỉ tác động qua việc thấy quảng cáo.

## 2. Kiểm hai nhóm trước khi đọc kết quả

So hai nhóm trên đặc điểm có từ trước thí nghiệm; lệch rõ thì dừng đọc hiệu quả và tìm nguyên nhân. Cả 8 đoạn đều đúng tỷ lệ chia 85/15 (một phần vì dữ liệu được lấy mẫu lại theo tỷ lệ này), nhưng ở đoạn B, C, D, H, hai nhóm vẫn khác nhau rõ. **SMD** đo chênh lệch một đặc điểm so với mức khác nhau thông thường giữa người với người. SMD lớn nhất ở bốn đoạn này là 0,055 đến 0,130; chia ngẫu nhiên thử thường chỉ 0,004 đến 0,005. Chênh lệch kết quả ở đó không được đọc là tác dụng của quảng cáo.

**Hạn chế:** chỉ kiểm được điều có ghi lại, và qua được phép kiểm không chứng minh là không lệch. Hãy xem độ lớn của chênh lệch, vì với hàng triệu người, khác biệt rất nhỏ cũng khó giải thích bằng ngẫu nhiên. Vì sao bốn đoạn lệch thì mới có giả thuyết.

## 3. Chốt lịch xem, số người tối đa và ngưỡng dừng trước

Chúng tôi chia 983.259 người Criteo không được xem quảng cáo thành hai nhóm giả, lặp 20.000 lần, nên biết chắc không có khác biệt. Xem 14 lần và dừng ngay khi "có ý nghĩa" theo ngưỡng thường dùng (1,96) thì **báo động giả** (báo có khác biệt khi không có) ở 22,3% số lần với visit và 21,8% với chuyển đổi (±0,6 điểm %), thay vì 5%. Ngưỡng **O'Brien-Fleming**, rất khắt khe lúc đầu và nới dần, giữ ở 5,1% và 4,8% (±0,3). Các "ngày" ở đây là giả vì dữ liệu không có thời gian. Ở ASOS, có mốc thời gian thật, 46 trong 99 cặp so sánh từng "có ý nghĩa" theo 1,96; 20 cặp trong đó không còn ở mốc cuối. Đáp án thật không ai biết.

**Cái giá:** phải ước tính trước số người tối đa, và số này tăng 4,2% so với chỉ xem một lần. Nếu chắc chắn chỉ đọc một lần ở cuối thì không cần.

## 4. Tận dụng thông tin có từ trước

Dùng hoạt động trước thí nghiệm để lọc bớt dao động của kết quả. Ở đoạn A (không đạt λ; độ nhạy của chênh lệch visit giữa hai nhóm: 0,136 đến 0,266 điểm %), dùng 12 đặc điểm đạt cùng độ chính xác với số người ít hơn 28% cho visit và 15% cho chuyển đổi.

**Hạn chế:** mức tiết kiệm tùy dữ liệu. Không áp dụng cho người chưa có lịch sử, không dùng thông tin ghi sau lúc bốc thăm, và không dùng để chữa hai nhóm lệch.

## 5. Thử trước bước xem sản phẩm → thêm vào giỏ

**Đã đo, chỉ là mô tả, không phải nhân quả** (26/11/2020–31/01/2021, có mùa mua sắm): trong 54.315 **phiên** (lượt ghé) xem sản phẩm, chỉ 26,3% [25,9; 26,7] thêm giỏ ngay trong phiên (44.217 người). Bước này mất 40.025 phiên; hai bước sau (tới thanh toán, tới mua) mất 9.201 và 2.382. Lựa chọn không đổi khi xét riêng từng ngày, thiết bị, kênh, khi bỏ người ghé rất nhiều hay tính bù lượt thêm giỏ ghi thiếu còn dấu vết.

**Thử gì:** đưa nút thêm giỏ, giá, kích cỡ, tình trạng còn hàng lên màn hình đầu trang sản phẩm; không đổi giá. Đây là **giả thuyết của người thiết kế**: dữ liệu không cho biết vì sao người ta dừng, nên quan sát vài người dùng thật trước. Thí nghiệm **chưa chạy**.

**Cần bao lâu** (giả định lưu lượng như bộ mẫu)**:** **4 tuần** chia đôi người xem (7 tuần cả chạy thử và chờ mua) để có ít nhất 8 trên 10 cơ hội phát hiện tỷ lệ thêm giỏ tăng 10% (khoảng 2 điểm %), **tính theo phiên, nền tháng 1** (19,6%); mức tăng 5% thì cần 14 tuần. Tính theo người, nền cả 67 ngày (26,7%), không xem sớm thì mức 10% chỉ khoảng 2 tuần; chúng tôi lấy tháng 1 cho thận trọng (nền thấp hơn, không có mùa lễ). Lấy mua hàng làm chỉ số chính (theo người, mua trong 14 ngày, nền tháng 1) thì mức 10% cần 28 tuần.

**Hạn chế:**

- Vào trang → xem sản phẩm mất nhiều hơn (213.043 phiên, 80,5% số phiên mất); không chọn vì giả định nhiều lượt ghé không có ý định mua. Tiêu chí ghi sau khi đã thấy số tổng từng bước.
- Tỷ lệ nền không ổn định: theo tuần, nó đi từ 35,4% xuống 17,0%.
- Dữ liệu đã làm mờ và ghi thiếu: trước 26/11 gần như không ghi thêm giỏ (nên bỏ thời gian đó); trong kỳ dùng, 25,3% phiên có mua không đi đủ các bước.
- Thêm giỏ không phải mua, và 4 tuần không loại trừ được mua giảm nhẹ: tỷ lệ người mua trong 14 ngày (nền tháng 1: 3,0%) phải giảm 23% so với nền thì mới thấy được 8 trên 10 lần.

Chi tiết: [bản thiết kế thí nghiệm](experiment_design.md), [số liệu gốc](results/). Bài học từ dữ liệu công khai, không phải đánh giá Criteo, ASOS hay Google; đừng dùng số này cho nơi khác khi chưa đo lại.
