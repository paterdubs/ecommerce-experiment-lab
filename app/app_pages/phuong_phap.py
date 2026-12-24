"""Page 6: formulas, what was checked and failed, and what the numbers may not be used for."""

from __future__ import annotations

import streamlit as st
from ui.data import DataUnavailable, load, show_missing
from ui.format import num, short
from ui.method_checks import FAILED, checks_section, graded
from ui.style import small_print

from explab.stats.srm import SRM_THRESHOLD

FORMULAS = (
    (
        "Số người hai nhóm có đúng tỷ lệ chia không (SRM)",
        r"\chi^2=\sum_{g}\frac{(n_g-E_g)^2}{E_g}",
        "n là số người thật, E là số người theo tỷ lệ định trước. Báo lệch khi p dưới "
        f"{short(SRM_THRESHOLD)}.",
    ),
    (
        "ITT: tác động của việc được bốc thăm xem",
        r"\mathrm{ITT}=\bar Y_T-\bar Y_C",
        "Trung bình nhóm thử trừ nhóm chứng. Khoảng 95%: ITT ± 1,96 × sai số chuẩn.",
    ),
    (
        "CACE: tác động lên người thật sự thấy",
        r"\mathrm{CACE}=\frac{\bar Y_T-\bar Y_C}{\bar E_T-\bar E_C}",
        "E là đã thấy quảng cáo. Cần: bốc thăm ngẫu nhiên, được chọn chỉ tác động qua việc "
        "thấy, nhóm chứng không thấy. Khoảng tính bằng delta method.",
    ),
    (
        "λ: nhóm chứng có thiếu người không",
        r"\lambda_j=\frac{n_U(\bar x_{C,j}-\bar x_{U,j})}{n_E(\bar x_{E,j}-\bar x_{C,j})}",
        "E đã thấy, U chưa thấy, C chứng, j là một đặc trưng. Đúng thì λ = 1; thiếu hẳn thì "
        "λ = 0. Gộp 12 đặc trưng theo độ chính xác của từng cái.",
    ),
    (
        "Cỡ mẫu mỗi nhóm",
        r"n_C=\frac{(z_{1-\alpha/2}+z_{1-\beta})^2}{\delta^2}\,V",
        "δ là mức chênh muốn thấy, V = p_C(1−p_C) + p_T(1−p_T)/k, và n_T = k·n_C.",
    ),
    (
        "Xem nhiều lần: biên O'Brien-Fleming (Lan-DeMets)",
        r"\alpha(t)=4\left[1-\Phi\left(\frac{z_{\alpha/4}}{\sqrt t}\right)\right]",
        "t là phần cỡ mẫu tối đa đã có. α(t) là tổng báo động giả được phép dùng đến lúc đó.",
    ),
    (
        "Chỉ số tỷ lệ khi chia theo người (delta method)",
        r"\mathrm{Var}(R)=\frac{\mathrm{Var}(X_i-R\,S_i)}{n\,\bar S^2}",
        "R = tổng X chia tổng S, ví dụ phiên có mua trên tổng phiên; i là một người.",
    ),
)


def conclusion() -> None:
    checks = graded(load("validation_checks"))
    failed = checks[checks.verdict == FAILED]
    by_group = failed.group.value_counts()
    with st.container(border=True, key="verdict_unclear"):
        st.header(
            f"{num(len(failed))} trong {num(len(checks))} phép kiểm có ngưỡng không đạt.",
            anchor=False,
        )
        st.write(
            f"Chúng nằm ở hai chỗ: chẩn đoán λ ({num(by_group.get('diagnosis', 0))} phép kiểm) "
            f"và đoạn dữ liệu A ({num(by_group.get('segment', 0))} phép kiểm, không đạt tiêu chí "
            "λ). Các phép còn lại đạt."
        )


def formulas() -> None:
    st.subheader("Công thức chính", anchor=False)
    for title, latex, words in FORMULAS:
        with st.expander(title):
            st.latex(latex)
            st.markdown(words)


