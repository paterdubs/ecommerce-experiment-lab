"""Tests for the web decision rules.

Expected values are worked out by hand in the comments. The usual quantities are
    SE   = sqrt(p_c (1 - p_c) / n_c + p_t (1 - p_t) / n_t)
    CI   = d -+ 1.959964 SE,  d = p_t - p_c
"""

from __future__ import annotations

import math
import re

import numpy as np
import pytest
from scipy.stats import binom

from explab.decision import Decision, Verdict, apply_rules, decide, equal_looks
from explab.stats.sequential import sequential_boundaries, sequential_design

FOURTEEN_LOOKS = tuple((k + 1) / 14 for k in range(14))


def run(x_c, n_c, x_t, n_t, **kwargs) -> Decision:
    if "relative_mde" not in kwargs:
        kwargs.setdefault("absolute_mde", 0.005)
    return decide(
        control_conversions=x_c,
        control_users=n_c,
        treatment_conversions=x_t,
        treatment_users=n_t,
        **kwargs,
    )


def note_codes(result: Decision) -> set[str]:
    return {note.code for note in result.notes}


def all_text(result: Decision) -> str:
    return " ".join([result.headline, result.reason, *(note.text for note in result.notes)])


# --------------------------------------------------------------------------------------------
# Rule 1: sample ratio mismatch. X2 = (n_t - n_c)^2 / N for a 50/50 plan; p < 0.001 is
# X2 > 10.828.
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x_c", "n_c", "x_t", "n_t", "share"),
    [
        (475, 9_500, 525, 10_500, 0.5),  # X2 = 1000^2 / 20000 = 50
        (50, 800, 90, 1_200, 0.5),  # X2 = 400^2 / 2000 = 80
        (500, 10_000, 500, 10_000, 0.85),  # expected 3000 / 17000, X2 far above 10.8
    ],
)
def test_rule_1_mismatch(x_c, n_c, x_t, n_t, share):
    result = run(x_c, n_c, x_t, n_t, treatment_share=share)

    assert (result.verdict, result.rule) == (Verdict.DO_NOT_USE, 1)
    assert result.numbers.srm_p_value < 0.001
    assert result.numbers.treatment_share == share
    assert result.additional_users is None
    assert "srm_passed_only" not in note_codes(result)


def test_rule_1_both_sides_of_the_boundary():
    # N = 10000: |diff| = 330 gives X2 = 10.89 (flagged), 328 gives 10.76 (not flagged).
    assert run(240, 4_835, 260, 5_165).rule == 1
    assert run(240, 4_836, 260, 5_164).rule != 1


def test_rule_1_is_strict_at_the_threshold():
    ci = (-0.01, 0.01)
    assert apply_rules(0.001, ci, 0.005) != Verdict.DO_NOT_USE
    assert apply_rules(math.nextafter(0.001, 0), ci, 0.005) == Verdict.DO_NOT_USE


# --------------------------------------------------------------------------------------------
# Rule 2: the upper bound is below 0
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x_c", "n_c", "x_t", "n_t", "interval"),
    [
        # SE^2 = (.06*.94 + .05*.95)/1e4, SE = .0032234, half width .0063178
        (600, 10_000, 500, 10_000, (-0.016318, -0.003682)),
        # SE^2 = (.1275 + .09)/1000 = .0002175, SE = .014748, half width .028905
        (150, 1_000, 100, 1_000, (-0.078905, -0.021095)),
        # SE^2 = (.09 + .0736)/5000 = 3.272e-5, SE = .0057201, half width .011211
        (500, 5_000, 400, 5_000, (-0.031211, -0.008789)),
    ],
)
def test_rule_2_harm(x_c, n_c, x_t, n_t, interval):
    result = run(x_c, n_c, x_t, n_t)

    assert (result.verdict, result.rule) == (Verdict.DO_NOT_SHIP_HARM, 2)
    assert result.numbers.difference_ci == pytest.approx(interval, abs=2e-6)


