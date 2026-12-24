"""Turn the counts of a two-group experiment into one of five conclusions.

The metric is a conversion rate and **higher is better**: a fall is harm, and the minimum
detectable effect (MDE) is the smallest *increase* worth shipping.

Rules, tried in this order; the first true one wins (all comparisons are strict)
-----------------------------------------------------------------------------
    1. p-value of the group sizes (SRM) < 0.001  ->  do not use the result
    2. upper bound of the interval < 0           ->  do not ship: harm
    3. lower bound > 0                           ->  ship (say so if lower bound < MDE)
    4. upper bound < MDE                         ->  do not ship: any gain is too small
    5. otherwise                                 ->  not enough evidence, people still needed

Interval
--------
    d = p_t - p_c,   SE = sqrt(p_c (1 - p_c) / n_c + p_t (1 - p_t) / n_t),   d +- c SE

One look at the end: c = z_{1-alpha/2} = 1.96. With alpha = 0.05 two-sided, "ship" then
happens in at most alpha / 2 = 2.5% of experiments that have no effect (large samples).

Several looks: c is the O'Brien-Fleming boundary c_k of the current look (Lan-DeMets alpha
spending, see `stats.sequential`), and the single-look p-value is not reported. All looks
together then report "ship" for a useless change at most 2.5% of the time.

The looks are described by their information fractions: the share of the planned maximum
sample size collected at each look, the current one last. `equal_looks` builds them when
only the number of looks is known. It assumes that the same number of people arrived between
any two looks. When that is not so, the earlier fractions, and therefore c_k, are only
approximate. The maximum sample size and the timing of the looks must not be chosen because
of the results already seen.

MDE
---
Given in absolute terms (0.005 = 0.5 percentage points) or relative to the control rate
(0.10 = +10%). A relative MDE becomes absolute with the *measured* control rate:
MDE_abs = MDE_rel * p_c. With no control conversions that is impossible; rule 4 is then
skipped, the others still apply.

People still needed (rule 5)
----------------------------
`stats.power.sample_size` with the measured control rate, the MDE, the planned split, power
80% and, for several looks, the inflation factor of `stats.sequential.sequential_design`,
minus the people already in the experiment (never below 0). For that factor the looks are
assumed to continue at their average spacing up to the maximum. The observed effect is never
used: "power" computed from it only restates the result.

Assumptions
-----------
Random assignment with the planned shares, each person counted once and independent of the
others, groups large enough for the normal approximation. When a group has fewer than 10
conversions or 10 non-conversions the same five rules are applied, but the result carries a
prominent warning: the interval may be wrong and "ship" can then be far more frequent than
2.5%, especially with very unequal groups.

The 2.5% is a large-sample figure. With unequal groups and a low rate, the skewed count of the
smaller group pushes one of the two wrong verdicts above it, even when every cell has 10 or
more: a small control group inflates false "ship", a small treatment group false "harm" (exact
values for 2,000 against 18,000 people at a 1% rate: 4.5% on the inflated side, 1.3% on the
other). A second prominent warning covers this: one group at least twice the other and fewer
than 200 conversions (or non-conversions) in the smaller one.

Passing rule 1 only says that the group sizes match the plan, not that the groups are alike.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from numbers import Integral, Real

from explab.stats.power import sample_size
from explab.stats.proportions import ProportionComparison, compare_proportions
from explab.stats.sequential import (
    INFORMATION_DECIMALS,
    MIN_INFORMATION_STEP,
    sequential_boundaries,
    sequential_design,
)
from explab.stats.srm import SRM_THRESHOLD, SrmResult, srm_test

ALPHA = 0.05
POWER = 0.8
# More looks than this make the boundary integration too slow for an interactive page.
MAX_LOOKS = 100
# With unequal groups the z statistic is skewed, so one of the two wrong verdicts becomes more
# frequent than 2.5%. Warn when the larger group is at least this many times the smaller one
# and the smaller cell of the smaller group is below this count. Without a warning the exact
# one-sided false rate at a 1% rate stays at most about 3.1% (ratios up to 9 to 1).
UNEQUAL_GROUPS_RATIO = 2
UNEQUAL_GROUPS_MIN_CELL = 200

_TOO_MANY_PEOPLE = (
    "Số người đã thu thập vượt cỡ mẫu tối đa đã định. Hãy phân tích số liệu đến đúng cỡ mẫu "
    "tối đa, hoặc kiểm tra lại cỡ mẫu tối đa bạn nhập."
)


class Verdict(StrEnum):
    """Stable codes for programs; the Vietnamese wording lives in the text functions."""

    DO_NOT_USE = "do_not_use_srm"
    DO_NOT_SHIP_HARM = "do_not_ship_harm"
    SHIP = "ship"
    DO_NOT_SHIP_BELOW_MDE = "do_not_ship_below_mde"
    INCONCLUSIVE = "inconclusive"


RULE_NUMBERS = {verdict: number for number, verdict in enumerate(Verdict, start=1)}


@dataclass(frozen=True)
class Note:
    code: str  # stable, for programs
    text: str  # Vietnamese
    prominent: bool = False  # show it as a warning, not as small print


@dataclass(frozen=True)
class DecisionNumbers:
    """What the rules used. Rates and differences are on 0 to 1, treatment minus control."""

    control_conversions: int
    control_users: int
    treatment_conversions: int
    treatment_users: int
    control_rate: float
    treatment_rate: float
    difference: float
    difference_ci: tuple[float, float] | None  # None when there is no variation
    relative_lift: float | None
    relative_mde: float | None  # as entered; None when entered in absolute terms
    absolute_mde: float | None  # None when a relative MDE could not be converted
    treatment_share: float  # planned
    srm_p_value: float
    critical_value: float  # c in d +- c * SE
    p_value: float | None  # single look only
    information_fractions: tuple[float, ...] | None  # None for one look at the end
    alpha: float
    power: float


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    rule: int  # 1 to 5
    headline: str
    reason: str
    numbers: DecisionNumbers
    required_users: int | None  # both groups; rule 5 only
    additional_users: int | None  # rule 5 only; 0 when already large enough
    notes: tuple[Note, ...]


# --------------------------------------------------------------------------------------------
# The rules
# --------------------------------------------------------------------------------------------


def apply_rules(
    srm_p_value: float,
    difference_ci: tuple[float, float] | None,
    absolute_mde: float | None,
) -> Verdict:
    """The five rules on their three ingredients, nothing else."""
    if srm_p_value < SRM_THRESHOLD:
        return Verdict.DO_NOT_USE
    if difference_ci is None:
        return Verdict.INCONCLUSIVE
    lower, upper = difference_ci
    if upper < 0:
        return Verdict.DO_NOT_SHIP_HARM
    if lower > 0:
        return Verdict.SHIP
    if absolute_mde is not None and upper < absolute_mde:
        return Verdict.DO_NOT_SHIP_BELOW_MDE
    return Verdict.INCONCLUSIVE


# --------------------------------------------------------------------------------------------
# Input checks (messages are shown to the person using the web page)
# --------------------------------------------------------------------------------------------


def _count(label: str, value: object, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{label} phải là số nguyên từ {minimum} trở lên, đang là {value!r}.")
    return int(value)


def _group(name: str, conversions: object, users: object) -> tuple[int, int]:
    n = _count(f"Số người nhóm {name}", users, minimum=1)
    x = _count(f"Số chuyển đổi nhóm {name}", conversions, minimum=0)
    if x > n:
        raise ValueError(f"Số chuyển đổi nhóm {name} ({x}) không được lớn hơn số người ({n}).")
    return x, n


def _check_mde(relative_mde: float | None, absolute_mde: float | None) -> None:
    if (relative_mde is None) == (absolute_mde is None):
        raise ValueError(
            "Hãy nhập đúng một trong hai: mức tăng tương đối hoặc mức tăng theo điểm %."
        )
    value = relative_mde if absolute_mde is None else absolute_mde
    if not (isinstance(value, Real) and math.isfinite(value) and value > 0):
        raise ValueError(f"Mức tăng nhỏ nhất bạn cần phải là một số lớn hơn 0, đang là {value!r}.")
    if absolute_mde is not None and absolute_mde >= 1:
        raise ValueError("Mức tăng theo điểm % phải nhỏ hơn 100 điểm %.")


def _check_share(treatment_share: float) -> float:
    if not (isinstance(treatment_share, Real) and 0 < treatment_share < 1):
        raise ValueError(
            f"Tỷ lệ chia cho nhóm thử phải nằm giữa 0 và 1, đang là {treatment_share!r}."
        )
    return float(treatment_share)


def _check_looks(information_fractions: Sequence[float] | None) -> tuple[float, ...] | None:
    """None for a single look at the end, otherwise the checked fractions."""
    if information_fractions is None:
        return None
    if not 1 <= len(information_fractions) <= MAX_LOOKS:
        raise ValueError(f"Số lần nhìn phải từ 1 đến {MAX_LOOKS}.")
    previous, checked = 0.0, []
    for value in information_fractions:
        now = round(float(value), INFORMATION_DECIMALS)
        if now > 1:
            raise ValueError(_TOO_MANY_PEOPLE)
        # The negated form also rejects nan.
        if not now - previous >= MIN_INFORMATION_STEP - 10.0**-INFORMATION_DECIMALS:
            raise ValueError(
                "Phần dữ liệu ở các lần nhìn phải lớn hơn 0 và tăng dần, mỗi lần ít nhất "
                f"{_number(MIN_INFORMATION_STEP * 100, 2)}% cỡ mẫu tối đa."
            )
        checked.append(now)
        previous = now
    return None if checked == [1.0] else tuple(checked)


def equal_looks(looks_so_far: int, *, current_users: int, maximum_users: int) -> tuple[float, ...]:
    """Information fractions of equally spaced looks, the last one being now.

    fraction of look i = (current_users / maximum_users) * i / looks_so_far
    """
    looks = _count("Số lần đã nhìn", looks_so_far, minimum=1)
    if looks > MAX_LOOKS:
        raise ValueError(f"Số lần đã nhìn không được quá {MAX_LOOKS}, đang là {looks}.")
    current = _count("Số người hiện có", current_users, minimum=1)
    maximum = _count("Cỡ mẫu tối đa", maximum_users, minimum=1)
    if current > maximum:
        raise ValueError(_TOO_MANY_PEOPLE)
    return tuple(current * i / (maximum * looks) for i in range(1, looks + 1))


# --------------------------------------------------------------------------------------------
# People still needed
# --------------------------------------------------------------------------------------------


def _planned_schedule(fractions: tuple[float, ...]) -> tuple[float, ...]:
    """The looks made, continued at their average spacing until information 1."""
    now, made = fractions[-1], len(fractions)
    if now == 1:
        return fractions
    if 1 - now < MIN_INFORMATION_STEP:
        return (*fractions[:-1], 1.0)
    spacing = now / made
    remaining = math.ceil((1 - now) / spacing - 1e-9)
    most_that_fit = int((1 - now) / (2 * MIN_INFORMATION_STEP))
    remaining = max(1, min(remaining, MAX_LOOKS - made, most_that_fit))
    step = (1 - now) / remaining
    return (*fractions, *(now + step * i for i in range(1, remaining)), 1.0)


def _required_users(numbers: DecisionNumbers) -> int | None:
    """Total of both groups, or None when the measured rates do not allow the formula."""
    mde, rate = numbers.absolute_mde, numbers.control_rate
    if mde is None or not 0 < rate < 1 or rate + mde >= 1:
        return None
    inflation = 1.0
    if numbers.information_fractions is not None:
        schedule = _planned_schedule(numbers.information_fractions)
        inflation = sequential_design(schedule, ALPHA, POWER).inflation_factor
    return sample_size(
        baseline_rate=rate,
        absolute_mde=mde,
        alpha=ALPHA,
        power=POWER,
        treatment_share=numbers.treatment_share,
        sequential_inflation=max(inflation, 1.0),
    ).total_users


# --------------------------------------------------------------------------------------------
# Vietnamese wording
# --------------------------------------------------------------------------------------------


def _number(value: float, decimals: int, *, signed: bool = False) -> str:
    """Decimal comma and dot between thousands."""
    text = f"{value:{'+' if signed else ''},.{decimals}f}"
    if float(text.replace(",", "")) == 0:  # neither "+0,00" nor "-0,00"
        text = text.lstrip("+-")
    return text.translate(str.maketrans(",.", ".,"))


def _decimals_to_tell_apart(*values: float) -> int:
    """Decimals (at least 2) so that small values are not "0,00" and unequal ones differ."""
    smallest = min((abs(v) for v in values if v != 0), default=1.0)
    decimals = 2 if smallest >= 0.1 else min(1 - math.floor(math.log10(smallest)), 8)
    distinct = set(values)
    while decimals < 8 and len({f"{v:.{decimals}f}" for v in distinct}) < len(distinct):
        decimals += 1
    return decimals


def _people(count: int) -> str:
    return _number(count, 0)


def _share(value: float, decimals: int) -> str:
    """A percentage without trailing zeros: "50", "52,5"."""
    text = _number(value, decimals)
    return text.rstrip("0").rstrip(",") if "," in text else text


def _split_text(numbers: DecisionNumbers) -> str:
    total = numbers.control_users + numbers.treatment_users
    observed = 100 * numbers.treatment_users / total
    planned = 100 * numbers.treatment_share
    decimals = _decimals_to_tell_apart(observed, planned)
    return (
        f"Bạn định chia {_share(planned, decimals)}% cho nhóm thử, nhưng thực tế nhóm thử có "
        f"{_people(numbers.treatment_users)} người ({_share(observed, decimals)}%) và nhóm "
        f"chứng có {_people(numbers.control_users)} người."
    )


def _mde_points(numbers: DecisionNumbers, decimals: int) -> str:
    return f"{_number(100 * numbers.absolute_mde, decimals)} điểm %"


def _interval_decimals(numbers: DecisionNumbers) -> int:
    values = [100 * bound for bound in numbers.difference_ci]
    if numbers.absolute_mde is not None:
        values.append(100 * numbers.absolute_mde)
    return _decimals_to_tell_apart(*values)


def _measured_text(numbers: DecisionNumbers) -> str:
    """The two rates, their difference and the interval."""
    decimals = _interval_decimals(numbers)
    lower, upper = (_number(100 * b, decimals, signed=True) for b in numbers.difference_ci)
    interval = "Khoảng tin cậy 95%"
    if numbers.information_fractions is not None:
        interval = "Khoảng tin cậy (đã nới rộng vì nhìn nhiều lần)"
    return (
        f"Tỷ lệ chuyển đổi: nhóm chứng {_number(100 * numbers.control_rate, 2)}%, nhóm thử "
        f"{_number(100 * numbers.treatment_rate, 2)}%, chênh "
        f"{_number(100 * numbers.difference, decimals, signed=True)} điểm %. "
        f"{interval}: từ {lower} đến {upper} điểm %."
    )


def _needed_text(numbers: DecisionNumbers, required: int | None) -> str:
    if required is None:
        if numbers.absolute_mde is None or numbers.control_rate == 0:
            why = "nhóm chứng chưa có ai chuyển đổi"
        elif numbers.control_rate == 1:
            why = "mọi người ở nhóm chứng đều đã chuyển đổi"
        else:
            why = "tỷ lệ của nhóm chứng cộng mức bạn cần đã từ 100% trở lên"
        return f"Chưa tính được số người cần thêm vì {why}."

    missing = required - numbers.control_users - numbers.treatment_users
    if missing <= 0:
        return (
            f"Số người đã đạt hoặc vượt mức dự tính ({_people(required)}) mà kết quả vẫn chưa "
            "rõ. Hãy quyết định theo chi phí và rủi ro, hoặc làm một thí nghiệm mới lớn hơn."
        )
    mde = _mde_points(numbers, _decimals_to_tell_apart(100 * numbers.absolute_mde))
    power_goal = f"để có 80% khả năng phát hiện mức tăng {mde} nếu nó có thật."
    fractions = numbers.information_fractions
    if fractions is not None and fractions[-1] == 1:
        return (
            "Thí nghiệm này đã đến cỡ mẫu tối đa. Một thí nghiệm mới cần khoảng "
            f"{_people(required)} người (cả hai nhóm cộng lại) {power_goal}"
        )
    return (
        f"Còn thiếu khoảng {_people(missing)} người (cả hai nhóm cộng lại cần khoảng "
        f"{_people(required)}) {power_goal}"
    )


def _headline_and_reason(
    verdict: Verdict, numbers: DecisionNumbers, required: int | None
) -> tuple[str, str]:
    if verdict is Verdict.DO_NOT_USE:
        return (
            "Không dùng kết quả này: số người hai nhóm lệch so với tỷ lệ chia dự kiến.",
            f"{_split_text(numbers)} Lệch cỡ này rất khó xảy ra do may rủi. Hãy tìm lỗi ở khâu "
            "chia nhóm hoặc ghi số liệu, sửa rồi chạy lại. Nếu bạn định chia theo tỷ lệ khác, "
            "hãy nhập lại tỷ lệ đó.",
        )
    if numbers.difference_ci is None:
        return (
            "Chưa đủ bằng chứng để quyết định.",
            "Số liệu không có biến động (trong mỗi nhóm, hoặc không ai chuyển đổi, hoặc ai "
            "cũng chuyển đổi) nên không tính được khoảng tin cậy. "
            f"{_needed_text(numbers, required)}",
        )

    measured = _measured_text(numbers)
    if verdict is Verdict.DO_NOT_SHIP_HARM:
        return (
            "Không tung: bản mới đang làm giảm tỷ lệ chuyển đổi.",
            f"{measured} Cả khoảng này đều nằm dưới 0.",
        )
    if verdict is Verdict.SHIP:
        reason = f"{measured} Cả khoảng này đều nằm trên 0."
        if _may_be_below_mde(numbers):
            mde = _mde_points(numbers, _interval_decimals(numbers))
            reason += f" Tuy vậy, mức tăng thật có thể nhỏ hơn mức bạn cần ({mde})."
        return "Tung được: bản mới làm tăng tỷ lệ chuyển đổi.", reason

    if verdict is Verdict.DO_NOT_SHIP_BELOW_MDE:
        mde = _mde_points(numbers, _interval_decimals(numbers))
        return (
            "Không tung: nếu bản mới có lợi thì mức lợi cũng nhỏ hơn mức bạn cần.",
            f"{measured} Ngay cả đầu trên của khoảng cũng thấp hơn mức bạn cần ({mde}).",
        )

    contains = "Khoảng này vẫn chứa khả năng bản mới không làm tăng gì"
    if numbers.absolute_mde is not None:
        mde = _mde_points(numbers, _interval_decimals(numbers))
        contains += f", lẫn khả năng tăng đạt mức bạn cần ({mde})"
    return (
        "Chưa đủ bằng chứng để quyết định.",
        f"{measured} {contains}. {_needed_text(numbers, required)}",
    )


def _may_be_below_mde(numbers: DecisionNumbers) -> bool:
    return numbers.absolute_mde is not None and numbers.difference_ci[0] < numbers.absolute_mde


def _skewed_by_unequal_groups(numbers: DecisionNumbers) -> bool:
    small, large = sorted(
        [
            (numbers.control_users, numbers.control_conversions),
            (numbers.treatment_users, numbers.treatment_conversions),
        ]
    )
    users, conversions = small
    return (
        large[0] >= UNEQUAL_GROUPS_RATIO * users
        and min(conversions, users - conversions) < UNEQUAL_GROUPS_MIN_CELL
    )


def _unequal_groups_note(numbers: DecisionNumbers) -> Note:
    if numbers.control_users < numbers.treatment_users:
        group, mistake = "chứng", '"tung được"'
    else:
        group, mistake = "thử", '"bản mới đang gây hại"'
    return Note(
        "unequal_groups_few_conversions",
        f"Cảnh báo: hai nhóm lệch cỡ, và nhóm {group} (nhóm nhỏ hơn) có dưới "
        f"{UNEQUAL_GROUPS_MIN_CELL} người chuyển đổi hoặc dưới {UNEQUAL_GROUPS_MIN_CELL} người "
        f"không chuyển đổi. Khi đó dễ báo nhầm {mistake} hơn bình thường.",
        prominent=True,
    )


def _notes(
    verdict: Verdict,
    numbers: DecisionNumbers,
    comparison: ProportionComparison,
    required: int | None,
) -> tuple[Note, ...]:
    notes = []
    if "small_cell_count" in comparison.warnings:
        notes.append(
            Note(
                "small_counts",
                "Cảnh báo: số quá ít (có nhóm dưới 10 người chuyển đổi, hoặc dưới 10 người "
                "không chuyển đổi). Khoảng tin cậy và kết luận có thể sai; đừng quyết định chỉ "
                "dựa vào kết quả này.",
                prominent=True,
            )
        )
    elif _skewed_by_unequal_groups(numbers):
        notes.append(_unequal_groups_note(numbers))
    if numbers.absolute_mde is None:
        notes.append(
            Note(
                "relative_mde_unusable",
                "Nhóm chứng chưa có ai chuyển đổi nên không đổi được mức tăng tương đối ra điểm "
                "%. Hãy nhập mức bạn cần theo điểm %.",
                prominent=True,
            )
        )
    if verdict is Verdict.SHIP and _may_be_below_mde(numbers):
        notes.append(Note("may_be_below_mde", "Mức tăng thật có thể nhỏ hơn mức bạn cần."))
    if numbers.information_fractions is not None:
        notes.append(
            Note(
                "repeated_looks",
                "Khoảng tin cậy đã tính cho việc nhìn nhiều lần. Điều này chỉ đúng khi cỡ mẫu "
                "tối đa và lịch nhìn được chọn mà không dựa vào kết quả đã thấy.",
            )
        )
    if verdict is Verdict.INCONCLUSIVE:
        notes.extend(_next_step_notes(numbers, required))
    if verdict is not Verdict.DO_NOT_USE:
        notes.append(
            Note(
                "srm_passed_only",
                "Số người hai nhóm khớp tỷ lệ chia dự kiến, nhưng như vậy chưa đủ để chắc hai "
                "nhóm giống nhau.",
            )
        )
    return tuple(notes)


def _next_step_notes(numbers: DecisionNumbers, required: int | None) -> list[Note]:
    """What to watch out for before collecting more people."""
    users = numbers.control_users + numbers.treatment_users
    fractions = numbers.information_fractions
    if fractions is None:
        if required is not None and required <= users:
            return []
        return [
            Note(
                "rerun_is_another_look",
                "Nếu chạy thêm rồi xem lại thì đó là nhìn nhiều lần: khi tính lại, hãy khai cả "
                "lần xem này, nếu không sẽ dễ báo nhầm là có tăng.",
            )
        ]
    if fractions[-1] == 1:
        return [
            Note(
                "planned_maximum_reached",
                "Đã đến cỡ mẫu tối đa bạn định trước. Đừng nối thêm người vào thí nghiệm này; "
                "nếu cần, hãy làm một thí nghiệm mới.",
                prominent=True,
            )
        ]
    planned_maximum = users / fractions[-1]
    if required is not None and required > planned_maximum * (1 + 1e-9):
        return [
            Note(
                "planned_maximum_too_small",
                f"Cỡ mẫu tối đa bạn định (khoảng {_people(round(planned_maximum))} người) nhỏ "
                f"hơn mức cần (khoảng {_people(required)}), nên chạy hết lịch có thể vẫn chưa "
                "kết luận được.",
                prominent=True,
            )
        ]
    return []


# --------------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------------


def decide(
    *,
    control_conversions: int,
    control_users: int,
    treatment_conversions: int,
    treatment_users: int,
    relative_mde: float | None = None,
    absolute_mde: float | None = None,
    treatment_share: float = 0.5,
    information_fractions: Sequence[float] | None = None,
) -> Decision:
    """Apply the five rules (see the module docstring).

    Give exactly one of `relative_mde` and `absolute_mde`. `treatment_share` is the planned
    share of the treatment group, never estimated from the data. Leave
    `information_fractions` as None when the result is looked at only once, at the end.

    Raises ValueError with a Vietnamese message for inputs that make no sense.
    """
    x_c, n_c = _group("chứng", control_conversions, control_users)
    x_t, n_t = _group("thử", treatment_conversions, treatment_users)
    _check_mde(relative_mde, absolute_mde)
    share = _check_share(treatment_share)
    fractions = _check_looks(information_fractions)

    srm: SrmResult = srm_test([n_c, n_t], [1 - share, share])
    critical_value = None
    if fractions is not None:
        critical_value = sequential_boundaries(fractions, ALPHA).z_bounds[-1]
    comparison = compare_proportions(
        control_conversions=x_c,
        control_users=n_c,
        treatment_conversions=x_t,
        treatment_users=n_t,
        alpha=ALPHA,
        critical_value=critical_value,
    )
    if relative_mde is not None and x_c > 0:
        absolute_mde = relative_mde * comparison.control_rate

    numbers = DecisionNumbers(
        control_conversions=x_c,
        control_users=n_c,
        treatment_conversions=x_t,
        treatment_users=n_t,
        control_rate=comparison.control_rate,
        treatment_rate=comparison.treatment_rate,
        difference=comparison.difference,
        difference_ci=comparison.difference_ci,
        relative_lift=comparison.relative_lift,
        relative_mde=relative_mde,
        absolute_mde=absolute_mde,
        treatment_share=share,
        srm_p_value=srm.p_value,
        critical_value=comparison.critical_value,
        p_value=None if fractions is not None else comparison.p_value,
        information_fractions=fractions,
        alpha=ALPHA,
        power=POWER,
    )
    verdict = apply_rules(srm.p_value, numbers.difference_ci, numbers.absolute_mde)

    required = additional = None
    if verdict is Verdict.INCONCLUSIVE:
        required = _required_users(numbers)
        if required is not None:
            additional = max(0, required - n_c - n_t)
    headline, reason = _headline_and_reason(verdict, numbers, required)

    return Decision(
        verdict=verdict,
        rule=RULE_NUMBERS[verdict],
        headline=headline,
        reason=reason,
        numbers=numbers,
        required_users=required,
        additional_users=additional,
        notes=_notes(verdict, numbers, comparison, required),
    )
