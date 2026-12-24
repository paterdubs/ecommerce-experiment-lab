# Phương pháp

Mỗi phương pháp gồm: công thức, vì sao đúng, giả định, đã kiểm thế nào, khi nào không dùng được. Công thức ở đây viết theo mã trong `src/explab/stats/`, `src/explab/decision.py` và, cho phễu (mục 12–14), `sql/ga4/` cùng `analysis/d_*.py`.

Số kiểm chứng của thư viện lấy từ [reports/validation.md](../reports/validation.md) và `reports/results/validation_checks.csv`; số của phễu lấy từ `reports/results/d_*.csv` và `ga4_control.csv`. "Độ phủ" là tỷ lệ lượt mô phỏng mà khoảng 95% chứa đáp án đúng; "sai lầm loại I" là tỷ lệ báo "có khác biệt" khi thật ra không có.

Ký hiệu: T là nhóm thử, C là nhóm chứng, E là người trong nhóm thử đã thấy quảng cáo, U là người trong nhóm thử chưa thấy, $n$ là số người, $z_q$ là điểm có xác suất đuôi trên bằng $q$.

## Ba quy ước khác thư viện quen dùng

1. **p-value của hai tỷ lệ dùng phương sai không gộp**, để p và khoảng tin cậy luôn cùng kết luận. statsmodels mặc định gộp.
2. **Công suất chỉ tính một đuôi**, phía cùng chiều với hiệu quả thật.
3. **Sai số của hồi quy Lin là OLS cổ điển khớp riêng từng nhóm** (cộng phần do trung bình được ước lượng), không phải sandwich như Lin (2013).

Ngoài ra, so hai tỷ lệ chia phương sai cho $n$, còn ITT dùng phương sai mẫu chia $n-1$. Chênh nhau cỡ $1/(2n)$ ở sai số chuẩn.

## 1. SRM: số người mỗi nhóm có đúng tỷ lệ không

$$\chi^2=\sum_{g}\frac{(n_g-E_g)^2}{E_g},\qquad p=P(\chi^2_{k-1} \gt \chi^2)$$

$E_g$ là số người theo tỷ lệ định trước. Báo lệch khi $p \lt 0{,}001$. Với hai nhóm và có $E_g \lt 5$, dùng kiểm định nhị thức chính xác.

**Vì sao đúng.** Nếu mỗi người được chia độc lập theo đúng tỷ lệ, số người mỗi nhóm chỉ dao động quanh $E_g$ theo may rủi. Lệch quá mức đó thường do lỗi chia nhóm hoặc ghi số liệu. Ngưỡng thấp vì phép kiểm được lặp ở mọi thí nghiệm.

**Giả định.** Người được chia độc lập; tỷ lệ thiết kế là số biết trước, không suy từ dữ liệu.

**Đã kiểm.** Khớp scipy `chisquare`, sai lệch tương đối 0.

**Không dùng được khi.** Muốn biết hai nhóm có giống nhau không: SRM chỉ nhìn số người. Ở Criteo, cả 8 đoạn đạt SRM (p từ 0,995 trở lên) trong khi 4 đoạn lệch đặc trưng. Dữ liệu đã lấy mẫu lại về đúng tỷ lệ thì SRM không còn ý nghĩa. Với ASOS, tỷ lệ thiết kế không được công bố nên chỉ nói được "nghi lệch nếu thiết kế là 50/50".

## 2. Cân bằng đặc trưng

$$\mathrm{SMD}_j=\frac{\bar x_{T,j}-\bar x_{C,j}}{\sqrt{(s^2_{T,j}+s^2_{C,j})/2}},\qquad Q=d^\top V^{-1}d,\quad V=\frac{S_T}{n_T}+\frac{S_C}{n_C}$$

$d$ là vector chênh lệch trung bình, $S$ là ma trận hiệp phương sai. $Q$ xấp xỉ $\chi^2$ với số bậc tự do bằng hạng của $V$ (cột hằng hoặc trùng tuyến tính bị bỏ). Khoảng của SMD coi độ lệch chuẩn gộp là đã biết.

**Vì sao đúng.** Bốc thăm ngẫu nhiên làm mọi đặc trưng có từ trước phân bố như nhau ở hai nhóm. SMD đo độ lệch không phụ thuộc đơn vị; $Q$ xét cả 12 đặc trưng cùng tương quan giữa chúng.

**Tham chiếu chia giả.** Với hàng triệu người, lệch rất nhỏ cũng cho p nhỏ, nên cần biết "ngẫu nhiên thật" trông thế nào. Báo cáo Criteo lấy riêng nhóm thử của mỗi đoạn, chia ngẫu nhiên 85/15, lặp 200 lần. Thư viện còn có `max_smd_reference`, lấy mẫu từ phân phối chuẩn gần đúng của các SMD.

