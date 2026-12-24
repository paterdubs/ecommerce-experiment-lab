"""Boundaries, their price, the comparison table of design section 7.3, and the plan's looks."""

from __future__ import annotations

import numpy as np
from common import save
from scipy import stats
from sequential import (
    average_information,
    drift_for_power,
    equal_looks,
    spent_obf,
    spent_pocock,
    walk,
)

FIXED_DRIFT = stats.norm.isf(0.025) + stats.norm.isf(0.2)
RULES = {"obrien_fleming": spent_obf, "pocock": spent_pocock}


def design_prices() -> dict:
    out = {}
    for k in (7, 14, 28):
        times = equal_looks(k)
        for name, spending in RULES.items():
            bounds = walk(times, spending=spending)[2]
            theta = drift_for_power(times, bounds)
            inflation = (theta / FIXED_DRIFT) ** 2
            with_effect = average_information(times, bounds, theta)
            without = average_information(times, bounds, 0.0)
            out[f"{k}_{name}"] = {
                "inflation": inflation,
                "final_z": bounds[-1],
                "share_max_effect": with_effect,
                "share_max_null": without,
                "vs_single_effect": with_effect * inflation,
                "vs_single_null": without * inflation,
            }
    return out


def fixed_threshold_alarm(k: int, z: float = 1.96) -> float:
    up, down, _ = walk(equal_looks(k), bounds=[z] * k)
    return float(up.sum() + down.sum())


def msprt_bounds(times, ratio: float, alpha: float = 0.05):
    """Normal mixture SPRT: `ratio` is prior variance of the drift (mixing variance x I_max)."""
    t = np.asarray(times)
    return np.sqrt(2 * (1 + ratio * t) / (ratio * t) * np.log(np.sqrt(1 + ratio * t) / alpha))


def comparison_table() -> dict:
    """Fourteen equal looks, maximum size = single look size for 80% power (no inflation)."""
    times = equal_looks(14)
    rules = {
        "single_look": [np.inf] * 13 + [stats.norm.isf(0.025)],
        "daily_1_96": [1.96] * 14,
        "obrien_fleming": walk(times, spending=spent_obf)[2],
        "pocock": walk(times, spending=spent_pocock)[2],
        "msprt_ratio_drift_squared": msprt_bounds(times, FIXED_DRIFT**2),
        "msprt_ratio_1": msprt_bounds(times, 1.0),
    }
    out = {}
    for name, bounds in rules.items():
        bounds = np.minimum(np.asarray(bounds, dtype=float), 40.0)
        up, down, _ = walk(times, bounds=bounds)
        up_alt = walk(times, bounds=bounds, theta=FIXED_DRIFT)[0]
        out[name] = {
            "type_one": float(up.sum() + down.sum()),
            "power": float(up_alt.sum()),
            "average_information": average_information(times, bounds, FIXED_DRIFT),
        }
    return out


def main() -> None:
    five = walk(equal_looks(5), spending=spent_obf)[2]
    plan_times = [0.5, 0.75, 1.0]
    plan_bounds = walk(plan_times, spending=spent_obf)[2]
    plan_drift = drift_for_power(plan_times, plan_bounds)
    out = {
        "five_looks": five,
        "published_gap": float(np.abs(five - [4.8769, 3.3569, 2.6803, 2.2898, 2.0310]).max()),
        "prices": design_prices(),
        "fixed_1_96": {k: fixed_threshold_alarm(k) for k in (1, 7, 14, 28)},
        "table_7_3": comparison_table(),
        "plan": {
            "bounds": plan_bounds,
            "alpha_spent": [spent_obf(t) for t in plan_times],
            "inflation": (plan_drift / FIXED_DRIFT) ** 2,
        },
        "bounds_14": walk(equal_looks(14), spending=spent_obf)[2],
    }
    save("sequential", out)
    print("five", np.round(five, 4))
    print(
        "prices",
        {k: {n: round(float(x), 4) for n, x in v.items()} for k, v in out["prices"].items()},
    )
    print("fixed", out["fixed_1_96"])
    for name, row in out["table_7_3"].items():
        print(name, {k: round(float(v), 4) for k, v in row.items()})
    print("plan", plan_bounds, out["plan"]["inflation"])


if __name__ == "__main__":
    main()


def simulated_table(runs: int = 1_000_000, seed: int = 90_211) -> dict:
    """The same table by simulation, so the Monte Carlo noise of a 200,000 run claim is visible."""
    rng = np.random.default_rng(seed)
    times = np.array(equal_looks(14))
    rules = {
        "single_look": np.r_[[np.inf] * 13, stats.norm.isf(0.025)],
        "daily_1_96": np.full(14, 1.96),
        "obrien_fleming": walk(times, spending=spent_obf)[2],
        "pocock": walk(times, spending=spent_pocock)[2],
        "msprt": msprt_bounds(times, FIXED_DRIFT**2),
    }
    out = {}
    for effect, theta in (("null", 0.0), ("effect", FIXED_DRIFT)):
        steps = rng.standard_normal((runs, 14)) * np.sqrt(1 / 14) + theta / 14
        z = steps.cumsum(axis=1) / np.sqrt(times)
        for name, bounds in rules.items():
            crossed = np.abs(z) >= bounds
            stopped = crossed.any(axis=1)
            where = np.where(stopped, crossed.argmax(axis=1), 13)
            up = stopped & (z[np.arange(runs), where] > 0)
            row = out.setdefault(name, {})
            if effect == "null":
                row["type_one"] = float(stopped.mean())
            else:
                row["power"] = float(up.mean())
                row["average_information"] = float(times[where].mean())
    return out


if __name__ == "__main__":
    sim = simulated_table()
    save("sequential_sim", sim)
    for name, row in sim.items():
        print(name, {k: round(v, 4) for k, v in row.items()})
