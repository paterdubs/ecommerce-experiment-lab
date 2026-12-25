"""What `explab export` publishes: tables, columns, their descriptions and licences.

Declarations and the documents generated from them; no file is read or written here.
"""

from collections.abc import Sequence
from dataclasses import dataclass

MANIFEST = "manifest.json"
LICENSE_FILE = "LICENSE.md"
README_FILE = "README.md"


class ExportError(Exception):
    """The results cannot be published safely."""


@dataclass(frozen=True)
class Table:
    """A published table: the CSV of the same name in `reports/results/`.

    `annotations` are extra columns built from the diagnosis tables:
    "effect" adds them all, "rate" leaves out the sensitivity ranges.
    """

    name: str
    source: str  # "criteo", "asos", "ga4" or "project"
    title: str
    columns: tuple[str, ...]
    annotations: str = ""


def _columns(text: str) -> tuple[str, ...]:
    return tuple(text.split())


def _with_ci(*names: str) -> str:
    return " ".join(f"{name} {name}_ci95_low {name}_ci95_high" for name in names)


TABLES = (
    Table(
        "b_effects",
        "criteo",
        "Chênh lệch hai nhóm, ITT, diff_over_exposed_share và so sánh ngây thơ theo đoạn",
        _columns(
            "segment outcome reading n_treatment n_control n_exposed exposed_share_of_treatment "
            "control_rate treatment_rate diff_t_minus_c diff_ci95_low diff_ci95_high "
            f"{_with_ci('relative_lift', 'diff_over_exposed_share', 'naive')} "
            "naive_over_cace exposed_rate would_see_rate_without_ad would_see_over_control "
            "warnings"
        ),
        "effect",
    ),
    Table(
        "b_rates",
        "criteo",
        "Tỷ lệ visit và chuyển đổi của từng nhóm người",
        _columns("segment outcome group n events rate rate_ci95_low rate_ci95_high"),
        "rate",
    ),
    Table(
        "b_sensitivity_control",
        "criteo",
        "Độ nhạy đoạn A, kịch bản nhóm chứng thiếu người (giả thuyết)",
        _columns(
            "segment outcome scenario lambda itt relative_lift cace would_see_rate_without_ad "
            "naive naive_over_cace lambda_at_zero_effect"
        ),
        "effect",
    ),
    Table(
        "b_sensitivity_sampling",
        "criteo",
        "Độ nhạy đoạn A, kịch bản lấy mẫu theo visit (giả thuyết)",
        _columns(
            "segment outcome weight_visit0 lambda exposed_share_of_treatment control_rate "
            "treatment_rate itt relative_lift cace would_see_rate_without_ad naive naive_over_cace"
        ),
        "effect",
    ),
    Table(
        "b_adjustment",
        "criteo",
        "Ba cách ước lượng ITT: không hiệu chỉnh, CUPED, Lin",
        _columns(
            "segment outcome reading method n_treatment n_control estimate change_vs_unadjusted "
            "standard_error standard_error_fixed_mean estimate_ci95_low estimate_ci95_high "
            "variance_reduction people_saved_share features_used features_dropped warnings"
        ),
        "effect",
    ),
    Table(
        "b_pooling",
        "criteo",
        "Đóng góp của từng đoạn vào chênh lệch khi gộp 8 đoạn",
        _columns(
            "outcome segment reading n share_of_people diff_t_minus_c weighted_contribution "
            "pooled_diff"
        ),
        "effect",
    ),
    Table(
        "a_balance",
        "criteo",
        "SRM và cân bằng đặc trưng theo đoạn",
        _columns(
            "segment n_treatment n_control treatment_share srm_statistic srm_p srm_mismatch "
            "n_exposed exposed_share_of_treatment max_smd max_smd_feature balance_statistic dof "
            "balance_p random_max_smd_median random_max_smd_q99 control_vs_unexposed_max_smd "
            "control_vs_unexposed_feature control_vs_unexposed_p"
        ),
    ),
    Table(
        "a_placebo",
        "criteo",
        "Phép chia giả trong riêng nhóm thử, làm mốc cho độ lệch ngẫu nhiên",
        _columns(
            "segment split_from small_part_share_target splits seed median_max_smd "
            "largest_max_smd median_balance_p share_p_below_0_05 real_max_smd "
            "splits_with_max_smd_at_least_real splits_with_p_at_most_real"
        ),
    ),
    Table(
        "a_lambda",
        "criteo",
        "Chẩn đoán λ theo đoạn",
        _columns(
            "segment n_exposed n_unexposed n_control lambda ci95_low ci95_high ci95_set "
            "ci99_low ci99_high ci99_set diagnosis common_lambda_statistic common_lambda_dof "
            "common_lambda_p"
        ),
    ),
    Table(
        "a_f3",
        "criteo",
        "Nhóm chứng so với người chưa thấy quảng cáo ở đặc trưng f3",
        _columns(
            "segment f3_mean_treatment f3_mean_unexposed f3_mean_control u_minus_c_expected "
            "u_minus_c_observed u_minus_c_expected_smd u_minus_c_observed_smd"
        ),
    ),
    Table(
        "a_label_sampling",
        "criteo",
        "Thử giả thuyết lấy mẫu theo visit: có trọng số nào làm hai nhóm cân bằng không",
        _columns(
            "segment weights_tried f3_smd_unweighted f3_smd_smallest_abs f3_best_weight "
            "f3_gap_changes_sign max_smd_unweighted max_smd_smallest max_smd_best_weight"
        ),
    ),
    Table(
        "a_reweighted_lambda",
        "criteo",
        "λ của đoạn A khi tính lại trọng số người không visit (giả thuyết)",
        _columns("segment weight_visit0 lambda max_smd"),
    ),
    Table(
        "c_aa",
        "criteo",
        "A/A trên người dùng thật: tỷ lệ báo động giả theo số lần xem và quy tắc",
        _columns(
            "outcome looks rule false_alarm_rate mc_standard_error half_width_95 exact_rate "
            "runs seed people successes"
        ),
    ),
    Table(
        "c_aa_by_look",
        "criteo",
        "A/A: tỷ lệ báo động giả cộng dồn sau mỗi lần xem, kèm biên",
        _columns(
            "outcome looks rule look information_fraction z_bound false_alarm_rate_so_far runs"
        ),
    ),
    Table(
        "c_design",
        "project",
        "Cái giá về cỡ mẫu của biên tuần tự (tính từ công thức)",
        _columns(
            "looks rule alpha power inflation_factor final_z_bound "
            "average_share_of_maximum_with_effect average_share_of_maximum_no_effect "
            "average_vs_single_look_with_effect average_vs_single_look_no_effect"
        ),
    ),
    Table(
        "c_asos_summary",
        "asos",
        "Đếm các cặp so sánh ASOS theo chỉ số",
        _columns(
            "metric_id binary subset comparisons comparisons_without_usable_rows rows bad_rows "
            "comparisons_last_row_left_out looks_min looks_median looks_max naive_ever "
            "naive_final naive_lost obf_ever obf_final obf_lost new_data_ever new_data_lost "
            "both_directions naive_lost_first_before_half obf_ever_but_final_not_1_96 "
            "final_1_96_but_obf_never"
        ),
    ),
    Table(
        "c_asos_pairs",
        "asos",
        "Một dòng cho mỗi cặp so sánh và chỉ số ASOS",
        _columns(
            "metric_id binary experiment_id variant_id rows bad_rows valid_rows "
            "last_row_left_out schedule_looks last_time final_people final_z max_abs_z "
            "both_directions naive_ever naive_significant_looks naive_final naive_lost "
            "naive_first_fraction new_data_ever new_data_lost obf_ever obf_significant_looks "
            "obf_final obf_lost obf_first_fraction"
        ),
    ),
    Table(
        "c_asos_looks",
        "asos",
        "Đường đi của z và biên O'Brien-Fleming, chỉ số nhị phân của ASOS",
        _columns(
            "metric_id binary experiment_id variant_id look time_since_start "
            "information_fraction z obf_bound"
        ),
    ),
    Table(
        "validation_checks",
        "criteo",
        "Bảng kiểm chứng thư viện thống kê",
        _columns("code group description value threshold runs mc_error seed verdict"),
    ),
    Table(
        "validation_segments",
        "criteo",
        "Đối chiếu độc lập SMD và λ của 8 đoạn",
        _columns(
            "segment n_treatment n_control n_exposed max_smd_own max_smd_library lambda_own "
            "lambda_library diagnosis_library own99_low own99_high library99 meets_95 meets_99"
        ),
    ),
    Table(
        "d_period_totals",
        "ga4",
        "Phễu GA4: số phiên tới từng bước theo kỳ, phễu đóng và mở",
        _columns(
            "period first_date last_date days funnel step_number step_name sessions all_sessions "
            "days_without_step"
        ),
    ),
    Table(
        "d_funnel_rates",
        "ga4",
        "Phễu GA4: tỷ lệ qua bước của mọi người, khoảng tin cậy tính theo người",
        _columns(
            "period funnel dimension value step_from_name step_to_name sessions_from sessions_to "
            "n_users rate ci_low ci_high design_effect reliable"
        ),
    ),
    Table(
        "d_dropoff",
        "ga4",
        "Phễu đóng: số phiên mất ở mỗi bước và bước được chọn để thử",
        _columns(
            "period step_from_name step_to_name sessions_from sessions_to sessions_lost "
            "people_reached eligible chosen"
        ),
    ),
    Table(
        "d_robustness",
        "ga4",
        "Các phép kiểm xem lựa chọn bước có đổi theo cách giải thích khác không",
        _columns("check step_from_name step_to_name chosen_step_value compared_value holds"),
    ),
    Table(
        "d_weekly",
        "ga4",
        "Tỷ lệ qua bước theo tuần, kỳ chính",
        _columns(
            "week first_date last_date days step_from_name step_to_name sessions_from "
            "sessions_to rate"
        ),
    ),
    Table(
        "d_segments",
        "ga4",
        "Phễu đóng chia một chiều: theo thiết bị hoặc theo kênh ghi ở traffic_source (số phiên "
        "ghép hai chiều nằm ở ga4/funnel.parquet)",
        _columns(
            "period funnel dimension value step_from_name step_to_name sessions_from sessions_to "
            "n_users rate ci_low ci_high reliable sessions_lost share_of_sessions_from "
            "share_of_sessions_lost"
        ),
    ),
    Table(
        "d_segment_compare",
        "ga4",
        "So mỗi nhóm với nhóm mốc, kỳ chính (chỉ mô tả, xấp xỉ)",
        _columns(
            "dimension value reference step_from_name step_to_name rate n_users reference_rate "
            "reference_n_users difference ci_low ci_high ci_excludes_zero"
        ),
    ),
    Table(
        "d_baseline",
        "ga4",
        "Tỷ lệ nền để lên kế hoạch thử, theo bước vào",
        _columns(
            "metric scenario entry_step step_name first_date last_date days unit n rate ci_low "
            "ci_high"
        ),
    ),
    Table(
        "d_traffic",
        "ga4",
        "Lượng người mới tới mỗi bước mỗi ngày",
        _columns("scenario entry_step step_name first_date last_date new_users_per_day"),
    ),
    Table(
        "d_data_quality",
        "ga4",
        "Số đo về dữ liệu GA4 bị làm mờ hoặc ghi thiếu",
        _columns("issue period count of share source"),
    ),
    Table(
        "d_aa",
        "ga4",
        "A/A trên người dùng GA4: tỷ lệ báo động giả của hai cách tính sai số",
        _columns("metric method alpha false_alarm_rate mc_standard_error runs seed"),
    ),
    Table(
        "a_limits",
        "project",
        "Giới hạn đo được của chẩn đoán λ (mô phỏng)",
        _columns("code description value runs mc_error"),
    ),
    Table(
        "a_literature",
        "project",
        "Số trích từ công trình đã công bố",
        _columns("source url item value what_was_tested"),
    ),
)

