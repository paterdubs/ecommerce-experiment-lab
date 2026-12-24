# Xem kết quả sớm: được gì, mất gì

## Kết luận

1. **Đừng dừng thí nghiệm chỉ vì một ngày nào đó thấy "có ý nghĩa" với ngưỡng 1,96.** Khi hai nhóm không hề khác nhau, xem 14 lần và dừng ở lần đầu vượt ngưỡng sẽ báo động giả khoảng 22% số lần, thay vì 5%.
2. **Muốn xem sớm thì định biên dừng trước.** Khuyến nghị biên O'Brien-Fleming: báo động giả vẫn khoảng 5%, đổi lại phải chốt cỡ mẫu tối đa trước khi chạy.

## Bằng chứng 1: chia giả người dùng Criteo (A/A)

983.259 người thuộc nhóm chứng của đoạn A được chia ngẫu nhiên thành hai nhóm giả, 20.000 lần. **"Ngày" ở đây là giả:** mỗi "ngày" chỉ là một phần người chọn ngẫu nhiên. Dữ liệu Criteo không có cột thời gian.

Tỷ lệ báo động giả, dạng visit / chuyển đổi (%), sai số mô phỏng 95% khoảng ±0,6 điểm % ở cột "xem mọi lần" và ±0,3 ở các cột còn lại:

| Số lần xem | 1,96, xem mọi lần | Lý thuyết | 1,96, chỉ xem cuối | O'Brien-Fleming | Pocock |
|---:|---:|---:|---:|---:|---:|
| 7 | 16,7 / 16,8 | 16,6 | 5,1 / 4,9 | 5,1 / 4,8 | 5,2 / 5,0 |
| 14 | 22,3 / 21,8 | 22,0 | 4,9 / 4,8 | 5,1 / 4,8 | 5,2 / 4,9 |
| 28 | 26,7 / 28,0 | 27,5 | 4,7 / 5,1 | 4,9 / 5,3 | 5,1 / 5,1 |

## Bằng chứng 2: mốc thời gian thật của ASOS

99 cặp so sánh (một biến thể với nhóm chứng), chỉ số nhị phân, mốc thời gian thật. Đây là nguồn dữ liệu khác, không liên quan đến Criteo.

- **46** cặp từng có ý nghĩa ở ít nhất một mốc với 1,96; chỉ **26** cặp còn ý nghĩa ở mốc cuối. **20 cặp từng có ý nghĩa rồi mất.** Trong đó 15 cặp có "ý nghĩa" lần đầu khi chưa được nửa số người cuối cùng.
- Với biên O'Brien-Fleming, **27** cặp vượt biên (tức là được dừng). Trong đó 3 cặp không còn ý nghĩa với 1,96 nếu chạy tiếp đến cuối; ngược lại, 2 cặp có ý nghĩa với 1,96 ở cuối nhưng chưa bao giờ vượt biên.
- Không biết đáp án thật, nên **không thể gọi 20 cặp đó là báo động giả**.

## Cái giá của biên tuần tự (14 lần xem đều nhau, power 80%)

| | O'Brien-Fleming | Pocock |
|---|---:|---:|
| Cỡ mẫu tối đa so với chỉ xem một lần | +4,2% | +25,8% |
| Cỡ mẫu trung bình khi có đúng mức hiệu quả đã thiết kế, tính trên cỡ tối đa | 75% | 62% |
| Như trên, so với chỉ xem một lần | 79% | 78% |
| Khi không có hiệu quả, so với chỉ xem một lần | 103% | 122% |

Phải ước tính trước cỡ mẫu tối đa (cỡ mẫu một lần nhìn nhân hệ số tăng ở dòng đầu). Đặt sai thì biên không còn đúng nghĩa. Lịch xem không được chọn dựa trên kết quả đã thấy.

## Giới hạn

- 20.000 lần chia đều dùng cùng một tập người: đó là 20.000 cách phân nhóm, không phải 20.000 thí nghiệm trên người mới.
- Với ASOS, cỡ tối đa lấy bằng số người ở mốc cuối, thứ **chỉ biết sau khi thí nghiệm kết thúc**. Đây là dựng lại, không phải điều làm được lúc đang chạy.
- 6 cặp có dưới 5 mốc, gần như không có cơ hội "nhìn trộm"; chỉ xét 85 cặp có từ 14 mốc thì số vẫn gần như vậy (45, 25, 20, 26).
- Số liệu ASOS có chỗ bất thường. Một trong 20 cặp (thí nghiệm 162a38) chỉ vượt ngưỡng ở một mốc mà số người không tăng; nếu chỉ tính các mốc có thêm người thì còn 45 cặp từng có ý nghĩa và 19 cặp mất. 2 dòng phương sai bằng 0 bị loại.
- Các biến thể của cùng một thí nghiệm dùng chung nhóm chứng nên các cặp không độc lập.
- Ba chỉ số còn lại của ASOS không phải nhị phân và cộng dồn theo người, nên biên chỉ là xấp xỉ. Tính riêng từng chỉ số (94 cặp dùng được), số cặp từng có ý nghĩa rồi mất là 36, 32 và 31; không dùng làm kết luận chính.

Nguồn số: `c_aa.csv`, `c_design.csv`, `c_asos_summary.csv`, `c_asos_pairs.csv` (cùng thư mục).