**Giả định.** Đặc trưng có trước khi chia nhóm; người độc lập; nhóm đủ lớn.

**Đã kiểm.** SMD và $Q$ khớp công thức viết lại, sai lệch tương đối lớn nhất 3,0e-14. `max_smd_reference` **chưa được kiểm** trong bộ kiểm chứng.

**Số đo.** SMD lớn nhất: A 0,0032 (p = 0,038; 6 trên 200 lần chia giả lớn bằng hoặc hơn); B 0,055, C 0,130, D 0,085, H 0,087 (không lần chia giả nào đạt tới).

**Không dùng được khi.** Đặc trưng bị tác động bởi chính thí nghiệm. Cân bằng ở các đặc trưng quan sát được không nói gì về đặc trưng không có trong dữ liệu.

## 3. λ: nhóm chứng có thiếu người "sẽ thấy quảng cáo" không

Cho từng đặc trưng $j$:

$$\lambda_j=\frac{n_U(\bar x_{C,j}-\bar x_{U,j})}{n_E(\bar x_{E,j}-\bar x_{C,j})}$$

**Vì sao đúng.** Bốc thăm đúng thì nhóm chứng chứa cùng tỷ lệ người "sẽ thấy" như nhóm thử, nên C giống U và E trộn lại: $\lambda=1$. Nếu C thiếu hẳn những người đó thì C giống U: $\lambda=0$. Nếu chỉ thiếu một phần $f$ thì $\lambda=1-f$.

**Gộp đặc trưng.** Mã không lấy trung bình các $\lambda_j$. Với $p=n_E/(n_E+n_U)$, đặt

$$g(\lambda)=g_0-\lambda h,\quad g_0=(1-p)(\bar x_C-\bar x_U),\quad h=p(\bar x_E-\bar x_C),\quad S(\lambda)=g^\top \mathrm{Var}(g)^{-1}g$$

$\mathrm{Var}(g)$ tính cả sai số của ba nhóm và của $p$. Ước lượng điểm là $\lambda$ làm $S$ nhỏ nhất. Khoảng tin cậy là tập các $\lambda$ không bị bác bỏ bởi phép kiểm tỷ số hợp lý có điều kiện (CLR, Moreira 2003; Kleibergen 2005). Cách này vẫn đúng khi mẫu số yếu (ít người thấy quảng cáo), lúc đó khoảng có thể rộng vô hạn hoặc gồm hai tia. Với một đặc trưng, nó trở thành khoảng Fieller.

**Luật chẩn đoán** (dùng khoảng 99%, để thí nghiệm đúng ít bị báo oan):

| Khoảng 99% | Kết quả |
|---|---|
| Chứa 1, không chứa 0 | phù hợp với phân nhóm ngẫu nhiên |
| Chứa 0, không chứa 1 | nhóm chứng thiếu người sẽ thấy |
| Không chứa cả hai | bất thường |
| Chứa cả hai, hoặc E, U hay C dưới 30 người | không phân biệt được |

Thống kê "mọi đặc trưng cùng một $\lambda$" được báo nhưng **không tham gia** luật chẩn đoán, vì có thể rất yếu.

**Giả định.** Đặc trưng có trước khi chia; nhóm chứng không ai thấy quảng cáo; nhóm đủ lớn để trung bình xấp xỉ chuẩn.

**Đã kiểm.** Ước lượng viết lại độc lập chênh ước lượng điểm lớn nhất 7,3e-07 ở các đoạn A, B, C, D, H. Mô phỏng 12 trường hợp, mỗi trường hợp 200 lượt: **2 trường hợp không đạt** ngưỡng 95%. Lấy mẫu theo nhãn (bộ sinh viết riêng, 2% thấy) chỉ đúng 67%, phần còn lại báo "phù hợp"; mẫu 20.000 người trả "không phân biệt được" 77,5%.

**Không dùng được khi.** Gần như không ai thấy quảng cáo (đoạn E, F, G). "Phù hợp" chỉ nghĩa là chưa thấy dấu hiệu lệch, không phải bằng chứng là không lệch. λ cũng không cho biết **vì sao** lệch.

## 4. So hai tỷ lệ

$$d=p_T-p_C,\quad SE=\sqrt{\frac{p_C(1-p_C)}{n_C}+\frac{p_T(1-p_T)}{n_T}},\quad d\pm z_{\alpha/2}\ SE,\quad p=2\ P(Z \gt |d/SE|)$$

Mức tăng tương đối $p_T/p_C-1$ có khoảng tính trên thang log:

$$\exp\left(\ln\frac{p_T}{p_C}\pm z_{\alpha/2}\sqrt{\frac{1-p_T}{x_T}+\frac{1-p_C}{x_C}}\right)-1$$

