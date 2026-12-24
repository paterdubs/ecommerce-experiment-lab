# Các thí nghiệm trong bộ dữ liệu Criteo có đáng tin không

## Kết luận

- **Chỉ đoạn A được dùng để nói "quảng cáo gây ra thay đổi", và đoạn A cũng không đạt trọn tiêu chí.** Một chỉ số kiểm tra của nó (λ, giải thích bên dưới) là 0,962 thay vì 1. Mức lệch nhỏ, sát mép, nhưng ngưỡng đã đặt trước và không nới. Chúng tôi vẫn báo hiệu quả của đoạn A, kèm khoảng độ nhạy (kết quả đổi bao nhiêu nếu độ lệch này là thật).
- **Ở đoạn B, C, D, H, hai nhóm không giống nhau.** Chênh lệch giữa hai nhóm ở các đoạn này không được đọc là hiệu quả của quảng cáo.
- **Đoạn E, F, G không phân biệt được.** Quá ít người thấy quảng cáo để kết luận, theo hướng nào cũng vậy.
- **Tỷ lệ chia nhóm đúng không có nghĩa là thí nghiệm đúng.**

Số đo dưới đây mô tả bộ dữ liệu đã công bố, vốn đã được lấy mẫu lại. Nó không nói gì về hệ thống quảng cáo của Criteo. Phần nói về nguyên nhân là giả thuyết.

## Bối cảnh

Trong một thí nghiệm A/B, mỗi người được bốc thăm vào **nhóm thử** (có thể được cho xem quảng cáo) hoặc **nhóm chứng** (không cho xem). Bộ dữ liệu gộp nhiều thí nghiệm. Chúng tôi tách lại được 8 **đoạn** (A đến H), mỗi đoạn coi như một thí nghiệm. Cách tách này là suy luận của chúng tôi, không phải thông tin được công bố.

## Bằng chứng

### 1. Số người mỗi nhóm đúng tỷ lệ, nhưng điều đó không đủ

**SRM** là phép kiểm xem số người hai nhóm có đúng tỷ lệ thiết kế (ở đây 85/15) không. Cả 8 đoạn và dữ liệu gộp đều đạt, với p từ 0,995 trở lên (**p** nhỏ nghĩa là khó giải thích bằng ngẫu nhiên). Điều này gần như chắc chắn xảy ra, vì dữ liệu được lấy mẫu lại về đúng 85/15 và chúng tôi cũng dựa vào tỷ lệ đó để tách đoạn.

### 2. Hai nhóm có giống nhau không

Mỗi người có 12 **đặc trưng** (f0 đến f11), theo bài báo gốc là thông tin về hoạt động trước đó của người dùng, đã được ẩn danh. Nếu bốc thăm đúng, hai nhóm phải có đặc trưng gần như nhau. **SMD** đo độ chênh trung bình giữa hai nhóm theo đơn vị độ lệch chuẩn (mức dao động thông thường giữa người với người). Bảng ghi SMD lớn nhất trong 12 đặc trưng.

Để biết "ngẫu nhiên thật" trông thế nào, chúng tôi làm **phép chia giả**: lấy riêng nhóm thử của mỗi đoạn, chia ngẫu nhiên thành hai phần 85/15, lặp 200 lần.

| Đoạn | Thử / chứng | SMD lớn nhất | SMD khi chia giả: điển hình / cao nhất | p của phép so đủ 12 đặc trưng |
|---|---|---:|---:|---:|
| A | 5.571.799 / 983.259 | 0,0032 (f3) | 0,0022 / 0,0041 | 0,038 |
| B | 1.403.372 / 247.653 | 0,055 (f3) | 0,0042 / 0,0085 | dưới 0,001 |
| C | 1.711.605 / 302.048 | 0,130 (f3) | 0,0038 / 0,0069 | dưới 0,001 |
| D | 1.607.373 / 283.654 | 0,085 (f3) | 0,0040 / 0,0091 | dưới 0,001 |
| E | 435.249 / 76.808 | 0,011 (f6) | 0,0080 / 0,015 | 0,078 |
| F | 116.597 / 20.575 | 0,014 (f6) | 0,015 / 0,033 | 0,018 |
| G | 225.574 / 39.807 | 0,0076 (f9) | 0,011 / 0,022 | 0,97 |
| H | 811.086 / 143.133 | 0,087 (f3) | 0,0054 / 0,011 | dưới 0,001 |
| Gộp 8 đoạn | 11.882.655 / 2.096.937 | 0,049 (f3) | 0,0015 / 0,0029 | dưới 0,001 |

