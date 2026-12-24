"""Funnel, intervals, baselines, sample sizes, plan and A/A from our own session table.

Input: `sessions.parquet` (work folder, built by ga4_bigquery.py). The published extract in
`data/published/ga4/` is rebuilt from the same sessions and compared row by row.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from common import ROOT, WORK, save
from scipy import optimize, stats
from sequential import drift_for_power, spent_obf, walk

EXTRACT = ROOT / "data" / "published" / "ga4"
NAMES = ["session_start", "view_item", "add_to_cart", "begin_checkout", "purchase"]
Z, ZB = stats.norm.isf(0.025), stats.norm.isf(0.2)
PERIODS = {
    "full": (20201101, 20210131),
    "main": (20201126, 20210131),
    "before_main": (20201101, 20201125),
    "holiday": (20201126, 20201231),
    "january": (20210101, 20210131),
}
FOLLOW_UP_LAST_ENTRY = 20210118
AA_SEED, AA_RUNS = 66_019, 20_000


def as_date(day: int) -> date:
    return date(day // 10000, day // 100 % 100, day % 100)


def between(frame: pd.DataFrame, period: str) -> pd.DataFrame:
    lo, hi = PERIODS[period]
    return frame[(frame.day >= lo) & (frame.day <= hi)]


def reached(frame: pd.DataFrame, k: int) -> np.ndarray:
    return frame[f"t{k}"].notna().to_numpy()


def ratio(users: np.ndarray, den: np.ndarray, num: np.ndarray) -> dict:
    """Per-session rate with a per-person (delta method) interval."""
    keep = den.astype(bool)
    by = pd.DataFrame({"u": users[keep], "s": 1, "x": num[keep].astype(int)}).groupby("u").sum()
    s, x = by.s.to_numpy(float), by.x.to_numpy(float)
    n, total = len(by), s.sum()
    rate = x.sum() / total
    d = x - rate * s
    se = np.sqrt((d @ d) / (n - 1) / n) / s.mean()
    session_se = np.sqrt(rate * (1 - rate) / total)
    return {
        "rate": rate,
        "se": se,
        "session_se": session_se,
        "deff": (se / session_se) ** 2,
        "low": rate - Z * se,
        "high": rate + Z * se,
        "n_users": n,
        "sessions_from": int(total),
        "sessions_to": int(x.sum()),
    }


def closed_steps(frame: pd.DataFrame) -> dict:
    users = frame.u.to_numpy()
    out = {}
    for a, b in ((1, 2), (2, 3), (3, 4), (4, 5), (1, 5)):
        out[f"{a}{b}"] = ratio(users, reached(frame, a), reached(frame, b))
    return out


def counts(frame: pd.DataFrame) -> dict:
    return {
        "all": int(len(frame)),
        "closed": [int(reached(frame, k).sum()) for k in range(1, 6)],
        "open": [int(frame[f"o{k}"].sum()) for k in range(1, 6)],
    }


def open_rates(frame: pd.DataFrame) -> dict:
    users = frame.u.to_numpy()
    ones = np.ones(len(frame), bool)
    return {NAMES[k - 1]: ratio(users, ones, frame[f"o{k}"].to_numpy()) for k in range(1, 6)}


# --- comparison with the published extract -------------------------------------------------


def rebuild_funnel(s: pd.DataFrame) -> pd.DataFrame:
    rows = []
    keys = ["day", "device", "channel"]
    for k, _name in enumerate(NAMES, 1):
        g = s.assign(c=reached(s, k), o=s[f"o{k}"], one=1).groupby(keys)[["c", "o", "one"]].sum()
        rows.append(g.assign(step_number=k).reset_index())
    out = pd.concat(rows)
    return out.rename(columns={"c": "sessions_closed", "o": "sessions_open", "one": "n"})


def compare_funnel(s: pd.DataFrame) -> dict:
    mine = rebuild_funnel(s)
    theirs = pd.read_parquet(EXTRACT / "funnel.parquet")
    theirs["day"] = theirs.session_date.astype(int)
    theirs = theirs.rename(
        columns={"device_category": "device", "traffic_source_channel": "channel"}
    )
    keys = ["day", "device", "channel", "step_number"]
    both = mine.merge(theirs, on=keys, how="outer", suffixes=("_a", "_b")).fillna(0)
    return {
        "rows_extract": int(len(theirs)),
        "rows_rebuilt": int(len(mine)),
        "cells_that_differ": {
            c: int((both[f"{c}_a"] != both[f"{c}_b"]).sum())
            for c in ("sessions_closed", "sessions_open", "n")
        },
    }


def buyers_within_14_days(purchases: pd.DataFrame, first: pd.DataFrame, k: int) -> set:
    """Entrants with a closed-funnel purchase on calendar days 0..13 after entering."""
    joined = purchases.merge(first[["u", "day", f"t{k}"]], on="u", suffixes=("_buy", ""))
    gap = np.array(
        [
            (as_date(int(b)) - as_date(int(d))).days
            for b, d in zip(joined.day_buy, joined.day, strict=False)
        ]
    )
    return set(joined.u[(joined.t5 >= joined[f"t{k}"]).to_numpy() & (gap <= 13)])


def rebuild_daily(s: pd.DataFrame) -> pd.DataFrame:
    main = between(s, "main")
    purchases = main[main.t5.notna()][["u", "day", "t5"]]
    rows = []
    for k in range(1, 5):
        at = main[reached(main, k)]
        first = at.sort_values(f"t{k}").drop_duplicates("u")[["u", "day", f"t{k}"]]
        buyers = buyers_within_14_days(purchases, first, k)
        first = first.assign(buy=first.u.isin(buyers))
        day = at.groupby("day").agg(sessions=("u", "size"), users=("u", "nunique"))
        new = first.groupby("day").agg(new_users=("u", "size"), purchasing=("buy", "sum"))
        rows.append(day.join(new).fillna(0).assign(step_number=k).reset_index())
    return pd.concat(rows)


def compare_daily(mine: pd.DataFrame) -> dict:
    theirs = pd.read_parquet(EXTRACT / "daily_users.parquet")
    theirs["day"] = theirs.session_date.astype(int)
    both = mine.merge(theirs, on=["day", "step_number"], suffixes=("_a", "_b"))
    out = {"rows": int(len(both))}
    for a, b in (
        ("sessions_a", "sessions_b"),
        ("users_a", "users_b"),
        ("new_users_a", "new_users_b"),
        ("purchasing", "new_users_purchasing_14d"),
    ):
        complete = both.day <= FOLLOW_UP_LAST_ENTRY
        differ = both[a] != both[b]
        out[b] = {
            "differ": int(differ.sum()),
            "differ_complete_days": int(differ[complete].sum()),
            "largest_gap": float((both[a] - both[b]).abs().max()),
        }
    return out


def compare_ratios(s: pd.DataFrame) -> dict:
    theirs = pd.read_parquet(EXTRACT / "user_ratio.parquet")
    out = {}
    for period in theirs.period.unique():
        part = between(s, period)
        mine = part.assign(x=part.o5.astype(int), one=1).groupby("u")[["one", "x"]].sum()
        mine = mine.value_counts().to_dict()
        other = theirs[theirs.period == period]
        other = {(r.sessions, r.converting_sessions): r.users for r in other.itertuples()}
        out[f"user_ratio_{period}"] = sum(
            1 for key in set(mine) | set(other) if mine.get(key, 0) != other.get(key, 0)
        )
    steps = pd.read_parquet(EXTRACT / "step_user_ratio.parquet")
    cache: dict = {}
    differ = checked = 0
    for key, group in steps.groupby(
        ["period", "dimension", "value", "step_from", "step_to", "funnel"]
    ):
        period, dimension, value, a, b, funnel = key
        if period not in cache:
            cache[period] = between(s, period)
        part = cache[period]
        if dimension != "all":
            part = part[part["device" if dimension == "device" else "channel"] == value]
        if funnel == "closed":
            den, num = reached(part, a), reached(part, b)
        else:
            den, num = np.ones(len(part), bool), part[f"o{b}"].to_numpy()
        mine = (
            pd.DataFrame({"u": part.u.to_numpy()[den], "s": 1, "x": num[den].astype(int)})
            .groupby("u")[["s", "x"]]
            .sum()
            .value_counts()
            .to_dict()
        )
        other = {(r.sessions_from, r.sessions_to): r.users for r in group.itertuples()}
        checked += len(other)
        differ += sum(1 for k in set(mine) | set(other) if mine.get(k, 0) != other.get(k, 0))
    out["step_user_ratio_cells"] = checked
    out["step_user_ratio_differ"] = differ
    return out


# --- dropoff, robustness, weekly, segments -------------------------------------------------


def dropoff(frame: pd.DataFrame) -> dict:
    out = {}
    for a in range(1, 5):
        den, num = reached(frame, a), reached(frame, a + 1)
        people = set(frame.u[den])
        out[f"{a}{a + 1}"] = {
            "lost": int(den.sum() - num.sum()),
            "people": len(people),
            "never": len(people - set(frame.u[num])),
        }
    total = sum(v["lost"] for v in out.values())
    for v in out.values():
        v["share_of_lost"] = v["lost"] / total
    return out


def robustness(main: pd.DataFrame) -> dict:
    steps = [(2, 3), (3, 4), (4, 5)]
    wins = sum(
        max(steps, key=lambda ab: reached(g, ab[0]).sum() - reached(g, ab[1]).sum()) == (2, 3)
        for _, g in main.groupby("day")
    )
    light = {}
    for a, b in steps:
        den, num = reached(main, a), reached(main, b)
        per_user = pd.Series(main.u.to_numpy()[den]).value_counts()
        keep = ~main.u.isin(per_user[per_user > 5].index).to_numpy()
        light[f"{a}{b}"] = int((den & keep).sum() - (num & keep).sum())
    checkout = main.o4.to_numpy() & ~reached(main, 4)
    purchase = main.o5.to_numpy() & ~reached(main, 5)
    hidden = checkout | purchase
    lost = {f"{a}{b}": int(reached(main, a).sum() - reached(main, b).sum()) for a, b in steps}
    x = int(hidden.sum())
    movable = int((hidden & reached(main, 2) & ~reached(main, 3)).sum())
    needed = (lost["23"] - max(lost["34"], lost["45"])) // 2 + 1
    return {
        "days": int(main.day.nunique()),
        "days_won": int(wins),
        "without_heavy": light,
        "checkout_outside": int(checkout.sum()),
        "purchase_outside": int(purchase.sum()),
        "outside_both": int((checkout & purchase).sum()),
        "hidden_and_viewed_no_cart": movable,
        "hidden_carts": x,
        "lost_after_adding": lost["23"] - x,
        "runner_up_after_adding": max(lost["34"] + x, lost["45"]),
        "needed_to_change": int(needed),
    }


def weekly(main: pd.DataFrame) -> list:
    start = as_date(20201126)
    weeks = main.day.map(lambda d: (as_date(int(d)) - start).days // 7 + 1)
    out = []
    for week, g in main.groupby(weeks):
        row = {"week": int(week), "days": int(g.day.nunique())}
        for a in range(1, 5):
            den, num = int(reached(g, a).sum()), int(reached(g, a + 1).sum())
            row[f"{a}{a + 1}"] = {"from": den, "to": num, "rate": num / den}
        out.append(row)
    return out


def segments(main: pd.DataFrame) -> dict:
    total = closed_steps(main)
    lost_all = {k: v["sessions_from"] - v["sessions_to"] for k, v in total.items()}
    out, overlap = {}, {}
    for dimension, column, reference in (
        ("device", "device", "desktop"),
        ("channel", "channel", "google / organic"),
    ):
        groups = {value: closed_steps(g) for value, g in main.groupby(column)}
        for value, steps in groups.items():
            for key, v in steps.items():
                v["share_from"] = v["sessions_from"] / total[key]["sessions_from"]
                v["lost"] = v["sessions_from"] - v["sessions_to"]
                v["share_lost"] = v["lost"] / lost_all[key]
                if value != reference:
                    base = groups[reference][key]
                    half = Z * np.hypot(v["se"], base["se"])
                    v["difference"] = v["rate"] - base["rate"]
                    v["difference_low"] = v["difference"] - half
                    v["difference_high"] = v["difference"] + half
        out[dimension] = groups
        for k in ("12", "23"):
            overlap[f"{dimension}_{k}"] = (
                sum(g[k]["n_users"] for g in groups.values()) / total[k]["n_users"] - 1
            )
    out["overlap"] = overlap
    return out


# --- baselines, traffic, sample sizes ------------------------------------------------------


def first_entries(main: pd.DataFrame, k: int) -> pd.DataFrame:
    at = main[reached(main, k)]
    return at.sort_values(f"t{k}").drop_duplicates("u")[["u", "day", f"t{k}"]]


def baselines(main: pd.DataFrame) -> tuple[dict, dict]:
    base, traffic = {}, {}
    purchases = main[main.t5.notna()][["u", "day", "t5"]]
    scenarios = {"all": "main", "holiday": "holiday", "january": "january"}
    for k in range(1, 5):
        first = first_entries(main, k)
        buyers = buyers_within_14_days(purchases, first, k)
        for scenario, period in scenarios.items():
            part = between(main, period)
            new = between(first, period)
            days = part.day.nunique()
            sessions = int(reached(part, k).sum())
            traffic[f"{scenario}_{k}"] = {
                "days": int(days),
                "sessions": sessions,
                "new_users": len(new),
                "sessions_per_day": sessions / days,
                "new_users_per_day": len(new) / days,
            }
            eligible = new[new.day <= FOLLOW_UP_LAST_ENTRY]
            hits = int(eligible.u.isin(buyers).sum())
            n = len(eligible)
            p = hits / n if n else float("nan")
            half = Z * np.sqrt(p * (1 - p) / n) if n else float("nan")
            base[f"purchase_14d_{scenario}_{k}"] = {
                "n": n,
                "success": hits,
                "rate": p,
                "low": p - half,
                "high": p + half,
            }
            at = part[reached(part, k)]
            moved = at.groupby("u")[f"t{k + 1}"].count() > 0
            p, n = float(moved.mean()), len(moved)
            half = Z * np.sqrt(p * (1 - p) / n)
            base[f"next_step_{scenario}_{k}"] = {
                "n": n,
                "success": int(moved.sum()),
                "rate": p,
                "low": p - half,
                "high": p + half,
            }
            session = ratio(part.u.to_numpy(), reached(part, k), reached(part, k + 1))
            base[f"per_session_{scenario}_{k}"] = session
    return base, traffic


def per_group(p: float, relative: float, factor: float = 1.0) -> int:
    pt = p * (1 + relative)
    return int(np.ceil(factor * (Z + ZB) ** 2 * (p * (1 - p) + pt * (1 - pt)) / (pt - p) ** 2))


def sample_sizes(base: dict, traffic: dict) -> dict:
    out = {}
    for k in range(1, 5):
        for scenario in ("all", "holiday", "january"):
            for metric in ("purchase_14d", "next_step"):
                for mde in (0.05, 0.10):
                    p = base[f"{metric}_{scenario}_{k}"]["rate"]
                    total = 2 * per_group(p, mde)
                    daily = traffic[f"{scenario}_{k}"]["new_users_per_day"]
                    enrol = int(np.ceil(total / daily / 7))
                    out[f"{metric}_{scenario}_{k}_{int(mde * 100)}"] = {
                        "total": total,
                        "enrolment_weeks": enrol,
                        "weeks": enrol + (2 if metric == "purchase_14d" else 0),
                    }
            for mde in (0.05, 0.10):
                p = base[f"per_session_{scenario}_{k}"]["rate"]
                total = 2 * per_group(p, mde)
                daily = traffic[f"{scenario}_{k}"]["sessions_per_day"]
                out[f"per_session_{scenario}_{k}_{int(mde * 100)}"] = {
                    "total": total,
                    "weeks": int(np.ceil(total / daily / 7)),
                }
    return out


def power_two(p: float, pt: float, n_control: float, n_treatment: float, factor: float) -> float:
    se = np.sqrt(factor * (p * (1 - p) / n_control + pt * (1 - pt) / n_treatment))
    return float(stats.norm.sf(Z - abs(pt - p) / se))


def plan(main: pd.DataFrame, base: dict, traffic: dict) -> dict:
    deff = base["per_session_all_2"]["deff"]
    looks = [0.5, 0.75, 1.0]
    bounds = walk(looks, spending=spent_obf)[2]
    inflation = (drift_for_power(looks, bounds) / (Z + ZB)) ** 2
    factor = deff * inflation
    january = traffic["january_2"]
    max_sessions = int(np.ceil(january["sessions_per_day"] * 28))
    people = int(np.ceil(january["new_users_per_day"] * 28))
    scenario_rates = {s: base[f"per_session_{s}_2"]["rate"] for s in ("holiday", "all", "january")}
    scenario_traffic = {s: traffic[f"{s}_2"]["sessions_per_day"] for s in scenario_rates}
    main_weekly = weekly(main)
    scenario_rates["lowest_week"] = min(w["23"]["rate"] for w in main_weekly)
    scenario_traffic["lowest_week"] = january["sessions_per_day"]
    out = {
        "deff": deff,
        "inflation": inflation,
        "bounds": bounds,
        "max_sessions": max_sessions,
        "people": people,
        "people_week1": int(np.ceil(january["new_users_per_day"] * 7)),
        "look_sessions": [int(np.ceil(max_sessions * t)) for t in looks],
        "sizes": {},
        "power": {},
        "lowest_week_rate": scenario_rates["lowest_week"],
    }
    for name, p in scenario_rates.items():
        for mde in (0.05, 0.075, 0.10):
            total = 2 * per_group(p, mde, factor)
            out["sizes"][f"{name}_{mde}"] = {
                "total": total,
                "weeks": int(np.ceil(total / scenario_traffic[name] / 7)),
            }
        half = max_sessions / 2
        mde80 = optimize.brentq(
            lambda r, p=p, half=half: power_two(p, p * (1 + r), half, half, factor) - 0.8, 1e-4, 1.0
        )
        out["power"][name] = {
            "power": power_two(p, p * 1.1, half, half, factor),
            "mde80": mde80,
            "absolute_mde80": p * mde80,
        }
    out["extra_cart_sessions_per_week"] = max_sessions / 4 * scenario_rates["january"] * 0.1
    guard = {
        "purchase_14d": (base["purchase_14d_january_2"]["rate"], people, 1.0),
        "checkout_per_session": (
            float(
                reached(between(main, "january"), 4).sum()
                / reached(between(main, "january"), 2).sum()
            ),
            max_sessions,
            deff,
        ),
    }
    out["guardrails"] = {}
    for name, (p, units, design) in guard.items():
        half = units / 2
        row = {
            "baseline": p,
            "units": units,
            "power": {
                str(d): power_two(p, p * (1 - d), half, half, design) for d in (0.05, 0.1, 0.2)
            },
        }
        row["drop80"] = optimize.brentq(
            lambda d, p=p, half=half, design=design: (
                power_two(p, p * (1 - d), half, half, design) - 0.8
            ),
            1e-4,
            0.99,
        )
        out["guardrails"][name] = row
    out["srm"] = {}
    for n in (out["people_week1"], people):
        k = n // 2
        while stats.chisquare([k, n - k]).pvalue >= 0.001:
            k += 1
        out["srm"][str(n)] = {"from": int(k), "share": k / n}
    return out


# --- A/A on real people --------------------------------------------------------------------


def aa(main: pd.DataFrame) -> dict:
    users = main.u.to_numpy()
    metrics = {"purchase_per_session": (np.ones(len(main), bool), main.o5.to_numpy())}
    for a in range(1, 5):
        metrics[f"{a}{a + 1}"] = (reached(main, a), reached(main, a + 1))
    out = {"seed": AA_SEED, "runs": AA_RUNS}
    for number, (name, (den, num)) in enumerate(metrics.items()):
        by = pd.DataFrame({"u": users[den], "s": 1, "x": num[den].astype(int)}).groupby("u").sum()
        cells = by.value_counts()
        s = cells.index.get_level_values("s").to_numpy(float)
        x = cells.index.get_level_values("x").to_numpy(float)
        m = cells.to_numpy()
        rng = np.random.default_rng([AA_SEED, number])
        stats_out = {"delta": [], "naive": []}
        for _ in range(AA_RUNS // 2000):
            first = rng.binomial(m, 0.5, size=(2000, len(m)))
            sides = []
            for w in (first, m - first):
                n, ss, sx = w.sum(1), w @ s, w @ x
                r = sx / ss
                d2 = w @ (x * x) - 2 * r * (w @ (s * x)) + r * r * (w @ (s * s))
                sides.append((r, d2 / (n - 1) / n / (ss / n) ** 2, r * (1 - r) / ss))
            gap = sides[1][0] - sides[0][0]
            stats_out["delta"].append(gap / np.sqrt(sides[0][1] + sides[1][1]))
            stats_out["naive"].append(gap / np.sqrt(sides[0][2] + sides[1][2]))
        row = {}
        for method, values in stats_out.items():
            z = np.concatenate(values)
            row[method] = {"false_alarm": float((np.abs(z) > Z).mean()), "z_sd": float(z.std())}
        out[name] = row
    return out


def main() -> None:
    s = pd.read_parquet(WORK / "sessions.parquet")
    for k in range(1, 6):
        s[f"o{k}"] = s[f"o{k}"].fillna(False).astype(bool)
    main_rows = between(s, "main")
    early = between(s, "before_main")
    base, traffic = baselines(main_rows)
    early_days = early.groupby("day").t3.count()
    purchase_gap = s.o5 & s.t5.isna()
    out = {
        "extract_funnel": compare_funnel(s),
        "extract_daily": compare_daily(rebuild_daily(s)),
        "extract_ratios": compare_ratios(s),
        "counts": {p: counts(between(s, p)) for p in ("full", "main", "before_main")},
        "users": {p: int(between(s, p).u.nunique()) for p in ("full", "main")},
        "closed": {p: closed_steps(between(s, p)) for p in ("full", "main", "january", "holiday")},
        "open": {p: open_rates(between(s, p)) for p in ("full", "main")},
        "dropoff": {p: dropoff(between(s, p)) for p in ("full", "main")},
        "robustness": robustness(main_rows),
        "weekly": weekly(main_rows),
        "segments": segments(main_rows),
        "segments_full": segments(between(s, "full")),
        "baselines": base,
        "traffic": traffic,
        "sizes": sample_sizes(base, traffic),
        "plan": plan(main_rows, base, traffic),
        "aa": aa(main_rows),
        "quality": {
            "early_days": int(early.day.nunique()),
            "early_days_without_cart": int((early_days == 0).sum()),
            "unknown_channel": {
                p: int((between(s, p).channel == "unknown").sum())
                for p in ("full", "main", "before_main")
            },
            "devices": sorted(s.device.dropna().unique()),
            "device_missing": int(s.device.isna().sum()),
            "no_session_start": {p: int((~between(s, p).o1).sum()) for p in ("full", "main")},
            "purchase_outside": {
                p: [int(purchase_gap[between(s, p).index].sum()), int(between(s, p).o5.sum())]
                for p in ("full", "main")
            },
            "purchase_outside_without_cart_full": int((purchase_gap & ~s.o3).sum()),
            "checkout_outside_main": [
                int((main_rows.o4 & main_rows.t4.isna()).sum()),
                int(main_rows.o4.sum()),
            ],
        },
    }
    save("ga4", out)
    print("extract funnel", out["extract_funnel"])
    print("extract daily", out["extract_daily"])
    print("extract ratios", out["extract_ratios"])
    print("counts", out["counts"])
    print("robust", out["robustness"])
    print("quality", out["quality"])
    print("aa", {k: v for k, v in out["aa"].items()})
    print("plan", {k: v for k, v in out["plan"].items()})


if __name__ == "__main__":
    main()