$x$ là số người chuyển đổi.

**Vì sao đúng.** Mỗi tỷ lệ là trung bình của nhiều người độc lập nên gần chuẩn. Tỷ số không thể dưới 0, và log của nó gần chuẩn hơn chính nó.

**Giả định.** Phân nhóm ngẫu nhiên, mỗi người một lần, đơn vị phân tích trùng đơn vị chia nhóm.

**Đã kiểm.** Khoảng khớp statsmodels (hiệu: 0; tương đối: 5,9e-16); z và p khớp sau quy đổi (1,4e-15). Độ phủ: hiệu 95,00% đến 95,25%, tương đối 95,12% đến 95,28%.

**Không dùng được khi.** Một ô dưới 10 người (mã vẫn tính nhưng gắn cảnh báo); đã xem nhiều lần (p khi đó chỉ là p danh nghĩa, xem mục 9); nhiều dòng của cùng một người (xem mục 8).

## 5. Cỡ mẫu, MDE và công suất

MDE là mức thay đổi nhỏ nhất muốn phát hiện, chọn trước theo lý do kinh doanh. Với $k=n_T/n_C$ và $\delta=p_T-p_C$:

$$n_C=I\cdot\frac{(z_{\alpha/2}+z_{\beta})^2}{\delta^2}\left[p_C(1-p_C)+\frac{p_T(1-p_T)}{k}\right],\qquad n_T=k\ n_C$$

$1-\beta$ là công suất, $I$ là hệ số tăng cỡ mẫu do xem nhiều lần (1 nếu xem một lần). Cả hai cỡ làm tròn lên. Số tuần = tổng người / người mỗi ngày / 7, làm tròn lên.

Công suất: $P\left(Z \gt z_{\alpha/2}-|\delta|/SE\right)$. MDE: nghiệm số của $|\delta|=(z_{\alpha/2}+z_{\beta})\ SE(\delta)$, vì $p_T$ nằm cả trong $SE$.

**Vì sao đúng.** Công thức đảo ngược đúng phép kiểm ở mục 4: chọn $n$ để hiệu quả thật lớn hơn ngưỡng ý nghĩa với xác suất bằng công suất.

**Giả định.** Tỷ lệ nền không đổi trong lúc chạy; người độc lập; nhóm đủ lớn.

**Đã kiểm.** Cỡ mẫu khớp statsmodels (2,2e-15), công suất khớp sau quy đổi (1,1e-15), MDE khớp nghiệm giải độc lập (8,8e-13). Công suất mô phỏng ở mức thư viện tính cho 80%: 79,83% đến 80,05%.

**Không dùng được khi.** Chỉ số không phải tỷ lệ; tỷ lệ rất hiếm; phân nhóm theo người nhưng đo theo phiên mà không nhân hệ số thiết kế (mục 14). Không tính "công suất" từ hiệu quả quan sát được: nó chỉ nhắc lại kết quả.

## 6. ITT và CACE

$$\mathrm{ITT}=\bar Y_T-\bar Y_C,\qquad \mathrm{CACE}=\frac{\bar Y_T-\bar Y_C}{\bar E_T-\bar E_C}=\frac{\mathrm{ITT}}{d_E}$$

$SE(\mathrm{ITT})=\sqrt{s^2_T/n_T+s^2_C/n_C}$. Với CACE dùng delta method, $V=S_T/n_T+S_C/n_C$ của cặp (Y, E):

$$\mathrm{Var}(\mathrm{CACE})\approx\frac{V_{yy}-2\ \mathrm{CACE}\ V_{ye}+\mathrm{CACE}^2V_{ee}}{d_E^2}$$

**Vì sao đúng.** ITT so hai nhóm do bốc thăm tạo ra nên không lệch. Nếu được chọn chỉ tác động qua việc thấy quảng cáo, toàn bộ ITT đến từ những người thấy, nên chia cho tỷ lệ thấy ra hiệu quả trên họ. So "đã thấy" với "chưa thấy" thì không: việc thấy xảy ra sau khi chia và phụ thuộc vào con người.

**Giả định của CACE.** Phân nhóm ngẫu nhiên; việc được chọn chỉ ảnh hưởng kết quả qua việc thấy; không ai thấy chỉ vì ở nhóm chứng; người độc lập.

**Đã kiểm.** ITT khớp statsmodels (5,6e-15), CACE khớp `IV2SLS` (3,0e-12), sai số CACE khớp công thức viết lại. Độ phủ: ITT 95,06% đến 95,10%, CACE 95,02% đến 95,05%.

**Số đo, đoạn A (không đạt tiêu chí λ), lượt vào trang, điểm %.** ITT 0,266 [0,234; 0,298], độ nhạy 0,136 đến 0,266. CACE 10,11 [8,90; 11,32], độ nhạy 6,28 đến 10,11. Độ nhạy không phải khoảng tin cậy.

