"""Verdict rules under no effect, and ratio metrics analysed by session."""

import itertools

import formulas as f
import numpy as np
import plan
from checks_coverage import ratio_arm
from common import rng, row, share_row

from explab.decision import Verdict, apply_rules, decide, equal_looks
from explab.simulate import simulate_sessions
from explab.stats import ratio, sequential

CHUNKS = 4
PER_CHUNK = plan.BEHAVIOUR_RUNS // CHUNKS
ALARMS = (Verdict.SHIP, Verdict.DO_NOT_SHIP_HARM)
FULL_PATHS = 15  # paths per chunk where every look goes through decide


def _decide_at(counts, k, looks, total, share):
    cc, nc, ct, nt = (int(v[k]) for v in counts)
    extra = {}
    if looks > 1:
        extra["information_fractions"] = equal_looks(
            k + 1, current_users=nc + nt, maximum_users=total
        )
    return decide(
        control_conversions=cc,
        control_users=nc,
        treatment_conversions=ct,
        treatment_users=nt,
        relative_mde=0.10,
        treatment_share=share,
        **extra,
    )


def _first_alarm(counts, candidates, looks, total, share):
    for k in candidates:
        verdict = _decide_at(counts, k, looks, total, share).verdict
        if verdict in ALARMS:
            return verdict
    return None


def decide_chunk(name, chunk):
    cfg = plan.DECIDE_CONFIGS[name]
    looks, total, share, rate = cfg["looks"], cfg["total"], cfg["share"], cfg["rate"]
    g = rng(300 + list(plan.DECIDE_CONFIGS).index(name), chunk)
    day = total // looks
    nt = g.binomial(day, share, (PER_CHUNK, looks))
    nc = day - nt
    ct, cc = g.binomial(nt, rate), g.binomial(nc, rate)
    nt, nc, ct, cc = (a.cumsum(axis=1) for a in (nt, nc, ct, cc))
    rc, rt = cc / nc, ct / nt
    z = (rt - rc) / np.sqrt(rc * (1 - rc) / nc + rt * (1 - rt) / nt)
    if looks == 1:
        bounds = np.array([1.959964])
    else:
        bounds = np.array(
            sequential.sequential_boundaries([(i + 1) / looks for i in range(looks)]).z_bounds
        )
    # decide() is slow with many looks: call it only near the boundary, and verify that shortcut
    near = np.abs(z) > bounds - 0.15
    hits = {"ship": 0, "harm": 0, "mismatch": 0, "full": 0}
    for i in range(PER_CHUNK):
        counts = (cc[i], nc[i], ct[i], nt[i])
        verdict = _first_alarm(counts, np.flatnonzero(near[i]), looks, total, share)
        hits["ship"] += verdict == Verdict.SHIP
        hits["harm"] += verdict == Verdict.DO_NOT_SHIP_HARM
        if i < FULL_PATHS:
            hits["full"] += 1
            hits["mismatch"] += _first_alarm(counts, range(looks), looks, total, share) != verdict
    return hits


def decide_rows(name, hits):
    cfg = plan.DECIDE_CONFIGS[name]
    share = "85/15" if cfg["share"] == 0.85 else "chia đều"
    label = f"{cfg['looks']} lần nhìn, {share}"
    n = plan.BEHAVIOUR_RUNS
    return [
        share_row(
            f"D-{name}",
            "decision",
            f"Kết luận tung hoặc gây hại khi không có hiệu quả: {label}",
            hits["ship"] + hits["harm"],
            n,
            band=plan.FALSE_ALARM_BAND,
        ),
        share_row(
            f"D-{name}-ship", "decision", f"Riêng kết luận tung được: {label}", hits["ship"], n
        ),
        share_row(
            f"D-{name}-harm", "decision", f"Riêng kết luận đang gây hại: {label}", hits["harm"], n
        ),
        row(
            f"D-{name}-full",
            "decision",
            f"Đường đi nhanh so với gọi decide ở mọi lần nhìn, số lệch: {label}",
            hits["mismatch"],
            "= 0",
            hits["full"],
            "",
            hits["mismatch"] == 0,
        ),
    ]


def _expected_rule(p, ci, mde):
    if p < 0.001:
        return Verdict.DO_NOT_USE
    if ci is not None and ci[1] < 0:
        return Verdict.DO_NOT_SHIP_HARM
    if ci is not None and ci[0] > 0:
        return Verdict.SHIP
    if ci is not None and mde is not None and ci[1] < mde:
        return Verdict.DO_NOT_SHIP_BELOW_MDE
    return Verdict.INCONCLUSIVE