def test_rule_2_both_sides_of_the_boundary():
    # control 500/10000. 441: d = -.0059, half width .0058686, upper -.0000314.
    # 442: d = -.0058, half width .0058716, upper +.0000716.
    assert run(500, 10_000, 441, 10_000).rule == 2
    assert run(500, 10_000, 442, 10_000).rule != 2


def test_rule_2_is_strict_at_zero():
    assert apply_rules(1.0, (-0.02, 0.0), 0.01) == Verdict.DO_NOT_SHIP_BELOW_MDE
    assert apply_rules(1.0, (-0.02, -1e-12), 0.01) == Verdict.DO_NOT_SHIP_HARM


# --------------------------------------------------------------------------------------------
# Rule 3: the lower bound is above 0
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x_c", "n_c", "x_t", "n_t", "share", "interval"),
    [
        (500, 10_000, 600, 10_000, 0.5, (0.003682, 0.016318)),
        (100, 1_000, 150, 1_000, 0.5, (0.021095, 0.078905)),
        # 10% vs 13%: SE^2 = .09/1500 + .1131/8500 = 7.3306e-5, SE = .008562
        (150, 1_500, 1_105, 8_500, 0.85, (0.013219, 0.046781)),
    ],
)
def test_rule_3_ship(x_c, n_c, x_t, n_t, share, interval):
    result = run(x_c, n_c, x_t, n_t, treatment_share=share, absolute_mde=0.002)

    assert (result.verdict, result.rule) == (Verdict.SHIP, 3)
    assert result.numbers.difference_ci == pytest.approx(interval, abs=2e-6)
    assert "may_be_below_mde" not in note_codes(result)


def test_rule_3_says_when_the_gain_may_be_too_small():
    result = run(500, 10_000, 600, 10_000, absolute_mde=0.005)  # lower bound .0037

    assert result.verdict == Verdict.SHIP
    assert "may_be_below_mde" in note_codes(result)
    assert "có thể nhỏ hơn mức bạn cần" in result.reason


def test_rule_3_both_sides_of_the_boundary():
    # control 500/10000. 563: d = .0063, half width .0062174, lower +.000083.
    # 562: d = .0062, half width .0062147, lower -.000015.
    assert run(500, 10_000, 563, 10_000).rule == 3
    assert run(500, 10_000, 562, 10_000).rule != 3


def test_rule_3_is_strict_at_zero():
    assert apply_rules(1.0, (0.0, 0.02), 0.01) == Verdict.INCONCLUSIVE
    assert apply_rules(1.0, (1e-12, 0.02), 0.01) == Verdict.SHIP


# --------------------------------------------------------------------------------------------
# Rule 4: the upper bound is below the MDE
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x_c", "n_c", "x_t", "n_t", "mde", "interval"),
    [
        # 5% vs 5%: SE^2 = 2*.0475/20000, SE = .0021794, half width .0042716
        (1_000, 20_000, 1_000, 20_000, {"absolute_mde": 0.005}, (-0.0042716, 0.0042716)),
        # 10% vs 10.05%: SE = .0013431; a 5% relative MDE is .005 absolute
        (10_000, 100_000, 10_050, 100_000, {"relative_mde": 0.05}, (-0.0021325, 0.0031325)),
        # 20% vs 19.5%: SE^2 = (.16 + .156975)/1e4, SE = .0056300
        (2_000, 10_000, 1_950, 10_000, {"absolute_mde": 0.01}, (-0.016035, 0.006035)),
    ],
)
def test_rule_4_gain_below_mde(x_c, n_c, x_t, n_t, mde, interval):
    result = run(x_c, n_c, x_t, n_t, **mde)

    assert (result.verdict, result.rule) == (Verdict.DO_NOT_SHIP_BELOW_MDE, 4)
    assert result.numbers.difference_ci == pytest.approx(interval, abs=2e-6)
    assert result.additional_users is None