SENSITIVITY_SOURCES = ("b_sensitivity_control", "b_sensitivity_sampling")
SENSITIVITY_METRICS = (
    "itt",
    "relative_lift",
    "cace",
    "naive_over_cace",
    "would_see_rate_without_ad",
)
DIAGNOSIS_COLUMNS = (
    "segment_meets_causal_criterion",
    "segment_lambda",
    "segment_lambda_ci99_low",
    "segment_lambda_ci99_high",
    "segment_lambda_diagnosis",
)
RANGE_COLUMNS = tuple(
    f"{metric}_sensitivity_{end}" for metric in SENSITIVITY_METRICS for end in ("low", "high")
)


def published_columns(table: Table) -> tuple[str, ...]:
    """Columns of the published file, the added ones last."""
    extra: tuple[str, ...] = ()
    if table.annotations:
        extra = DIAGNOSIS_COLUMNS
        if table.annotations == "effect":
            extra += RANGE_COLUMNS
        if "reading" not in table.columns:
            extra = ("reading",) + extra
    return table.columns + extra


# --- column descriptions -----------------------------------------------------------------
# "type name name ...": types are str, int, float, bool. Descriptions follow below.

_TYPES = {
    "str": (
        "segment outcome reading group scenario method features_used features_dropped warnings "
        "max_smd_feature control_vs_unexposed_feature split_from ci95_set ci99_set diagnosis "
        "rule experiment_id subset code description threshold verdict diagnosis_library "
        "library99 meets_95 meets_99 source url item what_was_tested segment_lambda_diagnosis "
        "period first_date last_date funnel step_name step_from_name step_to_name dimension "
        "check reference metric scenario unit issue"
    ),
    "int": (
        "n_treatment n_control n_exposed n_unexposed n events dof splits seed weights_tried "
        "common_lambda_dof looks look runs people successes metric_id variant_id comparisons "
        "comparisons_without_usable_rows rows bad_rows comparisons_last_row_left_out looks_min "
        "looks_max naive_ever naive_final naive_lost obf_ever obf_final obf_lost new_data_ever "
        "new_data_lost both_directions naive_lost_first_before_half obf_ever_but_final_not_1_96 "
        "final_1_96_but_obf_never valid_rows schedule_looks "
        "days step_number sessions all_sessions days_without_step sessions_from sessions_to "
        "n_users "
        "sessions_lost people_reached chosen_step_value compared_value week reference_n_users "
        "entry_step count of"
    ),
    "bool": (
        "srm_mismatch f3_gap_changes_sign binary last_row_left_out segment_meets_causal_criterion "
        "reliable eligible chosen holds ci_excludes_zero"
    ),
}
# In the per-comparison table these flags are true/false, not counts.
_PAIR_FLAGS = _columns(
    "both_directions naive_ever naive_final naive_lost new_data_ever new_data_lost obf_ever "
    "obf_final obf_lost"
)

