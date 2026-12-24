# Hiệu quả của quảng cáo trong bộ dữ liệu Criteo

## Kết luận

- **Quảng cáo làm tăng cả lượt vào trang (visit) và lượt mua (chuyển đổi)** trong đoạn A. Đoạn A **không đạt tiêu chí λ** (λ đo xem nhóm chứng có đủ những người "sẽ thấy quảng cáo" như nhóm thử không; 1 là đủ, đo được 0,962, khoảng 99% [0,925; 0,998]). Dấu dương giữ nguyên trong mọi kịch bản độ nhạy đã thử; độ lớn thì không.
- **So "người đã thấy" với "người chưa thấy" phóng đại hiệu quả**: ít nhất 3,5 lần với visit và 2,2 lần với chuyển đổi trong mọi kịch bản đã thử.
- **Không gộp 8 đoạn để báo hiệu quả.** Gộp lại, chênh lệch visit là 1,034 điểm %, gần 4 lần đoạn A (0,266, không đạt tiêu chí λ; độ nhạy 0,136 đến 0,266).
- **Dùng thông tin có từ trước khi bốc thăm giúp cần ít người hơn**: tới 28% với visit và 15% với chuyển đổi.

Mọi hiệu quả ở đây thuộc **bộ dữ liệu đã được lấy mẫu lại khi công bố**, không phải của chiến dịch quảng cáo thật. Bài báo gốc cho biết dữ liệu được lấy mẫu không đều theo kết quả, nên không suy ra được con số tuyệt đối của chiến dịch.

## 1. Đoạn A: ba con số khác nhau (không đạt tiêu chí λ)

**ITT** là chênh lệch giữa hai nhóm bốc thăm, tính trên mọi người. **CACE** là hiệu quả trên những người thật sự thấy quảng cáo (ITT chia cho tỷ lệ thấy, 2,63%). **So sánh ngây thơ** lấy người đã thấy trừ người chưa thấy (gồm cả nhóm chứng). Trong ngoặc vuông là khoảng 95%.

| Đoạn A (không đạt tiêu chí λ) | Visit | Chuyển đổi |
|---|---|---|
| Nhóm thử, n = 5.571.799 | 2,50% [2,49; 2,52] | 0,476% [0,470; 0,482] |
| Nhóm chứng, n = 983.259 | 2,24% [2,21; 2,26] | 0,345% [0,333; 0,356] |
| ITT, điểm % | 0,266 [0,234; 0,298] | 0,131 [0,118; 0,144] |
| — độ nhạy | 0,136 đến 0,266 | 0,067 đến 0,131 |
| Tăng tương đối | 11,9% [10,4; 13,5] | 38,1% [33,3; 43,1] |
| — độ nhạy | 9,3% đến 12,1% | 33,3% đến 38,3% |
| CACE, điểm % | 10,11 [8,90; 11,32] | 4,99 [4,50; 5,47] |
| — độ nhạy | 6,28 đến 10,11 | 3,07 đến 4,99 |
| Ngây thơ, điểm % | 35,44 [35,20; 35,69] | 10,98 [10,82; 11,14] |
| Ngây thơ gấp CACE | 3,5 lần (3,5 đến 4,4) | 2,2 lần (2,2 đến 2,4) |

**Vì sao ngây thơ lệch.** Người thấy quảng cáo không được chọn ngẫu nhiên: họ vốn đã hay vào trang. Ước tính nếu không có quảng cáo, họ vẫn visit ở mức 27,0% (độ nhạy 16,5% đến 29,0%; đoạn A không đạt tiêu chí λ), trong khi cả nhóm chứng chỉ 2,24%, tức khoảng 12 lần. Ngây thơ tính cả sự khác biệt có sẵn đó vào công của quảng cáo.

CACE giả định: bốc thăm ngẫu nhiên; việc được chọn chỉ tác động qua việc thấy quảng cáo; nhóm chứng không thấy quảng cáo (đo được: không ai).

## 2. Độ nhạy: nếu chỗ lệch λ là thật

Hai kịch bản đều là **giả thuyết**, cho đoạn A (không đạt tiêu chí λ). Số là ước lượng điểm, không phải khoảng tin cậy; chưa thử cả hai cùng lúc. **a:** nhóm chứng thiếu một phần người sẽ thấy quảng cáo. **b:** khi công bố, người không visit bị bớt nhiều hơn ở cả hai nhóm, nên ta tính mỗi người đó w lần.