def test_rule_4_both_sides_of_the_boundary():
    # upper bound .0042716
    assert run(1_000, 20_000, 1_000, 20_000, absolute_mde=0.00428).rule == 4
    assert run(1_000, 20_000, 1_000, 20_000, absolute_mde=0.00427).rule == 5


def test_rule_4_is_strict_at_the_mde():
    assert apply_rules(1.0, (-0.01, 0.01), 0.01) == Verdict.INCONCLUSIVE
    assert apply_rules(1.0, (-0.01, math.nextafter(0.01, 0)), 0.01) == (
        Verdict.DO_NOT_SHIP_BELOW_MDE
    )


# --------------------------------------------------------------------------------------------
# Rule 5 and the number of people still needed.
# n per group = (1.959964 + 0.841621)^2 = 7.848879, times the variance sum, over MDE^2.
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x_c", "n_c", "x_t", "n_t", "mde", "required", "additional"),
    [
        # 7.848879 * (.0475 + .0564) / .01^2 = 8154.99 -> 8155 per group
        (50, 1_000, 60, 1_000, {"absolute_mde": 0.01}, 16_310, 14_310),
        # 7.848879 * (.09 + .11*.89) / .01^2 = 14748.04 -> 14749 per group
        (200, 2_000, 210, 2_000, {"relative_mde": 0.10}, 29_498, 25_498),
        # 10% vs 10.5% on 15000 each: interval (-.00186, .01186), already above 14749
        (1_500, 15_000, 1_575, 15_000, {"absolute_mde": 0.01}, 29_498, 0),
    ],
)
def test_rule_5_people_still_needed(x_c, n_c, x_t, n_t, mde, required, additional):
    result = run(x_c, n_c, x_t, n_t, **mde)

    assert (result.verdict, result.rule) == (Verdict.INCONCLUSIVE, 5)
    assert result.required_users == required
    assert result.additional_users == additional


def test_rule_5_when_already_large_enough_says_so():
    result = run(1_500, 15_000, 1_575, 15_000, absolute_mde=0.01)

    assert "đã đạt hoặc vượt" in result.reason
    assert "rerun_is_another_look" not in note_codes(result)


def test_no_variation_has_its_own_reason():
    for x_c, x_t in [(0, 0), (1_000, 1_000), (0, 1_000)]:
        result = run(x_c, 1_000, x_t, 1_000)

        assert result.verdict == Verdict.INCONCLUSIVE
        assert result.numbers.difference_ci is None
        assert "không có biến động" in result.reason
        assert "small_counts" in note_codes(result)


def test_order_of_the_rules():
    srm, harm, below = 1e-6, (-0.02, -0.01), (0.001, 0.002)
    assert apply_rules(srm, harm, 0.01) == Verdict.DO_NOT_USE  # rules 1 and 2
    assert apply_rules(srm, (0.01, 0.02), 0.005) == Verdict.DO_NOT_USE  # rules 1 and 3
    assert apply_rules(1.0, harm, 0.01) == Verdict.DO_NOT_SHIP_HARM  # rules 2 and 4
    assert apply_rules(1.0, below, 0.01) == Verdict.SHIP  # rules 3 and 4
    assert apply_rules(srm, None, None) == Verdict.DO_NOT_USE
    assert apply_rules(1.0, None, 0.01) == Verdict.INCONCLUSIVE


# --------------------------------------------------------------------------------------------
# MDE handling
# --------------------------------------------------------------------------------------------


def test_relative_mde_uses_the_measured_control_rate():
    result = run(500, 10_000, 600, 10_000, relative_mde=0.10)

    assert result.numbers.relative_mde == 0.10
    assert result.numbers.absolute_mde == pytest.approx(0.005)