_DOCS = {
    "segment": "Đoạn A đến H (suy luận của dự án), ALL là gộp 8 đoạn",
    "outcome": "Kết quả đo: visit (vào trang) hoặc conversion (mua)",
    "reading": "Chênh lệch ở dòng này được đọc là gì; phải hiện cùng số",
    "group": "Nhóm người: control, treatment, exposed (đã thấy quảng cáo), unexposed_treatment "
    "(nhóm thử chưa thấy), not_exposed_incl_control (chưa thấy, gồm cả nhóm chứng)",
    "n": "Số người",
    "events": "Số người có kết quả",
    "rate": "Tỷ lệ (0 đến 1)",
    "n_treatment": "Số người nhóm thử",
    "n_control": "Số người nhóm chứng",
    "n_exposed": "Số người nhóm thử đã thấy quảng cáo",
    "n_unexposed": "Số người nhóm thử chưa thấy quảng cáo",
    "exposed_share_of_treatment": "Tỷ lệ nhóm thử đã thấy quảng cáo",
    "control_rate": "Tỷ lệ ở nhóm chứng",
    "treatment_rate": "Tỷ lệ ở nhóm thử",
    "diff_t_minus_c": "Tỷ lệ nhóm thử trừ nhóm chứng (ITT nếu reading cho phép đọc là hiệu quả)",
    "relative_lift": "Chênh lệch chia tỷ lệ nhóm chứng (0,1 = 10%)",
    "diff_over_exposed_share": "Chênh lệch chia tỷ lệ đã thấy; chỉ ở đoạn A mới đọc là CACE",
    "naive": "So sánh ngây thơ: người đã thấy trừ mọi người chưa thấy",
    "naive_over_cace": "naive chia diff_over_exposed_share (hoặc cace); ngoài đoạn A không phải "
    "mức phóng đại",
    "exposed_rate": "Tỷ lệ kết quả của người đã thấy quảng cáo",
    "would_see_rate_without_ad": "Ước tính tỷ lệ của người đã thấy nếu không có quảng cáo (chỉ "
    "đoạn A)",
    "would_see_over_control": "would_see_rate_without_ad chia control_rate (chỉ đoạn A)",
    "warnings": "Cảnh báo của hàm thống kê, cách nhau bằng dấu chấm phẩy; trống là không có",
    "scenario": "Giá trị λ được giả định",
    "lambda": "λ: 1 là nhóm chứng đủ người 'sẽ thấy quảng cáo', 0 là thiếu hẳn",
    "itt": "ITT dưới kịch bản (ước lượng điểm, không có khoảng tin cậy)",
    "cace": "CACE đoạn A dưới kịch bản (ước lượng điểm)",
    "lambda_at_zero_effect": "Giá trị λ mà tại đó hiệu quả bằng 0",
    "weight_visit0": "Trọng số của một người không visit so với người có visit (inf: chỉ tính "
    "người không visit)",
    "method": "Cách ước lượng: unadjusted, cuped, lin",
    "estimate": "Ước lượng chênh lệch thử trừ chứng theo cách đó",
    "change_vs_unadjusted": "Thay đổi tương đối so với không hiệu chỉnh",
    "standard_error": "Sai số chuẩn",
    "standard_error_fixed_mean": "Sai số chuẩn khi bỏ phần do ước lượng trung bình (chỉ Lin)",
    "variance_reduction": "Tỷ lệ giảm phương sai so với không hiệu chỉnh",
    "people_saved_share": "Tỷ lệ số người tiết kiệm được ở cùng độ chính xác",
    "features_used": "Đặc trưng được dùng để hiệu chỉnh",
    "features_dropped": "Đặc trưng bị loại",
    "share_of_people": "Tỷ trọng số người của đoạn",
    "weighted_contribution": "share_of_people nhân diff_t_minus_c",
    "pooled_diff": "Chênh lệch khi gộp 8 đoạn; không phải hiệu quả",
    "treatment_share": "Tỷ lệ người ở nhóm thử",
    "srm_statistic": "Thống kê khi bình phương của SRM",
    "srm_p": "p-value của SRM",
    "srm_mismatch": "Có lệch tỷ lệ chia nhóm ở ngưỡng p < 0,001 không",
    "max_smd": "SMD lớn nhất (trị tuyệt đối) trong 12 đặc trưng, thử so với chứng",
    "max_smd_feature": "Đặc trưng có SMD lớn nhất",
    "balance_statistic": "Thống kê cân bằng gộp 12 đặc trưng",
    "dof": "Bậc tự do",
    "balance_p": "p-value của thống kê cân bằng",
    "random_max_smd_median": "SMD lớn nhất điển hình nếu chia nhóm ngẫu nhiên (trung vị)",
    "random_max_smd_q99": "Phân vị 99% của SMD lớn nhất nếu chia nhóm ngẫu nhiên",
    "control_vs_unexposed_max_smd": "SMD lớn nhất giữa nhóm chứng và người chưa thấy",
    "control_vs_unexposed_feature": "Đặc trưng ứng với SMD đó",
    "control_vs_unexposed_p": "p-value cân bằng giữa nhóm chứng và người chưa thấy",
    "split_from": "Nhóm được chia giả",
    "small_part_share_target": "Tỷ phần dự kiến của phần nhỏ",
    "splits": "Số lần chia giả",
    "seed": "Seed của bộ sinh số ngẫu nhiên",
    "median_max_smd": "Trung vị SMD lớn nhất qua các lần chia giả",
    "largest_max_smd": "SMD lớn nhất cao nhất qua các lần chia giả",
    "median_balance_p": "Trung vị p-value qua các lần chia giả",
    "share_p_below_0_05": "Tỷ lệ lần chia giả có p < 0,05",
    "real_max_smd": "SMD lớn nhất của phép chia thật",
    "splits_with_max_smd_at_least_real": "Số lần chia giả có SMD lớn nhất từ mức thật trở lên",
    "splits_with_p_at_most_real": "Số lần chia giả có p không quá p thật",
    "ci95_low": "Cận dưới khoảng 95% của λ (trống nếu tập không phải một khoảng)",
    "ci95_high": "Cận trên khoảng 95% của λ",
    "ci95_set": "Tập tin cậy 95% của λ",
    "ci99_low": "Cận dưới khoảng 99% của λ (trống nếu tập không phải một khoảng)",
    "ci99_high": "Cận trên khoảng 99% của λ",
    "ci99_set": "Tập tin cậy 99% của λ",
    "diagnosis": "Kết quả chẩn đoán λ",
    "common_lambda_statistic": "Thống kê kiểm định 12 đặc trưng cùng một λ",
    "common_lambda_dof": "Bậc tự do của kiểm định đó",
    "common_lambda_p": "p-value của kiểm định đó",
    "f3_mean_treatment": "Trung bình f3 của nhóm thử",
    "f3_mean_unexposed": "Trung bình f3 của người chưa thấy trong nhóm thử",
    "f3_mean_control": "Trung bình f3 của nhóm chứng",
    "u_minus_c_expected": "Hiệu f3 (chưa thấy trừ chứng) phải có nếu phân nhóm đúng",
    "u_minus_c_observed": "Hiệu f3 (chưa thấy trừ chứng) đo được",
    "u_minus_c_expected_smd": "u_minus_c_expected theo đơn vị độ lệch chuẩn",
    "u_minus_c_observed_smd": "u_minus_c_observed theo đơn vị độ lệch chuẩn",
    "weights_tried": "Số trọng số đã thử",
    "f3_smd_unweighted": "SMD của f3 (thử trừ chứng) khi chưa đặt trọng số",
    "f3_smd_smallest_abs": "Trị tuyệt đối SMD f3 nhỏ nhất đạt được",
    "f3_best_weight": "Trọng số cho SMD f3 nhỏ nhất",
    "f3_gap_changes_sign": "Hiệu f3 có đổi dấu trong dải trọng số không",
    "max_smd_unweighted": "SMD lớn nhất khi chưa đặt trọng số",
    "max_smd_smallest": "SMD lớn nhất nhỏ nhất đạt được",
    "max_smd_best_weight": "Trọng số đạt mức đó",
    "looks": "Số lần xem",
    "rule": "Quy tắc dừng: every_look_1_96, final_look_only, obrien_fleming, pocock",
    "false_alarm_rate": "Tỷ lệ báo động giả đo được",
    "mc_standard_error": "Sai số chuẩn do mô phỏng",
    "half_width_95": "Nửa độ rộng khoảng 95% do mô phỏng",
    "exact_rate": "Tỷ lệ theo lý thuyết",
    "runs": "Số lượt mô phỏng",
    "people": "Số người được chia giả",
    "successes": "Số người có kết quả",
    "look": "Thứ tự lần xem",
    "information_fraction": "Phần thông tin đã có (0 đến 1)",
    "z_bound": "Biên trên trị tuyệt đối của z; trống là không xem ở lần này",
    "false_alarm_rate_so_far": "Tỷ lệ đã báo động giả tính đến lần xem này",
    "alpha": "Mức ý nghĩa hai phía",
    "power": "Công suất thiết kế",
    "inflation_factor": "Cỡ mẫu tối đa chia cỡ mẫu khi chỉ xem một lần",
    "final_z_bound": "Biên ở lần xem cuối",
    "average_share_of_maximum_with_effect": "Cỡ mẫu trung bình trên cỡ tối đa khi có hiệu quả",
    "average_share_of_maximum_no_effect": "Cỡ mẫu trung bình trên cỡ tối đa khi không có hiệu quả",
    "average_vs_single_look_with_effect": "Cỡ mẫu trung bình so với xem một lần, khi có hiệu quả",
    "average_vs_single_look_no_effect": "Cỡ mẫu trung bình so với xem một lần, khi không có hiệu "
    "quả",
    "metric_id": "Mã chỉ số của ASOS (1 đến 4)",
    "binary": "Chỉ số nhị phân không; chỉ số khác nhị phân thì biên chỉ là xấp xỉ",
    "subset": "Tập cặp so sánh được đếm: all hoặc theo số lần xem",
    "comparisons": "Số cặp so sánh",
    "comparisons_without_usable_rows": "Số cặp không có dòng dùng được",
    "rows": "Số mốc thời gian",
    "bad_rows": "Số mốc bị loại do phương sai trống hoặc bằng 0",
    "comparisons_last_row_left_out": "Số cặp bị loại mốc cuối",
    "looks_min": "Số lần xem ít nhất",
    "looks_median": "Số lần xem trung vị",
    "looks_max": "Số lần xem nhiều nhất",
    "naive_ever": "Từng vượt 1,96 ở ít nhất một mốc",
    "naive_final": "Vượt 1,96 ở mốc cuối",
    "naive_lost": "Từng vượt 1,96 nhưng mốc cuối thì không (không có nghĩa là báo động giả)",
    "obf_ever": "Từng vượt biên O'Brien-Fleming",
    "obf_final": "Vượt biên O'Brien-Fleming ở mốc cuối",
    "obf_lost": "Từng vượt biên O'Brien-Fleming nhưng mốc cuối thì không",
    "new_data_ever": "Như naive_ever, chỉ tính mốc có thêm người",
    "new_data_lost": "Như naive_lost, chỉ tính mốc có thêm người",
    "both_directions": "Có mốc z từ 1,96 trở lên và có mốc từ -1,96 trở xuống",
    "naive_lost_first_before_half": "Trong số naive_lost, số vượt lần đầu khi chưa được nửa số "
    "người",
    "obf_ever_but_final_not_1_96": "Vượt biên O'Brien-Fleming nhưng cuối không vượt 1,96",
    "final_1_96_but_obf_never": "Cuối vượt 1,96 nhưng chưa bao giờ vượt biên O'Brien-Fleming",
    "experiment_id": "Mã thí nghiệm do ASOS ẩn danh (chuỗi, giữ số 0 ở đầu)",
    "variant_id": "Mã biến thể",
    "valid_rows": "Số mốc dùng được",
    "last_row_left_out": "Mốc cuối có bị loại không",
    "schedule_looks": "Số mốc dùng làm lần xem cho biên tuần tự",
    "last_time": "Số ngày tại mốc cuối dùng được",
    "final_people": "Số người tại mốc cuối (cả hai nhóm)",
    "final_z": "z tại mốc cuối",
    "max_abs_z": "Trị tuyệt đối z lớn nhất",
    "naive_significant_looks": "Số mốc vượt 1,96",
    "obf_significant_looks": "Số lần xem vượt biên O'Brien-Fleming",
    "naive_first_fraction": "Phần số người khi vượt 1,96 lần đầu; trống là chưa từng",
    "obf_first_fraction": "Phần thông tin khi vượt biên lần đầu; trống là chưa từng",
    "time_since_start": "Số ngày từ khi bắt đầu",
    "z": "Thống kê z cộng dồn",
    "obf_bound": "Biên O'Brien-Fleming ở lần xem này",
    "code": "Mã phép kiểm",
    "description": "Nội dung phép kiểm",
    "value": "Số đo (dạng chữ nếu là khoảng)",
    "threshold": "Ngưỡng đặt trước; trống là chỉ ghi nhận",
    "mc_error": "Sai số mô phỏng",
    "verdict": "Kết luận: đạt, không đạt, ghi nhận",
    "max_smd_own": "SMD lớn nhất tính bằng công thức viết lại",
    "max_smd_library": "SMD lớn nhất tính bằng thư viện",
    "lambda_own": "λ tính bằng công thức viết lại",
    "lambda_library": "λ tính bằng thư viện",
    "diagnosis_library": "Chẩn đoán của thư viện",
    "own99_low": "Cận dưới khoảng 99% của λ, công thức viết lại",
    "own99_high": "Cận trên khoảng 99% của λ, công thức viết lại",
    "library99": "Khoảng 99% của λ, thư viện",
    "meets_95": "Đạt tiêu chí nhân quả với khoảng 95% (có, không)",
    "meets_99": "Đạt tiêu chí nhân quả với khoảng 99% (có, không)",
    "source": "Công trình",
    "url": "Đường dẫn",
    "item": "Đại lượng được trích",
    "what_was_tested": "Công trình đã kiểm tra điều gì",
    "segment_meets_causal_criterion": "Đoạn có đạt tiêu chí nhân quả không (SMD lớn nhất < 0,01; "
    "khoảng 99% của λ chứa 1, không chứa 0)",
    "segment_lambda": "λ đo được của đoạn",
    "segment_lambda_ci99_low": "Cận dưới khoảng 99% của λ đoạn",
    "segment_lambda_ci99_high": "Cận trên khoảng 99% của λ đoạn",
    "segment_lambda_diagnosis": "Chẩn đoán λ của đoạn",
}
_DOCS |= {
    "period": "Kỳ: main (26/11/2020–31/01/2021), before_main (01–25/11/2020), full (cả kỳ)",
    "first_date": "Ngày đầu (YYYYMMDD)",
    "last_date": "Ngày cuối (YYYYMMDD)",
    "days": "Số ngày",
    "funnel": "closed: phiên đi đủ bước theo thứ tự; open: phiên có hành động đó",
    "step_number": "Thứ tự bước, 1 đến 5",
    "step_name": "Bước: session_start, view_item, add_to_cart, begin_checkout, purchase",
    "step_from_name": "Bước xuất phát (all_sessions: mọi phiên, phễu mở)",
    "step_to_name": "Bước đến",
    "sessions": "Số phiên",
    "all_sessions": "Số phiên của cả kỳ đó",
    "days_without_step": "Số ngày không phiên nào tới bước này",
    "dimension": "Cách chia nhóm: all, device (thiết bị), channel (kênh ghi ở traffic_source)",
    "sessions_from": "Số phiên tới bước xuất phát",
    "sessions_to": "Số phiên đi tiếp tới bước đến",
    "n_users": "Số người đứng sau tỷ lệ",
    "ci_low": "Cận dưới khoảng tin cậy 95%",
    "ci_high": "Cận trên khoảng tin cậy 95%",
    "design_effect": "Hệ số thiết kế: phương sai tính theo người chia phương sai tính theo phiên",
    "reliable": "Đủ dữ liệu để khoảng tin cậy đáng dùng không",
    "sessions_lost": "Số phiên không đi tiếp",
    "people_reached": "Số người từng tới bước xuất phát",
    "eligible": "Bước có được xét chọn không (người dùng đã xem sản phẩm)",
    "chosen": "Bước được chọn để thử",
    "check": "Tên phép kiểm",
    "chosen_step_value": "Giá trị của bước được chọn trong phép kiểm",
    "compared_value": "Giá trị đem so trong phép kiểm",
    "holds": "Lựa chọn bước có còn đứng không",
    "week": "Tuần thứ mấy của kỳ chính",
    "share_of_sessions_from": "Phần của nhóm trong số phiên tới bước xuất phát",
    "share_of_sessions_lost": "Phần của nhóm trong số phiên mất",
    "reference": "Nhóm mốc",
    "reference_rate": "Tỷ lệ của nhóm mốc",
    "reference_n_users": "Số người của nhóm mốc",
    "difference": "Tỷ lệ của nhóm trừ tỷ lệ của nhóm mốc (mô tả, không phải tác động)",
    "ci_excludes_zero": "Khoảng của hiệu số có không chứa 0 không",
    "metric": "Chỉ số: next_step (người có đi sang bước kế), next_step_per_session (tính theo "
    "phiên), purchase_14d (người mua trong 14 ngày)",
    "entry_step": "Bước mà người được đưa vào thí nghiệm, 1 đến 4",
    "unit": "Đơn vị của tỷ lệ: person (người) hoặc session (phiên)",
    "new_users_per_day": "Số người lần đầu trong kỳ chính tới bước đó, trung bình mỗi ngày",
    "issue": "Vấn đề dữ liệu được đếm",
    "count": "Số trường hợp",
    "of": "Trên tổng số",
    "share": "count chia of",
}