- B, C, D, H lệch vượt xa mọi lần chia giả.
- A hơi lệch: chỉ 6 trong 200 lần chia giả có SMD lớn bằng hoặc hơn.
- Phép so trên dữ liệu gộp vẫn thấy có lệch, nhưng làm mờ mức độ (0,049 so với 0,130 ở đoạn C) và không cho biết đoạn nào có vấn đề.

### 3. Nhóm chứng trông giống ai

Trong nhóm thử, chỉ một phần nhỏ thật sự **thấy** quảng cáo (3,6% tính trên dữ liệu gộp). Gọi người đã thấy là E, chưa thấy là U. Nhóm chứng C, nếu bốc thăm đúng, phải chứa cả những người *sẽ* thấy quảng cáo nếu rơi vào nhóm thử. Vậy C phải giống cả E và U cộng lại, không phải giống riêng U.

**λ** đo điều đó: λ = 1 nghĩa là C có đủ những người "sẽ thấy"; λ = 0 nghĩa là C trông giống hệt U. **Khoảng 99%** là vùng giá trị còn phù hợp với dữ liệu.

| Đoạn | λ | Khoảng 99% | Kết quả chẩn đoán |
|---|---:|---|---|
| A | 0,962 | [0,925; 0,998] | bất thường |
| B | 0,014 | [−0,065; 0,094] | nhóm chứng thiếu người sẽ thấy quảng cáo |
| C | 0,036 | [0,007; 0,065] | bất thường |
| D | −0,022 | [−0,070; 0,026] | nhóm chứng thiếu người sẽ thấy quảng cáo |
| E | 0,09 | [−0,81; 1,00] | không phân biệt được |
| F | 0,11 | [−2,17; 2,58] | không phân biệt được |
| G | 0,04 | [−10,0; 9,9] | không phân biệt được |
| H | 0,053 | [−0,012; 0,118] | nhóm chứng thiếu người sẽ thấy quảng cáo |
| Gộp 8 đoạn | 0,395 | [0,375; 0,416] | bất thường |

"Bất thường" nghĩa là khoảng không chứa 0 lẫn 1. Ở đoạn A, λ gần 1. Ở đoạn C, λ gần 0.

Có thể thấy trực tiếp ở đặc trưng f3, nơi lệch rõ nhất. Cột "nếu đúng" là khoảng cách giữa U và C phải có khi C chứa đủ cả hai loại người. **Visit** là có vào trang của nhà quảng cáo; trong ngoặc vuông là khoảng 95%, n là số người.

| Đoạn | U − C ở f3 (SMD): nếu đúng / thực tế | Visit của U | Visit của C |
|---|---:|---|---|
| A | 0,078 / 0,075 | 1,57% [1,56; 1,58], n = 5.425.033 | 2,24% [2,21; 2,26], n = 983.259 |
| B | 0,060 / 0,001 | 5,16% [5,13; 5,20], n = 1.364.264 | 5,08% [4,99; 5,16], n = 247.653 |
| C | 0,150 / 0,007 | 6,00% [5,96; 6,04], n = 1.584.371 | 5,98% [5,89; 6,06], n = 302.048 |
| D | 0,091 / −0,001 | 6,67% [6,63; 6,71], n = 1.536.470 | 6,69% [6,59; 6,78], n = 283.654 |
| H | 0,097 / 0,006 | 6,00% [5,95; 6,05], n = 768.567 | 5,94% [5,82; 6,06], n = 143.133 |

