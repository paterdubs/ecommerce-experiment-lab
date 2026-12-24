"""Boundaries, type I error and power of the group sequential procedure."""

import formulas as f
import numpy as np
import plan
from common import rng, row, share_row

from explab.stats import sequential

GROUP_B, GROUP_T = "boundary", "type_one"
CHUNKS = 4
PER_CHUNK = plan.TYPE_ONE_RUNS // CHUNKS


def _lt(code, description, gap, runs=""):
    return row(
        code,
        GROUP_B,
        description,
        float(f"{gap:.2g}"),
        f"< {plan.BOUNDARY_TOL:g}",
        runs,
        "",
        gap < plan.BOUNDARY_TOL,
    )


def boundary_rows():
    t = plan.PUBLISHED_FRACTIONS
    published = np.array(plan.PUBLISHED_BOUNDS)
    library = np.array(sequential.sequential_boundaries(t).z_bounds)
    mine, _ = f.boundaries(t)
    rows = [
        _lt(
            "B-PUB", "Biên 5 lần nhìn so với vignette ldbounds", np.max(np.abs(library - published))
        ),
        _lt(
            "B-OWNPUB",
            "Tích phân viết lại so với vignette ldbounds (tự kiểm tra)",
            np.max(np.abs(mine - published)),
        ),
    ]
    for i, value in enumerate(library, 1):
        rows.append(
            row(
                f"B-PUB{i}",
                GROUP_B,
                f"Biên ở lần nhìn {i}/5",
                float(f"{value:.4f}"),
                f"{published[i - 1]:.4f}",
            )
        )
    for spending, spent in (("obrien-fleming", f.obf_spent), ("pocock", f.pocock_spent)):
        tag = "OBF" if spending == "obrien-fleming" else "POC"
        for name, fractions in plan.SCHEDULES.items():
            lib = sequential.sequential_boundaries(fractions, spending=spending)
            own, used = f.boundaries(fractions, spent=spent)
            rows.append(
                _lt(
                    f"B-{tag}-{name}",
                    f"Biên {spending} lịch {name} so với tích phân viết lại",
                    np.max(np.abs(np.array(lib.z_bounds) - own)),
                )
            )
    early = (0.01, 1 / 14, 0.5, 1.0)
    lib = sequential.sequential_boundaries(early)
    own, _ = f.boundaries(early)
    rows.append(
        row(
            "B-EARLY",
            GROUP_B,
            "Lần nhìn đầu rất sớm (1% thông tin): biên đầu tiên, chặn ở 10",
            float(lib.z_bounds[0]),
            "= 10",
            passed=lib.z_bounds[0] == 10.0,
        )
    )
    rows.append(
        _lt(
            "B-EARLYGAP",
            "Lịch có lần nhìn rất sớm so với tích phân viết lại",
            np.max(np.abs(np.array(lib.z_bounds) - own)),
        )
    )
    crossing = sequential.crossing_probabilities((1 / 3, 2 / 3, 1.0), plan.PETO_BOUNDS)
    gap = np.max(np.abs(np.array(crossing.per_look) - np.array(plan.PETO_EXIT)))
    rows.append(
        row(
            "B-PETO",
            GROUP_B,
            "Xác suất vượt biên so với ví dụ Haybittle-Peto của vignette (biên in 4 chữ số)",
            float(f"{gap:.2g}"),
            "< 1e-05",
            passed=gap < 1e-5,
        )
    )
    return rows


def _brownian_z(g, fractions, n, drift=0.0):
    t = np.asarray(fractions)
    step = np.diff(np.r_[0.0, t])
    score = (g.standard_normal((n, t.size)) * np.sqrt(step) + drift * step).cumsum(axis=1)
    return score / np.sqrt(t)


def _binary_z(g, looks, per_look, p, n):
    users = per_look * np.arange(1, looks + 1)
    rc = g.binomial(per_look, p, (n, looks)).cumsum(axis=1) / users
    rt = g.binomial(per_look, p, (n, looks)).cumsum(axis=1) / users
    se = np.sqrt((rc * (1 - rc) + rt * (1 - rt)) / users)
    return (rt - rc) / se


ALPHA_CASES = (*plan.SCHEDULES, "pocock_K14", "binary_K14")


def type_one_chunk(name, chunk):
    g = rng(200 + ALPHA_CASES.index(name), chunk)
    if name == "pocock_K14":
        fractions, spending = plan.SCHEDULES["K14"], "pocock"
    else:
        fractions = plan.SCHEDULES["K14" if name == "binary_K14" else name]
        spending = "obrien-fleming"
    bounds = np.array(sequential.sequential_boundaries(fractions, spending=spending).z_bounds)
    if name == "binary_K14":
        z = _binary_z(g, 14, 2_000, 0.10, PER_CHUNK)
    else:
        z = _brownian_z(g, fractions, PER_CHUNK)
    return {"hits": int(np.any(np.abs(z) >= bounds, axis=1).sum())}


POWER_CASES = ("K5", "K14", "irregular")


def power_chunk(name, chunk):
    g = rng(230 + POWER_CASES.index(name), chunk)
    design = sequential.sequential_design(plan.SCHEDULES[name])
    z = _brownian_z(g, plan.SCHEDULES[name], PER_CHUNK, design.drift)
    return {"hits": int(np.any(np.abs(z) >= np.array(design.boundaries.z_bounds), axis=1).sum())}


PEEK_CASES = ("K7", "K14", "K28")


def peek_chunk(name, chunk):
    g = rng(250 + PEEK_CASES.index(name), chunk)
    z = _brownian_z(g, plan.SCHEDULES[name], PER_CHUNK)
    return {"hits": int(np.any(np.abs(z) >= 1.959964, axis=1).sum())}


def type_one_rows(name, hits):
    text = {
        "pocock_K14": "Pocock, 14 lần nhìn (ngoài §9)",
        "binary_K14": "O'Brien-Fleming, 14 lần nhìn, dữ liệu nhị phân 10%",
        "irregular": "O'Brien-Fleming, lịch không đều 7 lần nhìn",
    }.get(name, f"O'Brien-Fleming, {name[1:]} lần nhìn đều")
    return [
        share_row(
            f"T-{name}",
            GROUP_T,
            f"Sai lầm loại I: {text}",
            hits,
            plan.TYPE_ONE_RUNS,
            band=plan.TYPE_ONE_BAND,
        )
    ]


def power_rows(name, hits):
    return [
        share_row(
            f"P-{name}",
            "power",
            f"Công suất mô phỏng ở drift của sequential_design, lịch {name}",
            hits,
            plan.TYPE_ONE_RUNS,
            band=plan.POWER_BAND,
        )
    ]


def peek_rows(name, hits):
    theory = sequential.crossing_probabilities(
        plan.SCHEDULES[name], [1.959964] * len(plan.SCHEDULES[name])
    ).total
    p = hits / plan.TYPE_ONE_RUNS
    error = float(np.sqrt(p * (1 - p) / plan.TYPE_ONE_RUNS))
    own = share_row(
        f"PEEK-{name}",
        "peeking",
        f"Báo động giả khi nhìn {name[1:]} lần với ngưỡng 1,96",
        hits,
        plan.TYPE_ONE_RUNS,
    )
    match = row(
        f"PEEKT-{name}",
        "peeking",
        f"Lệch giữa crossing_probabilities và mô phỏng, {name[1:]} lần nhìn",
        float(f"{abs(theory - p):.2g}"),
        "< 3 sai số mô phỏng",
        plan.TYPE_ONE_RUNS,
        error,
        abs(theory - p) < 3 * error,
    )
    return [own, match]