def rule_rows():
    ps = (0.0, 0.0009999, 0.001, 0.5)
    edges = (-0.02, -0.01, 0.0, 0.005, 0.01, 0.02)
    cis = [None, *[(a, b) for a, b in itertools.product(edges, edges) if a <= b]]
    cases = list(itertools.product(ps, cis, (0.005, 0.01)))
    wrong = sum(apply_rules(p, ci, m) != _expected_rule(p, ci, m) for p, ci, m in cases)

    size_gap = looks_gap = 0.0
    n_size = 0
    for cc, n, ct, mde in itertools.product((100, 500), (4000, 10_000), (0, 5), (0.05, 0.1)):
        got = decide(
            control_conversions=cc,
            control_users=n,
            treatment_conversions=cc + ct,
            treatment_users=n,
            relative_mde=mde,
        )
        if got.verdict != Verdict.INCONCLUSIVE or got.required_users is None:
            continue
        rate = cc / n
        each = np.ceil(f.control_size(rate, rate * (1 + mde), 0.05, 0.8, 1.0) - 1e-9)
        size_gap = max(
            size_gap,
            abs(got.required_users - 2 * each),
            abs(got.additional_users - (2 * each - 2 * n)),
        )
        n_size += 1
    for k, current in itertools.product((1, 3, 14), (600, 7000, 20_000)):
        got = equal_looks(k, current_users=current, maximum_users=20_000)
        want = [current / 20_000 * (i + 1) / k for i in range(k)]
        looks_gap = max(looks_gap, float(np.max(np.abs(np.array(got) - want))))
    return [
        row(
            "D-RULES",
            "decision",
            "apply_rules so với luật 5 bước viết lại, số trường hợp lệch",
            wrong,
            "= 0",
            len(cases),
            "",
            wrong == 0,
        ),
        row(
            "D-SIZE",
            "decision",
            "Số người cần và còn thiếu so với công thức §7.4 (người)",
            float(size_gap),
            "= 0",
            n_size,
            "",
            size_gap == 0 and n_size > 0,
        ),
        row(
            "D-LOOKS",
            "decision",
            "equal_looks so với các mốc đều viết lại",
            float(f"{looks_gap:.1g}"),
            "< 1e-9",
            9,
            "",
            looks_gap < 1e-9,
        ),
    ]


SESSION_CASES = (*plan.SESSION_CONFIGS, "own")


def session_chunk(name, chunk):
    g = rng(330 + SESSION_CASES.index(name), chunk)
    half = plan.SESSION_USERS // 2
    hits = {"delta": 0, "session": 0}
    for _ in range(PER_CHUNK):
        arms = []
        if name == "own":
            pairs = [ratio_arm(g, half, 0.0), ratio_arm(g, half, 0.0)]
        else:
            data = simulate_sessions(plan.SESSION_USERS, seed=g, **plan.SESSION_CONFIGS[name])
            pairs = [
                (data.sessions[data.treatment == a], data.conversions[data.treatment == a])
                for a in (0, 1)
            ]
        for s, y in pairs:
            arms.append(ratio.ratio_from_users(sessions=s, converting_sessions=y))
        hits["delta"] += ratio.compare_ratios(*arms).p_value < 0.05
        hits["session"] += ratio.compare_sessions_as_independent(*arms).p_value < 0.05
    return hits


SESSION_TEXT = {
    "default": "simulate_sessions mặc định (4 phiên/người, 2% đến 12%, độ bão hòa 5, nồng độ 5)",
    "mild": "simulate_sessions nhẹ (2 phiên/người, 6% đến 8%, concentration 20)",
    "own": "bộ sinh viết riêng (phiên = 1 + hình học p 0,25; 2% đến 12%; Beta nồng độ 5)",
}


def session_rows(name, hits):
    n = plan.BEHAVIOUR_RUNS
    return [
        share_row(
            f"S-{name}-delta",
            "session",
            f"Sai lầm loại I, delta method: {SESSION_TEXT[name]}",
            hits["delta"],
            n,
            band=plan.FALSE_ALARM_BAND,
        ),
        share_row(
            f"S-{name}-naive",
            "session",
            f"Sai lầm loại I, coi mỗi phiên độc lập: {SESSION_TEXT[name]}",
            hits["session"],
            n,
        ),
    ]
