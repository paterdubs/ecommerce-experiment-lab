"""Largest SMD and lambda for the eight segments, recomputed from the stored moments."""

import formulas as f
import numpy as np
import plan
from common import rel_gap, row

from explab.build import FEATURES, MOMENTS_TABLE, read_moments
from explab.config import INTERIM_DIR
from explab.stats import balance, iv

SEGMENTS = "ABCDEFGH"


def _stats(moments, outcome_columns=FEATURES):
    idx = [moments.columns.index(name) for name in outcome_columns]
    return f.arm_stats(moments.n, moments.total[idx], moments.cross[np.ix_(idx, idx)])


def _segment(moments, name):
    exposed, unexposed, control = (
        moments[(name, 1, 1)],
        moments[(name, 1, 0)],
        moments[(name, 0, 0)],
    )
    treatment = exposed + unexposed
    mine_smd = f.smd(_stats(treatment), _stats(control))
    library_smd = balance.compare_groups(treatment, control, FEATURES)
    mine = f.lambda_fit(_stats(exposed), _stats(unexposed), _stats(control))
    library = balance.estimate_lambda(exposed, unexposed, control, FEATURES)
    top = int(np.argmax(np.abs(mine_smd)))
    record = {
        "segment": name,
        "n_treatment": treatment.n,
        "n_control": control.n,
        "n_exposed": exposed.n,
        "max_smd_own": float(np.abs(mine_smd[top])),
        "max_smd_feature": FEATURES[top],
        "max_smd_library": float(library_smd.max_abs_smd),
        "lambda_own": mine["estimate"],
        "lambda_library": float(library.pooled.estimate),
        "diagnosis_library": str(library.diagnosis.value),
        "common_p_own": mine["p_common"],
        "common_p_library": float(library.common_p_value),
    }
    for level, lib in ((0.95, library.pooled.interval95), (0.99, library.pooled.interval99)):
        tag = str(int(level * 100))
        record[f"own{tag}_low"], record[f"own{tag}_high"] = mine[level]
        record[f"library{tag}"] = " u ".join(f"[{a:.4g}; {b:.4g}]" for a, b in lib.intervals)
        record[f"library{tag}_has1"] = lib.contains(1.0)
        record[f"library{tag}_has0"] = lib.contains(0.0)
        record[f"own{tag}_has1"] = mine[level][0] <= 1 <= mine[level][1]
        record[f"own{tag}_has0"] = mine[level][0] <= 0 <= mine[level][1]
    for tag in ("95", "99"):
        record[f"meets_{tag}"] = bool(
            record["max_smd_own"] < plan.SMD_LIMIT
            and record[f"library{tag}_has1"]
            and not record[f"library{tag}_has0"]
        )
    return record, rel_gap(record["max_smd_library"], record["max_smd_own"])


def _fmt(value):
    if isinstance(value, bool):
        return "có" if value else "không"
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def run():
    moments = read_moments(INTERIM_DIR / MOMENTS_TABLE)
    records, gaps = zip(*(_segment(moments, s) for s in SEGMENTS), strict=True)
    a = records[0]
    rows = [
        row(
            "G-SMD",
            "segment",
            "SMD lớn nhất của đoạn A, giữa nhóm thử và nhóm chứng",
            a["max_smd_own"],
            f"< {plan.SMD_LIMIT:g}",
            "",
            "",
            a["max_smd_own"] < plan.SMD_LIMIT,
            seed="",
        ),
    ]
    for tag in ("95", "99"):
        ok = a[f"library{tag}_has1"] and not a[f"library{tag}_has0"]
        rows.append(
            row(
                f"G-LAMBDA{tag}",
                "segment",
                f"Khoảng {tag}% của λ ở đoạn A (thư viện)",
                a[f"library{tag}"],
                "chứa 1, không chứa 0",
                "",
                "",
                ok,
                seed="",
            )
        )
        rows.append(
            row(
                f"G-OWN{tag}",
                "segment",
                f"Khoảng {tag}% của λ ở đoạn A (ước lượng viết lại)",
                f"[{a[f'own{tag}_low']:.4g}; {a[f'own{tag}_high']:.4g}]",
                "chứa 1, không chứa 0",
                "",
                "",
                a[f"own{tag}_has1"] and not a[f"own{tag}_has0"],
                seed="",
            )
        )
    rows.append(
        row(
            "G-SMDGAP",
            "segment",
            "SMD của thư viện so với công thức viết lại, 8 đoạn",
            float(f"{max(gaps):.1e}"),
            f"< {plan.REL_TOL:g}",
            8,
            "",
            max(gaps) < plan.REL_TOL,
            seed="",
        )
    )
    informative = [r for r in records if r["segment"] in "ABCDH"]
    gap = max(abs(r["lambda_own"] - r["lambda_library"]) for r in informative)
    rows.append(
        row(
            "G-LAMGAP",
            "segment",
            "λ viết lại so với thư viện ở đoạn A, B, C, D, H (chênh lệch lớn nhất)",
            float(f"{gap:.2g}"),
            f"< {plan.LAMBDA_AGREEMENT:g}",
            5,
            "",
            gap < plan.LAMBDA_AGREEMENT,
            seed="",
        )
    )

    # intention to treat and complier effect of segment A on the real moments
    worst = 0.0
    exposed, unexposed, control = moments[("A", 1, 1)], moments[("A", 1, 0)], moments[("A", 0, 0)]
    for outcome in ("visit", "conversion"):

        def binary(m, outcome=outcome):
            i = m.columns.index(outcome)
            ones = int(round(m.total[i]))
            return np.r_[np.ones(ones), np.zeros(m.n - ones)]

        yu, ye, yc = binary(unexposed), binary(exposed), binary(control)
        yt = np.r_[ye, yu]
        et = np.r_[np.ones(ye.size), np.zeros(yu.size)]
        itt_est, itt_se = f.welch(yt, yc)
        tau, se, _ = f.wald_iv(yt, et, yc, np.zeros(yc.size))
        itt = iv.intention_to_treat(exposed + unexposed, control, outcome)
        cace = iv.complier_effect(
            treatment_exposed=exposed,
            treatment_unexposed=unexposed,
            control_unexposed=control,
            outcome=outcome,
        )
        worst = max(
            worst,
            rel_gap([itt.estimate, itt.standard_error], [itt_est, itt_se]),
            rel_gap([cace.estimate, cace.standard_error], [tau, se]),
        )
        for code, label, value, err in (("ITT", "ITT", itt_est, itt_se), ("CACE", "CACE", tau, se)):
            rows.append(
                row(
                    f"G-{code}-{outcome}",
                    "segment",
                    f"{label} của {outcome} ở đoạn A (đoạn không đạt tiêu chí λ), điểm %, "
                    "khoảng 95%",
                    f"{100 * value:.4g} [{100 * (value - 1.959964 * err):.4g}; "
                    f"{100 * (value + 1.959964 * err):.4g}]",
                    seed="",
                )
            )
    rows.append(
        row(
            "G-ITTGAP",
            "segment",
            "ITT và CACE đoạn A: thư viện so với công thức viết lại",
            float(f"{worst:.1e}"),
            f"< {plan.REL_TOL:g}",
            4,
            "",
            worst < plan.REL_TOL,
            seed="",
        )
    )
    table = [{k: _fmt(v) for k, v in r.items()} for r in records]
    return rows, table