# A few names mean something else in one table than in the others.
_TABLE_DOCS = {
    ("d_funnel_rates", "value"): "Nhóm (all: mọi người)",
    ("d_segments", "value"): "Thiết bị hoặc kênh; unknown là kênh không rõ",
    ("d_segment_compare", "value"): "Nhóm được so",
    ("d_baseline", "scenario"): "Giai đoạn: all (cả kỳ chính), holiday (26/11–31/12), january",
    ("d_traffic", "scenario"): "Giai đoạn: all (cả kỳ chính), holiday (26/11–31/12), january",
    ("d_baseline", "n"): "Số người, hoặc số phiên khi unit là session",
    ("d_baseline", "ci_low"): "Cận dưới khoảng tin cậy 95%; dòng theo phiên (unit là session) "
    "coi các phiên là độc lập nên khoảng hơi hẹp",
    ("d_baseline", "ci_high"): "Cận trên khoảng tin cậy 95%; dòng theo phiên (unit là session) "
    "coi các phiên là độc lập nên khoảng hơi hẹp",
    ("d_data_quality", "source"): "Nguồn của số đếm: funnel hoặc bảng kiểm dữ liệu",
    ("d_aa", "method"): "delta_method (tính theo người) hoặc sessions_as_independent",
}

for _metric in SENSITIVITY_METRICS:
    for _end, _word in (("low", "Nhỏ nhất"), ("high", "Lớn nhất")):
        _DOCS[f"{_metric}_sensitivity_{_end}"] = (
            f"{_word} của {_metric} qua mọi kịch bản độ nhạy đã thử, cùng kết quả đo "
            "(chỉ có ở đoạn A; không phải khoảng tin cậy)"
        )