| Kịch bản | λ | ITT visit / chuyển đổi (điểm %) | CACE visit / chuyển đổi (điểm %) |
|---|---:|---|---|
| Như đã đo (λ coi là 1, w = 1) | 1 | 0,266 / 0,131 | 10,11 / 4,99 |
| a, cận trên khoảng 99% | 0,998 | 0,265 / 0,131 | 10,06 / 4,97 |
| a, λ ước lượng | 0,962 | 0,240 / 0,125 | 9,12 / 4,75 |
| a, cận dưới khoảng 99% | 0,925 | 0,214 / 0,119 | 8,11 / 4,51 |
| b, w = 1,33 | 0,989 | 0,202 / 0,099 | 8,41 / 4,13 |
| b, w = 1,5 | 1,001 | 0,180 / 0,088 | 7,75 / 3,80 |
| b, w = 2 | 1,026 | 0,136 / 0,067 | 6,28 / 3,07 |

- Theo kịch bản a, hiệu quả chỉ biến mất khi λ xuống tới 0,71 (visit) hoặc 0,54 (chuyển đổi), thấp hơn nhiều so với khoảng đo được.
- Theo kịch bản b, số tuyệt đối giảm mạnh, còn tăng tương đối và mức phóng đại gần như không đổi. Bằng chứng cho b yếu: w chọn sau khi xem số, và độ cân bằng chỉ cải thiện ít (chênh lệch đặc trưng lớn nhất giữa hai nhóm, tính theo độ lệch chuẩn, giảm từ 0,0032 xuống 0,0018 ở w = 1,33).

## 3. Cần ít người hơn nhờ thông tin có từ trước

Đoạn A (không đạt tiêu chí λ). **CUPED** trừ đi phần dao động đoán được từ một đặc trưng; **hồi quy Lin** dùng cả 12, riêng cho từng nhóm. Đặc trưng cho CUPED được chọn theo quy tắc đặt trước: tương quan lớn nhất với kết quả trong nhóm chứng (visit: f9, chuyển đổi: f11). Quy tắc không nhìn hiệu quả, nhưng vẫn chọn trên chính dữ liệu này.

| Cách (ITT, điểm %, khoảng 95%) | Visit | Tiết kiệm người | Chuyển đổi | Tiết kiệm người |
|---|---|---:|---|---:|
| Không hiệu chỉnh | 0,266 [0,234; 0,298] | 0% | 0,131 [0,118; 0,144] | 0% |
| CUPED | 0,266 [0,238; 0,293] | 26% | 0,128 [0,116; 0,140] | 12% |
| Lin | 0,263 [0,236; 0,290] | 28% | 0,128 [0,116; 0,140] | 15% |
| Độ nhạy của ITT không hiệu chỉnh | 0,136 đến 0,266 | | 0,067 đến 0,131 | |

"Tiết kiệm 28%" là đạt cùng độ chính xác với 72% số người. Giảm phương sai **không sửa được lệch** do nhóm chứng thiếu người hay do lấy mẫu theo kết quả.

## 4. Nếu gộp cả 8 đoạn

| Visit, điểm % (khoảng 95%) | Chênh lệch giữa hai nhóm | Được đọc là |
|---|---|---|
| A | 0,266 [0,234; 0,298] | hiệu quả, không đạt tiêu chí λ; độ nhạy 0,136 đến 0,266 |
| B, C, D, H | 1,213 đến 2,608 | chênh lệch, không phải hiệu quả |
| E, F, G | 0,013 đến 0,037 | không phân biệt được |
| Gộp 8 đoạn | 1,034 [1,006; 1,063] | chênh lệch, không phải hiệu quả |

- Số gộp chính là trung bình các đoạn theo số người. B, C, D, H chiếm 47% số người nhưng góp 0,908 trong 1,034 điểm %. Phần lớn con số gộp đến từ các đoạn mà hai nhóm không giống nhau, và không tách được trong đó bao nhiêu là hiệu quả thật.
- Hiệu chỉnh Lin kéo số gộp từ 1,034 xuống 0,773 (giảm 25%), còn ở đoạn A (không đạt tiêu chí λ; độ nhạy của ITT 0,136 đến 0,266) chỉ từ 0,266 xuống 0,263. Ước lượng nhảy mạnh khi hiệu chỉnh là dấu hiệu hai nhóm không cân bằng. 0,773 vẫn không phải hiệu quả.
- Ở B, C, D, H, CACE gần bằng ngây thơ (tỷ số ngây thơ/CACE từ 0,93 đến 1,01). Đây **không** phải bằng chứng ngây thơ đúng. Đó là điều tự xảy ra khi nhóm chứng thiếu hẳn người sẽ thấy quảng cáo: cả hai cùng sai.

## Giới hạn

- Nguyên nhân lệch chưa được chứng minh.
- Bộ dữ liệu không có mã người dùng; các dòng trùng nhau hoàn toàn được giữ nguyên, khoảng tin cậy coi mỗi dòng là một người.

Số liệu: `reports/results/b_*.csv` (λ và thống kê cân bằng: `a_lambda.csv`, `a_reweighted_lambda.csv`, `a_balance.csv`). Tạo lại bằng `uv run python analysis/b_effects.py`.
