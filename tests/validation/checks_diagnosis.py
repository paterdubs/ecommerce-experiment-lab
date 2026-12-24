"""Share of correct lambda diagnoses on the four scenarios, two independent generators."""

import formulas as f
import numpy as np
import plan
from common import rng

from explab.simulate import simulate_diagnosis
from explab.stats import balance
from explab.stats.moments import Moments

SCENARIOS = ("correct", "missing_exposed", "label_sampled", "rare_exposure")
EXPECTED = {
    "correct": "consistent_with_random_assignment",
    "missing_exposed": "control_missing_exposed",
    "label_sampled": "anomalous",
    "rare_exposure": "not_distinguishable",
    "small_n": "not_distinguishable",
}
CHUNKS = plan.DIAGNOSIS_RUNS // plan.DIAGNOSIS_CHUNK

# (case name, source, scenario, exposure rate or None)
CASES = (
    *[(f"lib_{s}", "library", s, None) for s in SCENARIOS],
    *[(f"lib2_{s}", "library", s, 0.02) for s in SCENARIOS[:3]],
    ("lib_small_n", "library", "small_n", None),
    *[(f"own_{s}", "own", s, None) for s in SCENARIOS],
)


def _library_groups(scenario, rate, seed):
    small = scenario == "small_n"
    data = simulate_diagnosis(
        "correct" if small else scenario,
        plan.DIAGNOSIS_SMALL_SIZE if small else plan.DIAGNOSIS_SIZE,
        seed=seed,
        exposure_rate=rate,
    )
    treated = data.treatment.astype(bool)
    exposed = data.exposure.astype(bool)
    names = tuple(f"f{i}" for i in range(data.features.shape[1]))
    return [
        Moments.from_array(data.features[m], names)
        for m in (treated & exposed, treated & ~exposed, ~treated)
    ]


SHIFT = np.array([0.6, 0.4, 0.3, 0.1, 0.0])
WEIGHT = np.array([0.5, 0.3, 0.0, 0.0, 0.6])
NAMES = ("a", "b", "c", "d", "e")


def _own_groups(scenario, g):
    """Treatment has ever-exposed and never-exposed people; control should hold both."""
    cfg = plan.OWN_DIAGNOSIS
    share = cfg["rare_exposed"] if scenario == "rare_exposure" else cfg["exposed"]
    sampled = scenario == "label_sampled"

    def draw(n, is_exposed, treated):
        total = None
        remaining = n
        while remaining > 0:
            m = min(remaining, 200_000)
            remaining -= m
            x = g.standard_normal((m, 5)) + (SHIFT if is_exposed else -share * SHIFT / (1 - share))
            if sampled:
                p = 1 / (1 + np.exp(-(-3 + x @ WEIGHT))) + 0.1 * (is_exposed and treated)
                x = x[(g.random(m) < p) | (g.random(m) < cfg["keep_negative"])]
            part = Moments.from_array(x, NAMES)
            total = part if total is None else total + part
        return total

    # sizes before sampling are scaled so that each kept arm still exceeds 200,000 people
    scale = 7 if sampled else 1
    nt, nc = cfg["n_treatment"] * scale, cfg["n_control"] * scale
    n_exposed = g.binomial(nt, share)
    treated_e, treated_u = draw(n_exposed, True, True), draw(nt - n_exposed, False, True)
    if scenario == "missing_exposed":
        control = draw(nc, False, False)
    else:
        k = g.binomial(nc, share)
        control = draw(k, True, False) + draw(nc - k, False, False)
    return [treated_e, treated_u, control]


def diagnosis_chunk(case, chunk):
    index = [c[0] for c in CASES].index(case)
    _, source, scenario, rate = CASES[index]
    g = rng(400 + index, chunk)
    hits = {"correct": 0, "control_min": 10**12}
    counts = {}
    hits.update({"lambda_sum": 0.0, "own_keeps_one": 0})
    for _ in range(plan.DIAGNOSIS_CHUNK):
        if source == "library":
            groups = _library_groups(scenario, rate, g)
        else:
            groups = _own_groups(scenario, g)
        got = balance.estimate_lambda(*groups)
        verdict = str(got.diagnosis.value)
        hits["lambda_sum"] += got.pooled.estimate
        if case == "own_label_sampled":
            # the rewritten estimator, to tell lack of power from an implementation fault
            fit = f.lambda_fit(*(f.arm_stats(m.n, m.total, m.cross) for m in groups))
            hits["own_keeps_one"] += fit[0.99][0] <= 1 <= fit[0.99][1]
        counts[verdict] = counts.get(verdict, 0) + 1
        hits["correct"] += verdict == EXPECTED[scenario]
        hits["control_min"] = min(hits["control_min"], got.n_control)
    hits.update({f"v_{k}": v for k, v in counts.items()})
    return hits