_LOW_HIGH = {"low": "Cận dưới", "high": "Cận trên"}


def column_type(table: str, column: str) -> str:
    if table == "a_literature" and column == "value":
        return "float"
    if table.startswith("d_") and column == "value":
        return "str"
    if table == "validation_checks" and column in ("value", "runs", "mc_error", "seed"):
        return "str" if column == "value" else "float"
    if table == "c_asos_pairs" and column in _PAIR_FLAGS:
        return "bool"
    for kind, names in _TYPES.items():
        if column in names.split():
            return kind
    return "float"


def column_doc(column: str, table: str = "") -> str:
    if (table, column) in _TABLE_DOCS:
        return _TABLE_DOCS[table, column]
    if column in _DOCS:
        return _DOCS[column]
    base, separator, end = column.rpartition("_ci95_")
    if separator and end in _LOW_HIGH:
        of = "diff_t_minus_c" if base == "diff" else base
        return f"{_LOW_HIGH[end]} khoảng tin cậy 95% của {of}"
    raise ExportError(f"cột {column} chưa có mô tả")


# --- documents ---------------------------------------------------------------------------


def _files_of(tables: Sequence[Table], source: str) -> str:
    names = [f"`{table.name}.csv`" for table in tables if table.source == source]
    return ", ".join(names) if names else "(không có)"