def test_relative_mde_without_control_conversions():
    result = run(0, 1_000, 2, 1_000, relative_mde=0.10)

    assert result.verdict == Verdict.INCONCLUSIVE
    assert result.numbers.absolute_mde is None
    assert result.required_users is None
    assert "relative_mde_unusable" in note_codes(result)
    # Rules that do not need the MDE still work.
    assert run(0, 1_000, 40, 1_000, relative_mde=0.10).verdict == Verdict.SHIP


def test_missing_people_cannot_be_computed_without_a_baseline():
    result = run(0, 1_000, 2, 1_000, absolute_mde=0.001)

    assert result.verdict == Verdict.INCONCLUSIVE
    assert result.additional_users is None
    assert "Chưa tính được" in result.reason


def test_everyone_converting_cannot_gain():
    result = run(1_000, 1_000, 990, 1_000)

    assert result.verdict == Verdict.DO_NOT_SHIP_HARM


# --------------------------------------------------------------------------------------------
# Several looks
# --------------------------------------------------------------------------------------------


def test_sequential_look_uses_the_obrien_fleming_boundary():
    # z = .01 / .0032234 = 3.10. Published bounds for 5 equal looks: 4.877, 3.357, 2.680.
    first = run(500, 10_000, 600, 10_000, information_fractions=(0.2,))
    third = run(500, 10_000, 600, 10_000, information_fractions=(0.2, 0.4, 0.6))

    assert first.verdict == Verdict.INCONCLUSIVE
    assert first.numbers.critical_value == pytest.approx(4.877, abs=0.002)
    assert third.verdict == Verdict.SHIP
    assert third.numbers.critical_value == pytest.approx(2.680, abs=0.002)
    assert third.numbers.difference_ci == pytest.approx(
        (0.01 - 2.680 * 0.0032234, 0.01 + 2.680 * 0.0032234), abs=2e-5
    )
    assert third.numbers.p_value is None
    assert "repeated_looks" in note_codes(third)


def test_one_final_look_is_the_ordinary_interval():
    plain = run(500, 10_000, 600, 10_000)
    final = run(500, 10_000, 600, 10_000, information_fractions=(1.0,))

    assert plain.numbers.critical_value == pytest.approx(1.959964, abs=1e-6)
    assert final.numbers.difference_ci == pytest.approx(plain.numbers.difference_ci, abs=1e-9)
    assert "repeated_looks" not in note_codes(final)


def test_required_users_include_the_sequential_inflation():
    looks = (0.2, 0.4)
    result = run(50, 1_000, 60, 1_000, absolute_mde=0.01, information_fractions=looks)
    # The looks continue at the same spacing up to the maximum: 5 in all.
    inflation = sequential_design((0.2, 0.4, 0.6, 0.8, 1.0)).inflation_factor

    assert result.required_users == 2 * math.ceil(inflation * 8154.985)
    assert result.additional_users == result.required_users - 2_000
    # 2000 people are 40% of the planned maximum (5000), far below what is needed.
    assert "planned_maximum_too_small" in note_codes(result)


def test_inconclusive_at_the_planned_maximum():
    result = run(50, 1_000, 60, 1_000, absolute_mde=0.01, information_fractions=(0.5, 1.0))

    assert "planned_maximum_reached" in note_codes(result)


@pytest.mark.parametrize("fraction", [1e-4, 0.0123, 0.99999])
def test_extreme_information_fractions_work(fraction):
    result = run(50, 1_000, 60, 1_000, information_fractions=(fraction,))

    assert result.verdict == Verdict.INCONCLUSIVE
    assert result.required_users > 2_000


def test_equal_looks():
    assert equal_looks(2, current_users=400, maximum_users=1_000) == (0.2, 0.4)
    assert equal_looks(14, current_users=1_400, maximum_users=1_400)[-1] == 1.0
    assert equal_looks(1, current_users=10, maximum_users=10) == (1.0,)