**Không dùng được khi.** Quá ít người thấy: mã không trả sai số khi $F=d_E^2/\mathrm{Var}(d_E) \lt 10$. Phân nhóm không ngẫu nhiên (đoạn B, C, D, H): tỷ số vẫn tính được nhưng chỉ là tỷ số của hai chênh lệch.

## 7. Giảm phương sai: CUPED và hồi quy Lin

**CUPED**, một đặc trưng $x$ có từ trước:

$$\hat\delta=d_y-\theta d_x,\quad \theta=\frac{(n_T-1)S_{T,xy}+(n_C-1)S_{C,xy}}{(n_T-1)S_{T,xx}+(n_C-1)S_{C,xx}},\quad SE^2=\sum_{g}\frac{S_{g,yy}-2\theta S_{g,xy}+\theta^2S_{g,xx}}{n_g}$$

$\theta$ là hệ số góc trong từng nhóm, nên hiệu quả không lọt vào nó. $SE$ coi $\theta$ cố định.

**Lin**, nhiều đặc trưng: hồi quy riêng từng nhóm $b_g=S_{g,xx}^{-1}S_{g,xy}$, rồi dự đoán tại trung bình chung $\bar x$:

$$\hat\delta=\mu_T-\mu_C,\quad \mu_g=\bar y_g-b_g^\top(\bar x_g-\bar x),\quad SE=\sqrt{V_{\text{fixed}}+V_{\text{mean}}}$$

$$V_{\text{fixed}}=\sum_g s^2_g\left[\frac1{n_g}+(\bar x-\bar x_g)^\top\big((n_g-1)S_{g,xx}\big)^{-1}(\bar x-\bar x_g)\right],\quad V_{\text{mean}}=\frac{(b_T-b_C)^\top S_{xx}(b_T-b_C)}{n}$$

**Vì sao đúng.** Đặc trưng có trước khi chia nên $E[d_x]=0$: trừ đi phần dao động đoán được từ $x$ bỏ nhiễu mà không bỏ hiệu quả. Hồi quy riêng từng nhóm cho phép quan hệ giữa $x$ và kết quả khác nhau ở hai nhóm.

**Giả định.** Đặc trưng có trước khi chia (mã từ chối `treatment`, `exposure`, `visit`, `conversion`; cột khác thì tin người gọi); phân nhóm ngẫu nhiên; nhóm lớn so với số đặc trưng.

**Đã kiểm.** CUPED khớp công thức viết lại (1,1e-14); ước lượng Lin khớp statsmodels OLS có tương tác (1,7e-13); sai số (trung bình cố định) khớp OLS riêng từng nhóm (6,5e-16). Độ phủ 94,92% đến 95,25%. So với sandwich HC2, sai số chênh tối đa 1,5% trên lưới kiểm.

**Số đo, đoạn A (không đạt tiêu chí λ; độ nhạy của ITT không hiệu chỉnh: 0,136 đến 0,266 điểm % visit).** Giảm phương sai visit: CUPED 26%, Lin 28%; chuyển đổi: 12% và 15%. Đặc trưng CUPED chọn theo quy tắc định trước (tương quan lớn nhất trong nhóm chứng), trên chính dữ liệu này.

**Không dùng được khi.** Hai nhóm không cân bằng: hiệu chỉnh không biến so sánh thành nhân quả, và sai số cổ điển có thể khác xa sai số robust. Ước lượng nhảy mạnh khi hiệu chỉnh là dấu hiệu cảnh báo. Hiệu chỉnh cũng không sửa lệch do lấy mẫu theo kết quả.

## 8. Delta method cho chỉ số tỷ lệ

Ví dụ "phiên có mua / tổng phiên" khi chia theo người. Người $i$ có $s_i$ phiên, $x_i$ phiên có mua:

$$R=\frac{\sum x_i}{\sum s_i},\qquad \widehat{\mathrm{Var}}(R)=\frac{\widehat{\mathrm{Var}}(x_i-Rs_i)}{n\ \bar s^2}$$

Hiệu hai nhóm có $SE=\sqrt{\mathrm{Var}(R_T)+\mathrm{Var}(R_C)}$.

**Vì sao đúng.** Các phiên của một người không độc lập, còn các người thì có. Khai triển bậc nhất biến tỷ số thành trung bình của một đại lượng mỗi người, rồi tính phương sai như trung bình thường.

**Giả định.** Người độc lập và được chia ngẫu nhiên; nhiều người mỗi nhóm; ai cũng có ít nhất một phiên.