def license_text(tables: Sequence[Table]) -> str:
    return f"""# Giấy phép của dữ liệu trong thư mục này

Thư mục này **chỉ chứa số tổng hợp**: số đếm, tỷ lệ, ước lượng và kết quả mô phỏng.
Không có mã người dùng và không có dữ liệu gốc. Đây là số đếm tổng hợp, nhưng một số
nhóm chỉ gồm một người (có dòng `users = 1` trong `ga4/step_user_ratio.parquet` và
`ga4/user_ratio.parquet`). Giấy phép được tách theo nguồn. Giấy phép MIT của mã nguồn
không áp dụng cho số suy ra từ Criteo, ASOS và GA4.

## Criteo Uplift v2.1: CC BY-NC-SA 4.0

Các file: {_files_of(tables, "criteo")}.

- Nguồn: <https://huggingface.co/datasets/criteo/criteo-uplift> (commit `2424920`).
- Ghi công: Eustache Diemert, Artem Betlei, Christophe Renaudin, Massih-Reza Amini,
  "A Large Scale Benchmark for Uplift Modeling", AdKDD 2018 Workshop (KDD 2018).
- Giấy phép: <https://creativecommons.org/licenses/by-nc-sa/4.0/>. Phải ghi công,
  dẫn giấy phép và nói rõ đã thay đổi gì; **không dùng cho mục đích thương mại**; bản
  sửa đổi hoặc phái sinh phải chia sẻ theo **cùng giấy phép**.
- Đã biến đổi: từ dữ liệu từng người, dự án tách lại 8 đoạn (suy luận của dự án, không
  phải thông tin được công bố) rồi tính số đếm, tỷ lệ, hiệu quả, chẩn đoán cân bằng và
  phép chia giả. Các số này là bản phái sinh và giữ CC BY-NC-SA 4.0.
- Criteo cho biết dữ liệu đã được lấy mẫu lại không đều, nên các số ở đây không phản ánh
  hiệu quả quảng cáo thật của Criteo.
- `validation_checks.csv` gồm cả phép kiểm bằng mô phỏng lẫn số đo trên Criteo; cả file
  được công bố theo CC BY-NC-SA 4.0.

## ASOS Digital Experiments Dataset: CC BY 4.0

Các file: {_files_of(tables, "asos")}.

- Nguồn: <https://osf.io/64jsb/>.
- Ghi công: C. H. Bryan Liu, Ângelo Cardoso, Paul Couturier, Emma J. McCoy,
  "ASOS Digital Experiments Dataset" (2021).
- Giấy phép: <https://creativecommons.org/licenses/by/4.0/>. Phải ghi công, dẫn giấy
  phép và nói rõ đã thay đổi gì.
- Đã biến đổi: từ số tổng hợp theo mốc thời gian, dự án tính z, biên tuần tự, rồi tóm
  tắt theo cặp so sánh và theo chỉ số. Mã thí nghiệm là mã ẩn danh của nguồn.

## Bảng không suy ra từ Criteo, ASOS hay GA4

Các file: {_files_of(tables, "project")}.

Đây là số tính từ công thức hoặc mô phỏng bằng mã nguồn của dự án (mã nguồn: giấy phép
MIT, xem `LICENSE` ở gốc kho), và vài con số trích từ công trình đã công bố, có đường
dẫn ngay trong bảng.

## GA4: giấy phép dữ liệu chưa xác minh

Các file: {_files_of(tables, "ga4")}.

Thư mục con `ga4/` chứa số tổng hợp của phễu, do `explab ga4 extract` tạo (danh sách file
và mã SHA-256 trong `ga4/manifest.json`). Các file `d_*.csv` ở trên được tính từ thư mục đó.

- Nguồn: bộ GA4 mẫu công khai của Google
  (`bigquery-public-data.ga4_obfuscated_sample_ecommerce`), mô tả tại
  <https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset>.
- Giấy phép dữ liệu: **chưa xác minh**. Trang chính thức không ghi giấy phép dữ liệu, nên
  dự án không khẳng định giấy phép nào; ở đây chỉ có số tổng hợp, có ghi nguồn. Giấy phép
  MIT của mã nguồn không được hiểu là giấy phép cho các số này.
- Đã biến đổi: từ số đếm theo ngày, thiết bị, kênh và số người, dự án tính tỷ lệ phễu,
  khoảng tin cậy, tỷ lệ nền và phép chia giả.
- Dữ liệu nguồn đã bị Google làm mờ; các số này không phải số thật của một cửa hàng.
- Không có `user_pseudo_id` hay mã định danh nào.

Các tác giả nguồn không bảo trợ hay xác nhận dự án này.
"""


def readme_text(tables: Sequence[Table]) -> str:
    lines = [
        "# Số tổng hợp cho web",
        "",
        "Tạo bằng `explab export` từ `reports/results/`; không sửa tay. Giấy phép: "
        f"[{LICENSE_FILE}]({LICENSE_FILE}). Danh sách file, số dòng, kiểu cột và mã SHA-256: "
        f"`{MANIFEST}`.",
        "",
        "Đọc bằng `explab.export.load_table(tên)`. Ô trống là không có giá trị, không phải 0. "
        "Tỷ lệ ở thang 0 đến 1.",
    ]
    for table in tables:
        lines += ["", f"## {table.name}.csv", "", table.title + ".", "", "| Cột | Mô tả |"]
        lines += ["|---|---|"]
        lines += [f"| `{c}` | {column_doc(c, table.name)} |" for c in published_columns(table)]
    return "\n".join(lines) + "\n"