@pytest.mark.parametrize(
    ("looks", "current", "maximum", "message"),
    [
        (3, 1_001, 1_000, "vượt cỡ mẫu tối đa"),
        (0, 10, 100, "Số lần đã nhìn"),
        (101, 1_000, 1_000, "Số lần đã nhìn"),
        (2, 0, 100, "Số người hiện có"),
        (2, 10, 0, "Cỡ mẫu tối đa"),
    ],
)
def test_equal_looks_rejects_nonsense(looks, current, maximum, message):
    with pytest.raises(ValueError, match=message):
        equal_looks(looks, current_users=current, maximum_users=maximum)


# --------------------------------------------------------------------------------------------
# Input errors, small counts, wording
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"control_users": 0}, "Số người nhóm chứng"),
        ({"treatment_users": 10.5}, "Số người nhóm thử"),
        ({"control_conversions": -1}, "Số chuyển đổi nhóm chứng"),
        ({"treatment_conversions": True}, "Số chuyển đổi nhóm thử"),
        ({"treatment_conversions": 2_000}, "không được lớn hơn"),
        ({"absolute_mde": None}, "đúng một"),
        ({"relative_mde": 0.1}, "đúng một"),
        ({"absolute_mde": 0.0}, "lớn hơn 0"),
        ({"absolute_mde": -0.01}, "lớn hơn 0"),
        ({"absolute_mde": math.nan}, "lớn hơn 0"),
        ({"absolute_mde": 1.0}, "nhỏ hơn 100"),
        ({"absolute_mde": None, "relative_mde": math.inf}, "lớn hơn 0"),
        ({"treatment_share": 1.0}, "Tỷ lệ chia"),
        ({"treatment_share": math.nan}, "Tỷ lệ chia"),
        ({"information_fractions": ()}, "lần nhìn"),
        ({"information_fractions": (0.5, 0.5)}, "tăng dần"),
        ({"information_fractions": (0.0,)}, "tăng dần"),
        ({"information_fractions": (math.nan,)}, "tăng dần"),
        ({"information_fractions": (0.5, 1.2)}, "vượt cỡ mẫu tối đa"),
    ],
)
def test_nonsense_inputs(changes, message):
    inputs = {
        "control_conversions": 50,
        "control_users": 1_000,
        "treatment_conversions": 60,
        "treatment_users": 1_000,
        "absolute_mde": 0.01,
    } | changes

    with pytest.raises(ValueError, match=message):
        decide(**inputs)


def test_numpy_integers_are_counts():
    result = run(np.int64(50), np.int64(1_000), np.int64(60), np.int64(1_000))

    assert type(result.numbers.control_users) is int


def test_small_counts_are_flagged_prominently_without_changing_the_rule():
    result = run(0, 100, 8, 100)  # SE^2 = .08*.92/100, z = 2.95

    assert result.verdict == Verdict.SHIP
    small = next(note for note in result.notes if note.code == "small_counts")
    assert small.prominent
    assert "small_counts" not in note_codes(run(500, 10_000, 600, 10_000))


def test_vietnamese_number_format():
    result = run(1_500, 15_000, 1_575, 15_000, absolute_mde=0.01)
    text = all_text(result)

    assert "29.498" in text
    assert "điểm %" in text
    assert "+0,50 điểm %" in text
    assert re.search(r"\d\.\d{1,2}(?!\d)", text) is None  # no decimal point


def test_close_values_are_not_printed_as_equal():
    # upper bound .0042716 against .00428: both would read "0,43" with two decimals
    result = run(1_000, 20_000, 1_000, 20_000, absolute_mde=0.00428)

    assert result.rule == 4
    assert "0,427 điểm %" in result.reason
    assert "0,428 điểm %" in result.reason