**Đã kiểm.** Khớp sai số theo cụm CR1 của statsmodels (8,2e-14). Độ phủ 94,86% đến 95,05%. Sai lầm loại I (10.000 người, 4 phiên mỗi người, tỷ lệ tăng theo số phiên): delta 5,12%, coi phiên độc lập 18,99%. Cấu hình 2 phiên, tỷ lệ gần đều: 5,17% và 6,29%. Đây là mô phỏng; phép đo trên người thật của GA4 ở mục 13.

**Không dùng được khi.** Thử nghiệm làm đổi chính số phiên; vài người có số phiên cực lớn (bot). $R$ là trung bình theo phiên, khác "tỷ lệ trung bình mỗi người".

## 9. Xem nhiều lần: alpha spending (Lan-DeMets)

$t$ là phần cỡ mẫu tối đa đã có. Tổng sai lầm được dùng đến lúc đó:

$$\text{O'Brien-Fleming: }\alpha(t)=4\left[1-\Phi\left(\frac{z_{\alpha/4}}{\sqrt t}\right)\right],\qquad \text{Pocock: }\alpha(t)=\alpha\ln\big(1+(e-1)t\big)$$

Ở đây $z_{\alpha/4}$ là điểm đuôi trên $\alpha/4$. Biên $c_k$ tìm lần lượt sao cho

$$P(|Z_1| \lt c_1,\dots,|Z_{k-1}| \lt c_{k-1},\ |Z_k|\ge c_k)=\alpha(t_k)-\alpha(t_{k-1})$$

bằng tích phân số đệ quy (Armitage, McPherson, Rowe 1969), chặn trên ở $c=10$. Khoảng lặp: $\hat\delta\pm c_k\ SE$. p-value vẫn là p của một lần nhìn, không so được với $\alpha$.

**Vì sao đúng.** Các biến cố "vượt biên lần đầu ở lần $k$" rời nhau, nên xác suất cộng lại đúng bằng phần $\alpha$ đã dùng, không quá $\alpha$. O'Brien-Fleming gần như không tiêu $\alpha$ lúc đầu, nên biên cuối vẫn gần 1,96.

**Giả định.** Thống kê chuẩn với số gia độc lập; cỡ mẫu tối đa định trước; lịch xem không chọn theo kết quả đã thấy.

**Đã kiểm.** Biên 5 lần nhìn lệch giá trị công bố (vignette gói R `ldbounds`) 1,1e-04. Sai lầm loại I mô phỏng 200.000 lượt: 4,90% đến 5,02% (gồm Pocock 14 lần: 4,95%). Khoảng lặp phủ đồng thời 95,05% (5 lần), 95,20% (14 lần). Trên người dùng thật chia giả, 14 lần nhìn: 1,96 cho 22,3% và 21,8%; O'Brien-Fleming cho 5,1% và 4,8%.

**Cái giá (14 lần, công suất 80%).** Cỡ mẫu tối đa tăng 4,2% (Pocock 25,8%).

**Hai quy tắc khi dựng lại trên ASOS** (`analysis/c_asos.py`). Phần thông tin $t$ của một mốc là số người hai nhóm tại mốc đó chia cho số người ở mốc dùng được cuối cùng.

- **Mốc nào vào biên.** Một mốc chỉ được tính là một lần xem khi $t$ tăng ít nhất 1e-4 so với mốc được giữ liền trước và không quá 0,9999; mốc cuối luôn được giữ, với $t=1$. Vì vậy các mốc không thêm người, thêm quá ít, hoặc số người giảm bị bỏ khỏi biên: 269 mốc ở chỉ số nhị phân.
- **Hai ngưỡng đếm trên hai tập mốc khác nhau.** Ngưỡng 1,96 đếm trên mọi mốc dùng được, như người mở bảng số bất cứ lúc nào. Biên O'Brien-Fleming chỉ đếm trên các mốc được giữ. Đếm 1,96 trên đúng các mốc được giữ (cột `new_data_*` của `c_asos_summary.csv`) cho 45 cặp từng có ý nghĩa và 19 cặp mất, thay vì 46 và 20.

**Không dùng được khi.** Chỉ số cộng dồn theo từng người theo thời gian (số gia không độc lập), như ba chỉ số không nhị phân của ASOS: biên chỉ là xấp xỉ. Đã vượt cỡ mẫu tối đa. Thư viện còn có biên mSPRT để so sánh; nó chưa được kiểm chứng và không dùng trong công cụ kết luận.

## 10. Luật kết luận 5 bước

Chỉ số là một tỷ lệ, **càng cao càng tốt**. MDE là mức tăng nhỏ nhất đáng tung. Xét lần lượt, dừng ở điều kiện đúng đầu tiên:

1. p của SRM < 0,001: **không dùng kết quả**.
2. Cận trên của khoảng hiệu < 0: **không tung**, đang gây hại.
3. Cận dưới > 0: **tung được** (ghi chú nếu cận dưới còn nhỏ hơn MDE).
4. Cận trên < MDE: **không tung**, lợi quá nhỏ.
5. Còn lại: **chưa đủ bằng chứng**, kèm số người còn thiếu.

Chi tiết theo mã:

- Khoảng là $d\pm c\ SE$ ở mục 4; $c=1{,}96$ khi xem một lần, $c=c_k$ O'Brien-Fleming khi xem nhiều lần (giả định các lần xem cách đều).
- Không tính được khoảng (không có biến động) thì trả "chưa đủ bằng chứng" ngay sau bước 1.
- MDE tương đối được đổi ra điểm % bằng tỷ lệ nhóm chứng đo được; nhóm chứng không ai chuyển đổi thì bỏ qua bước 4.
- Số người thiếu dùng công thức mục 5 với tỷ lệ nền đo được và công suất 80%, trừ số đã có. Không bao giờ dùng hiệu quả quan sát được.

**Vì sao đúng.** Thứ tự đặt độ tin cậy của dữ liệu trước độ lớn hiệu quả, và phân biệt "lợi quá nhỏ" với "chưa biết".

**Đã kiểm.** Khi không có hiệu quả, tổng tỷ lệ kết luận "tung được" hoặc "đang gây hại" là 4,99% đến 5,17% (20.000 lượt mỗi cấu hình, xem 1 hoặc 14 lần, chia 50/50 hoặc 85/15).

**Không dùng được khi.** Chỉ số càng thấp càng tốt, hoặc không phải tỷ lệ theo người. Nhóm lệch cỡ và ít chuyển đổi làm một trong hai kết luận sai xuất hiện nhiều hơn 2,5% (mã hiện cảnh báo). Qua bước 1 chưa có nghĩa là hai nhóm giống nhau.

## 11. Độ nhạy theo λ và theo trọng số nhãn

Áp cho đoạn A (không đạt tiêu chí λ). Cả hai là **giả thuyết**; kết quả là ước lượng điểm, không phải khoảng tin cậy; chưa thử đồng thời.

**a. Nhóm chứng thiếu một phần người sẽ thấy** (chỉ giữ tỷ lệ $\lambda$ của họ). Với $p$ là tỷ lệ thấy trong nhóm thử, $y_E,y_U$ là tỷ lệ kết quả của E và U, $y_{0E}$ là tỷ lệ của người sẽ thấy khi không có quảng cáo:

$$y_C=\frac{(1-p)\ y_U+\lambda p\ y_{0E}}{1-p+\lambda p}$$

Giải ra $y_{0E}$, rồi $\mathrm{CACE}=y_E-y_{0E}$ và $\mathrm{ITT}=p\cdot\mathrm{CACE}$. Thử $\lambda$ = 1, ước lượng 0,962, và hai cận khoảng 99% (0,925; 0,998). Giả định thêm: người thiếu và người còn lại có cùng $y_{0E}$.

**b. Người không vào trang bị bớt khi công bố**, như nhau ở hai nhóm. Đếm mỗi người đó $w$ lần: tỷ lệ = sự kiện / (người có visit + $w$ × người không visit), tính lại mọi đại lượng. Trọng số $w$ **chọn sau khi xem số**.

| Đoạn A (không đạt tiêu chí λ), ITT, điểm % | Visit | Chuyển đổi |
|---|---|---|
| Khoảng độ nhạy của cả hai kịch bản | 0,136 đến 0,266 | 0,067 đến 0,131 |

**Đã kiểm.** Tại $\lambda=1$ và $w=1$, hai công thức trả lại ước lượng thường. Kết quả đầy đủ: `reports/results/b_sensitivity_control.csv`, `b_sensitivity_sampling.csv`.

**Cho thấy gì.** Dấu dương giữ ở mọi kịch bản đã thử; độ lớn thì không. Với đoạn B, C, D, H, thử khoảng 800 trọng số không trọng số nào làm đặc trưng f3 cân bằng.

**Không dùng được khi.** Nguyên nhân lệch thuộc dạng khác (ví dụ lấy mẫu theo chuyển đổi, hoặc khác nhau giữa hai nhóm): các khoảng này không bao phủ.

## 12. Phễu mua hàng: phễu đóng và phễu mở

Một **phiên** (lượt ghé) là một cặp (mã trình duyệt, mã phiên). Năm bước: vào trang, xem sản phẩm, thêm giỏ, bắt đầu thanh toán, mua.

**Phễu đóng.** $T_k$ là tập thời điểm của hành động bước $k$ trong phiên:

$$t_1=\min T_1,\qquad t_k=\min\lbrace t\in T_k : t\ge t_{k-1}\rbrace$$

Phiên tới bước $k$ nếu tìm được đủ $t_1$ đến $t_k$. Hai thời điểm bằng nhau được tính là đúng thứ tự. Với $N_k$ là số phiên tới bước $k$:

$$r_k=\frac{N_{k+1}}{N_k},\qquad L_k=N_k-N_{k+1}$$

$r_k$ là tỷ lệ đi tiếp, $L_k$ là số phiên mất.

**Phễu mở.** Chỉ hỏi phiên có hành động đó hay không, không xét bước trước. Tỷ lệ là số phiên có hành động chia cho **mọi** phiên.

**Vì sao đúng.** Phễu đóng trả lời "ai đi từ bước này sang bước sau": tử số là tập con của mẫu số, nên tỷ lệ nằm giữa 0 và 1. Các bước của phễu mở không lồng nhau, nên chia bước này cho bước kia không phải tỷ lệ đi tiếp.

**Chọn bước để thử.** Trong các bước mà người dùng đã xem sản phẩm, lấy bước có $L_k$ lớn nhất ở kỳ chính theo phễu đóng. Tiêu chí được ghi sau khi đã thấy số tổng từng bước. Đếm số phiên mất vốn ưu tiên bước đứng trước.

**Giả định.** Hành động được ghi đủ và đúng giờ; một mã trình duyệt là một người; việc mua được xét trong cùng một phiên.

**Đã kiểm.**

- Truy vấn trong `sql/ga4/` được dịch sang DuckDB, chạy trên dữ liệu nhỏ tự tạo, so với đáp án viết sẵn và với quy tắc phiên viết lại bằng Python (`tests/test_ga4_sql.py`). Phép này không chứng minh BigQuery chạy giống hệt; cùng dữ liệu đó có bộ test chạy trên BigQuery thật, cần tài khoản và không nằm trong CI.
- 15 số kiểm soát trên toàn bộ mẫu, mỗi số tính bằng hai truy vấn viết độc lập, đều khớp. `explab ga4 extract` không ghi file nếu bảng trích cộng lại không ra các số này.
- Lựa chọn bước được thử với cách giải thích khác: bước xem → thêm giỏ mất nhiều nhất (trong ba bước được xét) ở 67 trên 67 ngày; bỏ người có hơn 5 phiên vẫn mất 39.046 phiên, bước đứng nhì 9.126; phải có 15.413 phiên thêm giỏ bị ghi thiếu mới đổi lựa chọn, trong khi kỳ chính chỉ ghi 14.290; 8 trên 8 nhóm thiết bị và kênh chọn cùng bước.

**Số đo (mô tả, không nhân quả), kỳ 26/11/2020–31/01/2021, phễu đóng.** Xem → thêm giỏ 26,3% [25,9; 26,7] trên 54.315 phiên xem (44.217 người), mất 40.025 phiên.

**Không dùng được khi.** Hành động không được ghi (từ 01 đến 25/11 chỉ 602 phiên đi tới thêm giỏ so với 20.949 phiên xem, nên đoạn này bị bỏ); người mua qua nhiều phiên (trong kỳ chính, 25,3% phiên có mua nằm ngoài phễu đóng); muốn biết vì sao người ta dừng, hoặc sửa bước đó có tăng doanh thu không.

## 13. Tỷ lệ phễu theo người: delta method, hệ số thiết kế, A/A

Mục 8 áp cho từng bước: người $i$ có $s_i$ phiên tới bước xuất phát, $x_i$ phiên đi tiếp. Người không có phiên nào ở bước xuất phát không được tính.

$$R=\frac{\sum_i x_i}{\sum_i s_i},\quad d_i=x_i-R\ s_i,\quad SE_{\text{delta}}=\sqrt{\frac{\sum_i d_i^2}{(n-1)\ n\ \bar s^2}},\quad SE_{\text{session}}=\sqrt{\frac{R(1-R)}{\sum_i s_i}}$$

$$\mathrm{DEFF}=\left(\frac{SE_{\text{delta}}}{SE_{\text{session}}}\right)^2$$

$SE_{\text{session}}$ coi mỗi phiên là một người độc lập, và **sai** khi một người có nhiều phiên. DEFF là **hệ số thiết kế**: số phiên cần nhiều gấp bấy nhiêu lần so với khi các phiên độc lập. Khoảng đúng rộng gấp $\sqrt{\mathrm{DEFF}}$ lần khoảng tính theo phiên.

**Vì sao đúng.** Đơn vị độc lập là người, nên phương sai được tính trên đại lượng $d_i$ của từng người (mục 8).

**A/A trên người thật.** A/A là chia hai nhóm không nhận gì khác nhau, nên mọi chênh lệch "có ý nghĩa" là báo động giả. Người của kỳ chính được chia ngẫu nhiên (mỗi người vào một nhóm với xác suất 1/2), 20.000 lần cho mỗi chỉ số, seed cố định, kiểm định hai phía 5%.

| Chỉ số (theo phiên) | Delta method | Coi phiên độc lập | DEFF |
|---|---|---|---|
| Phiên có mua trên mọi phiên | 5,1% | 6,5% | 1,13 |
| Vào trang → xem | 5,2% | 9,2% | 1,33 |
| Xem → thêm giỏ | 5,2% | 8,6% | 1,28 |
| Thêm giỏ → thanh toán | 5,1% | 5,8% | 1,07 |
| Thanh toán → mua | 5,1% | 5,5% | 1,03 |

Sai số mô phỏng khoảng ±0,3 đến ±0,4 điểm %. Độ lệch chuẩn của z là 0,999 đến 1,007 với delta method (đúng thì bằng 1) và 1,02 đến 1,16 khi coi phiên độc lập.

**Đã kiểm.** Phép tính vector hóa của A/A được đối chiếu với `stats/ratio.py` trên các lần chia đầu của mỗi chỉ số ở mỗi lần chạy; lệch thì script dừng. Kết quả: `reports/results/d_aa.csv`.

**Giả định.** Người độc lập; nhiều người mỗi nhóm.

**Không dùng được khi.** So thiết bị hay kênh với nhau thì chỉ xấp xỉ: phép so coi hai nhóm độc lập, nhưng một người có thể ở cả hai. A/A chia lại cùng một tập người, nên nói về cách phân nhóm, không nói về các mùa hay tập người khác.

## 14. Cỡ mẫu cho chỉ số theo phiên khi chia theo người

Dùng công thức mục 5, chia 50/50, rồi nhân hai hệ số. $n$ là số **phiên** mỗi nhóm:

$$n=\mathrm{DEFF}\cdot I_{\text{seq}}\cdot\frac{(z_{\alpha/2}+z_{\beta})^2}{\delta^2}\big[p_C(1-p_C)+p_T(1-p_T)\big]$$

DEFF ở mục 13; $I_{\text{seq}}$ là phần cộng thêm vì xem nhiều lần (mục 9). Số tuần = $2n$ chia cho số phiên mỗi tuần, làm tròn lên.

**Vì sao đúng.** Phương sai tính theo người bằng DEFF lần phương sai tính như phiên độc lập, nên cần DEFF lần số phiên để giữ cùng sai số.

**Số dùng trong [bản thiết kế thí nghiệm](../reports/experiment_design.md) (chưa chạy).** Chỉ số: phiên xem sản phẩm có thêm giỏ. MDE 10% tương đối, công suất 80%, DEFF 1,28, ba lần xem ở 50%, 75%, 100% với biên z 2,96; 2,36; 2,01 ($I_{\text{seq}}$ = 1,020).

| Nền lấy từ (theo phiên) | Tỷ lệ nền | Phiên cần, hai nhóm | Tuần |
|---|---|---|---|
| 26/11–31/12 | 31,1% | 9.342 | 2 |
| Cả 67 ngày | 26,3% | 11.850 | 3 |
| Tháng 1 (dùng để lên kế hoạch) | 19,6% | 17.476 | 4 |
| Tuần thấp nhất | 17,0% | 20.850 | 5 |

Kế hoạch chốt tối đa 20.323 phiên (4 tuần theo lưu lượng tháng 1). Với nền tháng 1, cỡ đó cho công suất 86%.

Con số "khoảng 2 tuần" thấy ở trang phễu là cách tính khác: chỉ số **theo người** (người xem sản phẩm có thêm giỏ), **nền cả kỳ** 26,7%, xem một lần, 8.884 người. Mỗi người một quan sát nên không cần DEFF.

**Giả định.** DEFF của thí nghiệm bằng DEFF đo trên 67 ngày (thời gian khác thì số phiên mỗi người khác); tỷ lệ nền và lượng người không đổi; mọi người mới xem sản phẩm đều được đưa vào; thay đổi không làm đổi số phiên mỗi người.

**Đã kiểm.** Công thức gốc khớp statsmodels (mục 5). Mã chưa có tham số riêng cho DEFF: tích $\mathrm{DEFF}\cdot I_{\text{seq}}$ được truyền qua `sequential_inflation`. Công suất khi nhân cả hai hệ số **chưa được mô phỏng riêng**; biên dừng cũng chưa được mô phỏng cho người quay lại nhiều lần. Chạy lại: `analysis/d_plan.py`.

**Không dùng được khi.** Tỷ lệ nền của mùa chạy khác xa các kỳ trên (theo tuần, xem → thêm giỏ đi từ 35,4% xuống 17,0%); muốn chặn mức giảm nhỏ của chỉ số bảo vệ, vì lưu lượng này không đủ.