So cả 12 đặc trưng, SMD lớn nhất giữa C và U ở B, C, D, H chỉ từ 0,004 đến 0,007, cùng cỡ với phép chia giả, dù ở C và D vẫn còn lệch nhỏ (p = 0,0006 và 0,018). Ở đoạn A con số này là 0,075.

## Ba giả thuyết

| Giả thuyết | Đối chiếu với số đo |
|---|---|
| 1. Phân nhóm đúng | Không khớp ở B, C, D, H. Gần khớp ở A nhưng không đạt tiêu chí. |
| 2. Nhóm chứng thiếu những người sẽ thấy quảng cáo | Khớp ở B, D, H. Gần khớp ở C (λ rất gần 0 nhưng khoảng không chứa 0). |
| 3. Khi công bố, người có và không có visit được giữ lại với tỷ lệ khác nhau, giống nhau ở hai nhóm | Không giải thích được B, C, D, H. Có thể giải thích đoạn A. |

Với giả thuyết 3, chúng tôi "trả lại" phần bị bớt bằng cách cho mỗi người không visit một trọng số (tính họ nhiều hơn hoặc ít hơn 1 người), thử khoảng 800 giá trị từ chỉ tính người có visit đến chỉ tính người không visit.

- **B, C, D, H:** không trọng số nào làm f3 cân bằng. SMD nhỏ nhất đạt được lần lượt là 0,028; 0,078; 0,046; 0,054.
- **A:** có. Khi mỗi người không visit được tính 1,33 lần, SMD lớn nhất giảm từ 0,0032 xuống 0,0018; khi tính 1,5 lần, λ bằng 1,001.

Đoạn A vì vậy có một cách giải thích khác cho chỗ lệch: người không visit bị bớt nhiều hơn một chút. Bài báo công bố bộ dữ liệu cũng cho biết đã lấy mẫu không đều theo nhãn kết quả. **Đây vẫn là giả thuyết.** Trọng số được chọn sau khi đã xem số, chỉ có giá trị ước lượng, không có khoảng tin cậy, và không làm đoạn A thành "đạt".

## Liên hệ với công trình đã có

- [Diemert và cộng sự](https://ar5iv.labs.arxiv.org/html/2111.10106), nhóm công bố bộ dữ liệu, huấn luyện một mô hình đoán nhóm thử hay chứng từ 12 đặc trưng trên dữ liệu gộp. Mô hình không tốt hơn đoán ngẫu nhiên một cách rõ rệt (p = 0,137).
- [Singh (2026)](https://arxiv.org/html/2604.06123) dùng một mô hình tương tự, đạt AUC 0,509 (0,5 là đoán mò), để xem việc phân nhóm là gần ngẫu nhiên.

Tài liệu này kiểm tra một câu hỏi khác: từng đoạn, và có dùng thông tin ai đã thấy quảng cáo. Chúng tôi chưa chạy lại hai phép kiểm trên. Một khả năng là phép kiểm trên dữ liệu gộp khó thấy độ lệch này, vì độ lệch gộp nhỏ hơn và chỉ 3,6% nhóm thử thấy quảng cáo, nhưng đó là suy đoán.

## Giới hạn

- **"Không thấy lệch" không phải bằng chứng là không lệch.** Trong một mô phỏng biết trước đáp án, dữ liệu bị lấy mẫu theo visit và 2% thấy quảng cáo, phép chẩn đoán λ chỉ bắt đúng 67% trong 200 lượt. Các lượt còn lại báo "phù hợp với phân nhóm ngẫu nhiên".
- Giả thuyết 3 mới thử ở một dạng. Chưa thử lấy mẫu theo chuyển đổi (mua hàng), hoặc tỷ lệ giữ lại khác nhau giữa hai nhóm.
- Chỉ so được những đặc trưng có trong dữ liệu.
- Ở đoạn C và D, các đặc trưng không hoàn toàn thống nhất về một giá trị λ (p = 0,011 và 0,017).
- Phép chia giả chỉ dùng nhóm thử nên mỗi phần nhỏ hơn một chút so với hai nhóm thật.

Số liệu nằm trong `reports/results/a_*.csv`, tạo lại bằng `uv run python analysis/a_trustworthiness.py`.
