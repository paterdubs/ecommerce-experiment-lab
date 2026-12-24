# Bốn việc nên làm khi chạy và đọc thí nghiệm A/B

**Trả lời ngắn:** đừng tin một con số "thắng" khi chưa biết hai nhóm được chọn thế nào và kết quả được xem lúc nào.

| Nên làm, theo thứ tự ưu tiên | Đáng tin tới đâu |
|---|---|
| 1. So hai nhóm bốc thăm, không so người đã thấy với người chưa thấy | Chiều sai rõ, độ lớn tùy dữ liệu |
| 2. Kiểm hai nhóm có giống nhau không | Độ lệch đo rõ, nguyên nhân chưa biết |
| 3. Chốt lịch xem và ngưỡng dừng trước | Đã thử trên nhóm chia giả |
| 4. Dùng thông tin có từ trước | Mới đo trên một đoạn dữ liệu |

**Nguồn.** Hai công ty khác nhau công bố hai bộ dữ liệu: Criteo (quảng cáo) và ASOS (bán lẻ thời trang). Dữ liệu Criteo đã được lấy mẫu lại, nên tỷ lệ dưới đây không phải kết quả chiến dịch thật. Chúng tôi suy ra trong đó 8 **đoạn** (A đến H), coi mỗi đoạn là một thí nghiệm.

Chỉ đoạn A được dùng để nói quảng cáo **gây ra** thay đổi. Đoạn này vẫn **không đạt tiêu chí λ**, phép kiểm xem nhóm không được xem quảng cáo có đủ những người "lẽ ra sẽ thấy" (1 là đủ, đo được 0,962). Vì vậy nó đi kèm **độ nhạy**: kết quả đổi bao nhiêu nếu chỗ lệch là thật. Độ nhạy không phải khoảng tin cậy.

## 1. Đo quảng cáo bằng nhóm bốc thăm

**Làm gì:** bốc thăm giữ lại một nhóm không được xem quảng cáo trước khi chiến dịch chạy.

**Bằng chứng:** đoạn A có 5.571.799 người ở nhóm được xem (146.766 người thật sự thấy) và 983.259 người ở nhóm giữ lại. **Visit** là vào trang nhà quảng cáo, **chuyển đổi** là mua hàng. **Điểm %** là hiệu hai tỷ lệ (2% lên 3% là 1 điểm %). Trong ngoặc là **khoảng 95%**, vùng sai số do ngẫu nhiên.

| Đoạn A (không đạt λ), điểm % | Visit | Chuyển đổi |
|---|---|---|
| Người đã thấy trừ người chưa thấy | 35,44 [35,20; 35,69] | 10,98 [10,82; 11,14] |
| Hiệu quả trên người đã thấy, tính từ bốc thăm | 10,11 [8,90; 11,32] | 4,99 [4,50; 5,47] |
| — độ nhạy | 6,28 đến 10,11 | 3,07 đến 4,99 |

Cách so đầu phóng đại **ít nhất 3,5 lần với visit và 2,2 lần với chuyển đổi** trong mọi kịch bản đã thử, vì người thấy quảng cáo vốn đã hay vào trang.

**Cái giá:** một nhóm không được xem quảng cáo. Cách tính từ bốc thăm cũng giả định việc được chọn chỉ tác động qua việc thấy quảng cáo.

## 2. Kiểm hai nhóm trước khi đọc kết quả

**Làm gì:** so hai nhóm trên đặc điểm có từ trước thí nghiệm; lệch rõ thì dừng đọc hiệu quả và tìm nguyên nhân.

**Bằng chứng:** cả 8 đoạn đều đúng tỷ lệ chia 85/15 (một phần vì dữ liệu được lấy mẫu lại theo tỷ lệ này). Nhưng ở đoạn B, C, D, H, hai nhóm vẫn khác nhau rõ. **SMD** đo chênh lệch một đặc điểm so với mức khác nhau thông thường giữa người với người. SMD lớn nhất ở bốn đoạn này là 0,055 đến 0,130; chia ngẫu nhiên thử thì điển hình chỉ 0,004 đến 0,005. Chênh lệch kết quả ở đó không được đọc là tác dụng của quảng cáo.

**Hạn chế:** chỉ kiểm được điều có ghi lại, và qua được phép kiểm không chứng minh là không lệch. Hãy xem độ lớn của chênh lệch, vì với hàng triệu người, khác biệt rất nhỏ cũng khó giải thích bằng ngẫu nhiên. Vì sao bốn đoạn lệch thì mới có giả thuyết.

## 3. Chốt lịch xem trước khi chạy

**Làm gì:** định trước số lần xem, số người tối đa và ngưỡng dừng.

**Bằng chứng:** chúng tôi chia 983.259 người Criteo không được xem quảng cáo thành hai nhóm giả, lặp 20.000 lần, nên biết chắc không có khác biệt. Xem 14 lần và dừng ngay khi "có ý nghĩa" theo ngưỡng thường dùng (1,96) thì **báo động giả** (báo có khác biệt khi không có) ở 22,3% số lần với visit và 21,8% với chuyển đổi (±0,6 điểm %), thay vì 5%. Ngưỡng **O'Brien-Fleming**, rất khắt khe lúc đầu và nới dần, giữ ở 5,1% và 4,8% (±0,3). Các "ngày" ở đây là giả vì dữ liệu không có thời gian.

Ở ASOS, với mốc thời gian thật, trong 99 cặp so sánh có 46 cặp từng "có ý nghĩa" theo 1,96; 20 cặp trong đó không còn ở mốc cuối. Đáp án thật của chúng không ai biết.

**Cái giá:** số người tối đa tăng 4,2% so với chỉ xem một lần và phải ước tính trước. Nếu chắc chắn chỉ đọc một lần ở cuối thì không cần ngưỡng này.

## 4. Tận dụng thông tin có từ trước

**Làm gì:** dùng hoạt động của người dùng trước thí nghiệm để lọc bớt dao động khi tính kết quả.

**Bằng chứng:** ở đoạn A (không đạt λ; độ nhạy của chênh lệch visit giữa hai nhóm: 0,136 đến 0,266 điểm %), dùng 12 đặc điểm đạt cùng độ chính xác với số người ít hơn 28% cho visit và 15% cho chuyển đổi.

**Hạn chế:** mức tiết kiệm tùy dữ liệu. Không áp dụng cho người chưa có lịch sử, không dùng thông tin ghi sau lúc bốc thăm, và không dùng để chữa hai nhóm lệch.

## Giới hạn chung

Đây là bài học từ dữ liệu công khai, không phải đánh giá Criteo hay ASOS. Phần phễu GA4 (các bước từ xem hàng đến mua) chưa chạy trên dữ liệu thật nên chưa có khuyến nghị nào về phễu.