def conventions() -> None:
    st.subheader("Ba chỗ dùng quy ước khác", anchor=False)
    st.markdown(
        "1. p-value của hai tỷ lệ dùng phương sai **không gộp**, để p và khoảng tin cậy luôn "
        "cùng kết luận.\n"
        "2. Công suất chỉ tính **một đuôi**, phía cùng chiều với tác động.\n"
        "3. Sai số của hồi quy Lin là sai số **OLS cổ điển khớp riêng từng nhóm**, không phải "
        "sandwich như bài của Lin."
    )


def limits() -> None:
    st.subheader("Giới hạn", anchor=False)
    st.markdown(
        "- Chỉ đoạn A được dùng để nói quảng cáo gây ra thay đổi, và đoạn A không đạt tiêu chí "
        "λ.\n"
        "- Dữ liệu Criteo đã được lấy mẫu lại khi công bố: số tuyệt đối không phải của chiến "
        "dịch thật.\n"
        "- Nguyên nhân của chỗ lệch là giả thuyết, chưa chứng minh.\n"
        "- Việc tách 8 đoạn là suy luận của dự án, không phải thông tin được công bố.\n"
        "- Criteo không có mã người dùng: dòng trùng hệt nhau được giữ nguyên, mỗi dòng coi "
        "là một người.\n"
        "- Không có cột thời gian trong Criteo, nên “ngày” ở phần chia giả là giả.\n"
        "- Trên ASOS, các chỉ số không phải nhị phân và cách dựng lại biên chỉ là xấp xỉ.\n"
        "- Độ phủ và sai lầm loại I chỉ đúng cho các cấu hình đã mô phỏng.\n"
        "- Phễu GA4 là số mô tả: không nói vì sao người dùng rời đi, và so sánh giữa thiết "
        "bị hay kênh không phải quan hệ nhân quả.\n"
        "- Phễu GA4 chỉ dùng 26/11/2020 đến 31/01/2021, vì trước đó thêm giỏ gần như không "
        "được ghi. Kỳ này trùng mùa mua sắm, không đại diện cho cả năm.\n"
        "- Dữ liệu GA4 đã bị làm mờ và đã cũ, khoảng một phần ba số phiên không rõ kênh. "
        "Đừng suy rộng ra thị trường khác."
    )


def sources() -> None:
    st.subheader("Nguồn dữ liệu và giấy phép", anchor=False)
    st.markdown(
        "Các nguồn là những nơi **khác nhau**, không ghép thành một công ty.\n"
        "- [Criteo Uplift](https://huggingface.co/datasets/criteo/criteo-uplift) của Criteo AI "
        "Lab, giấy phép [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): "
        "**phi thương mại**, ghi công và chia sẻ tương tự. Số tổng hợp ở đây suy ra từ bộ này giữ "
        "cùng giấy phép.\n"
        "- [ASOS Digital Experiments](https://osf.io/64jsb/), giấy phép "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): ghi công ASOS.\n"
        "- [Dữ liệu GA4 mẫu]"
        "(https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) "
        "của Google (`bigquery-public-data.ga4_obfuscated_sample_ecommerce`), 01/11/2020 "
        "đến 31/01/2021, dùng cho trang phễu. Giấy phép dữ liệu **chưa xác minh** (trang "
        "chính thức không ghi); ở đây chỉ công bố số tổng hợp."
    )
    literature = load("a_literature")
    st.markdown("**Hai bài liên quan**")
    what = (
        ("Diemert và cộng sự, nhóm công bố bộ dữ liệu", "p của phép đoán nhóm từ 12 đặc trưng"),
        ("Singh (2026)", "AUC của mô hình đoán nhóm từ 12 đặc trưng"),
    )
    st.markdown(
        "\n".join(
            f"- [{who}]({row.url}): {measure} = {num(row.value, 3)}."
            for (who, measure), row in zip(what, literature.itertuples(), strict=True)
        )
    )
    small_print(
        "Hai bài kiểm câu hỏi khác: trên dữ liệu gộp, không dùng thông tin ai đã thấy quảng cáo. "
        "Dự án không chạy lại hai phép kiểm đó."
    )


st.title("Phương pháp và giới hạn", anchor=False)
st.markdown("Cho biết các con số được tính thế nào, đã kiểm ra sao và không nên dùng vào việc gì.")
try:
    conclusion()
    checks_section()
    formulas()
    conventions()
    limits()
    sources()
except (DataUnavailable, KeyError, IndexError, ValueError) as error:
    show_missing(error)