def test_wording_avoids_forbidden_terms():
    results = [
        run(475, 9_500, 525, 10_500),
        run(600, 10_000, 500, 10_000),
        run(500, 10_000, 600, 10_000),
        run(1_000, 20_000, 1_000, 20_000),
        run(50, 1_000, 60, 1_000),
        run(0, 100, 0, 100),
        run(50, 1_000, 60, 1_000, information_fractions=(0.5, 1.0)),
    ]
    for result in results:
        text = all_text(result).lower()
        for term in ("chứng minh", "srm", "p-value", "mde", "không có hiệu quả", "none"):
            assert term not in text, f"{term!r} in {text}"


def test_result_is_frozen():
    result = run(50, 1_000, 60, 1_000)

    with pytest.raises(AttributeError):
        result.rule = 3


# --------------------------------------------------------------------------------------------
# Unequal groups with few conversions in the smaller one
# --------------------------------------------------------------------------------------------

UNEQUAL = "unequal_groups_few_conversions"


@pytest.mark.parametrize(
    ("small_conversions", "small_users", "large_users", "warned"),
    [
        (50, 1_000, 2_000, True),  # exactly twice as large
        (50, 1_000, 1_999, False),
        (199, 1_000, 5_000, True),  # conversions on each side of 200
        (200, 1_000, 5_000, False),
        (801, 1_000, 5_000, True),  # 199 non-conversions
        (800, 1_000, 5_000, False),
        (50, 1_000, 1_000, False),  # equal groups
    ],
)
@pytest.mark.parametrize("small_group", ["control", "treatment"])
def test_unequal_groups_warning_boundaries(
    small_group, small_conversions, small_users, large_users, warned
):
    small = (small_conversions, small_users)
    large = (large_users // 2, large_users)
    control, treatment = (small, large) if small_group == "control" else (large, small)
    share = treatment[1] / (control[1] + treatment[1])

    result = run(*control, *treatment, treatment_share=share)

    assert (UNEQUAL in note_codes(result)) is warned


def test_unequal_groups_warning_names_the_likely_mistake():
    control_small = run(50, 1_000, 250, 5_000, treatment_share=5 / 6)
    treatment_small = run(250, 5_000, 50, 1_000, treatment_share=1 / 6)

    for result, group, mistake in [
        (control_small, "nhóm chứng", '"tung được"'),
        (treatment_small, "nhóm thử", '"bản mới đang gây hại"'),
    ]:
        note = next(note for note in result.notes if note.code == UNEQUAL)
        assert note.prominent
        assert f"{group} (nhóm nhỏ hơn)" in note.text
        assert f"báo nhầm {mistake}" in note.text


def test_small_counts_replaces_the_unequal_groups_warning():
    result = run(9, 1_000, 250, 5_000, treatment_share=5 / 6)

    assert "small_counts" in note_codes(result)
    assert UNEQUAL not in note_codes(result)


def test_every_false_ship_of_a_small_control_group_is_warned():
    # No effect, 1% rate, 2,000 against 18,000. Exact binomial sum, no simulation: for each
    # control count, "ship" starts at the smallest treatment count with a lower bound above 0.
    n_c, n_t, rate = 2_000, 18_000, 0.01
    x_t = np.arange(int(binom.isf(1e-12, n_t, rate)) + 1)
    p_t = x_t / n_t
    total = 0.0
    for x_c in range(int(binom.isf(1e-12, n_c, rate)) + 1):
        p_c = x_c / n_c
        se = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
        ships = (se > 0) & (p_t - p_c - 1.959963984540054 * se > 0)
        if not ships.any():  # only in the far tail of x_c, beyond the listed x_t
            continue
        first = int(x_t[ships][0])
        assert ships[first:].all()
        total += binom.pmf(x_c, n_c, rate) * binom.sf(first - 1, n_t, rate)

        for count in (first, int(x_t[-1])):
            result = run(x_c, n_c, count, n_t, treatment_share=0.9)
            assert result.verdict == Verdict.SHIP
            assert note_codes(result) & {"small_counts", UNEQUAL}

    assert total == pytest.approx(0.0451, abs=5e-5)


# --------------------------------------------------------------------------------------------
# Wording of special cases
# --------------------------------------------------------------------------------------------


def test_at_the_planned_maximum_the_reason_speaks_of_a_new_experiment():
    result = run(50, 1_000, 60, 1_000, absolute_mde=0.01, information_fractions=(0.5, 1.0))

    assert "Còn thiếu" not in result.reason
    assert f"Một thí nghiệm mới cần khoảng {result.required_users:,}".replace(",", ".") in (
        result.reason
    )
    assert result.additional_users == result.required_users - 2_000


@pytest.mark.parametrize("treatment_conversions", [5_000, 5_001, 4_999])
def test_zero_difference_has_no_sign(treatment_conversions):
    # 0.001 points of difference rounds to zero at two decimals.
    result = run(5_000, 100_000, treatment_conversions, 100_000)

    assert "chênh 0,00 điểm %" in result.reason


def test_round_shares_have_no_extra_decimals():
    reason = run(475, 9_500, 525, 10_500).reason

    assert "chia 50% cho nhóm thử" in reason
    assert "(52,5%)" in reason


# --------------------------------------------------------------------------------------------
# Simulation. `vector_rules` is the array version of `decide`; the first test shows that the
# two agree, so that the large simulations below exercise the rules of the module.
# Seeds and the tolerance (two Monte Carlo standard errors) were fixed before the first run.
# --------------------------------------------------------------------------------------------

NULL_SEED = 20261224
EFFECT_SEED = 20261225
ORDER = (
    Verdict.DO_NOT_USE,
    Verdict.DO_NOT_SHIP_HARM,
    Verdict.SHIP,
    Verdict.DO_NOT_SHIP_BELOW_MDE,
    Verdict.INCONCLUSIVE,
)
SHIP, INCONCLUSIVE = ORDER.index(Verdict.SHIP), ORDER.index(Verdict.INCONCLUSIVE)


def vector_rules(x_c, n_c, x_t, n_t, mde, critical_value):
    """Index into ORDER for every experiment. Assumes a 50/50 plan and large groups."""
    p_c, p_t = x_c / n_c, x_t / n_t
    se = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    low, high = p_t - p_c - critical_value * se, p_t - p_c + critical_value * se
    mismatch = (n_t - n_c) ** 2 / (n_t + n_c) > 10.827566170662733  # chi2(1).isf(0.001)
    known = se > 0
    return np.select(
        [mismatch, known & (high < 0), known & (low > 0), known & (high < mde)],
        [0, 1, 2, 3],
        default=4,
    )


@pytest.mark.parametrize("looks", [None, (0.25, 0.5, 0.75)])
def test_vectorised_rules_match_decide(looks):
    rng = np.random.default_rng(7)
    seen = set()
    critical = 1.959963984540054 if looks is None else sequential_boundaries(looks).z_bounds[-1]
    for _ in range(600):
        n_c = int(rng.integers(20, 30_000))
        n_t = int(max(1, n_c + rng.normal(0, 2.5 * np.sqrt(2 * n_c))))
        rate = rng.choice([0.0, 0.002, 0.05, 0.4, 1.0])
        lift = rng.choice([0.6, 0.95, 1.0, 1.05, 1.5])
        x_c = int(rng.binomial(n_c, rate))
        x_t = int(rng.binomial(n_t, min(rate * lift, 1.0)))
        mde = float(rng.choice([0.001, 0.01, 0.1]))

        expected = ORDER[int(vector_rules(x_c, n_c, x_t, n_t, mde, critical))]
        result = run(x_c, n_c, x_t, n_t, absolute_mde=mde, information_fractions=looks)

        assert result.verdict == expected, (x_c, n_c, x_t, n_t, mde)
        seen.add(expected)
    assert seen == set(ORDER)


def simulate_looks(rng, *, p_c, p_t, per_look, looks, experiments):
    """Cumulative conversions and people per group, shape (experiments, looks)."""
    size = (experiments, looks)
    x_c = rng.binomial(per_look, p_c, size=size).cumsum(axis=1)
    x_t = rng.binomial(per_look, p_t, size=size).cumsum(axis=1)
    return x_c, x_t, per_look * np.arange(1, looks + 1)


def null_ship_rates(experiments):
    rng = np.random.default_rng(NULL_SEED)
    x_c, x_t, n = simulate_looks(
        rng, p_c=0.05, p_t=0.05, per_look=1_000, looks=14, experiments=experiments
    )
    single = vector_rules(x_c[:, -1], n[-1], x_t[:, -1], n[-1], 0.005, 1.959963984540054)
    bounds = np.array(sequential_boundaries(FOURTEEN_LOOKS).z_bounds)
    sequential = vector_rules(x_c, n, x_t, n, 0.005, bounds)
    return np.mean(single == SHIP), np.mean((sequential == SHIP).any(axis=1))


def ceiling(experiments):
    return 0.025 + 2 * math.sqrt(0.025 * 0.975 / experiments)


def test_false_ship_rate_without_an_effect():
    single, ever = null_ship_rates(20_000)

    assert single <= ceiling(20_000)
    assert ever <= ceiling(20_000)


@pytest.mark.slow
def test_false_ship_rate_without_an_effect_long():
    single, ever = null_ship_rates(200_000)
    print(f"\nnull, 200000 runs: single {single:.4%}, ever in 14 looks {ever:.4%}")

    assert single <= ceiling(200_000)
    assert ever <= ceiling(200_000)


def verdict_shares(verdicts):
    """Share of each verdict when stopping at the first look that is not inconclusive."""
    verdicts = np.atleast_2d(verdicts.T).T
    decided = verdicts != INCONCLUSIVE
    first = np.where(decided.any(axis=1), decided.argmax(axis=1), verdicts.shape[1] - 1)
    final = verdicts[np.arange(len(verdicts)), first]
    return np.bincount(final, minlength=len(ORDER)) / len(final)


@pytest.mark.slow
@pytest.mark.parametrize("relative_effect", [0.0, 0.10])
def test_verdict_shares_long(relative_effect):
    # Baseline 5%, MDE +10% (0.5 points). Fixed design: 31,231 per group at 80% power; the
    # 14 look design uses the inflated maximum.
    experiments = 100_000
    p_c, mde = 0.05, 0.005
    p_t = p_c * (1 + relative_effect)
    bounds = np.array(sequential_boundaries(FOURTEEN_LOOKS).z_bounds)
    inflation = sequential_design(FOURTEEN_LOOKS).inflation_factor
    fixed_n = 31_231
    per_look = math.ceil(fixed_n * inflation / 14)
    rng = np.random.default_rng(EFFECT_SEED)

    x_c = rng.binomial(fixed_n, p_c, size=experiments)
    x_t = rng.binomial(fixed_n, p_t, size=experiments)
    single = verdict_shares(vector_rules(x_c, fixed_n, x_t, fixed_n, mde, 1.959963984540054))
    x_c, x_t, n = simulate_looks(
        rng, p_c=p_c, p_t=p_t, per_look=per_look, looks=14, experiments=experiments
    )
    sequential = verdict_shares(vector_rules(x_c, n, x_t, n, mde, bounds))

    for label, shares in [("single look", single), ("14 looks", sequential)]:
        text = ", ".join(f"{v.value} {s:.2%}" for v, s in zip(ORDER, shares, strict=True))
        print(f"\neffect {relative_effect:+.0%}, {label}: {text}")
    for shares in (single, sequential):
        if relative_effect == 0:
            assert shares[SHIP] <= ceiling(experiments)
        else:
            assert shares[SHIP] == pytest.approx(0.8, abs=0.015)
            # "below the MDE" is wrong here: at most a one-sided miss of the interval.
            assert shares[3] <= ceiling(experiments)
