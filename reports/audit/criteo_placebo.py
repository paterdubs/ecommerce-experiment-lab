"""Placebo splits: cut each segment's treatment group at random, 200 times, seed of our own."""

from __future__ import annotations

import numpy as np
from common import WORK, load, save
from scipy import stats

SEED = 77_031
SPLITS = 200
SHARE = 0.15
CAPACITY = 14_100_000
CHUNK = 100_000
SEGMENTS = "ABCDEFGH"


def treatment_rows(a: int, b: int, flags) -> np.ndarray:
    return a + np.flatnonzero(flags[a:b, 0] == 1)


def split_stats(rows: np.ndarray, x, offset, rng) -> tuple[np.ndarray, np.ndarray]:
    """max |SMD| and balance p of each of the SPLITS random splits of `rows`."""
    iu = np.triu_indices(12)
    n_small = np.zeros(SPLITS)
    small_sum = np.zeros((SPLITS, 12))
    small_prod = np.zeros((SPLITS, len(iu[0])))
    total_sum = np.zeros(12)
    total_prod = np.zeros(len(iu[0]))
    for lo in range(0, len(rows), CHUNK):
        v = (x[rows[lo : lo + CHUNK]] - offset).astype("float64")
        products = v[:, iu[0]] * v[:, iu[1]]
        mask = (rng.random((len(v), SPLITS), dtype=np.float32) < SHARE).astype("float32")
        n_small += mask.sum(axis=0, dtype="float64")
        small_sum += (v.astype("float32").T @ mask).T.astype("float64")
        small_prod += (products.astype("float32").T @ mask).T.astype("float64")
        total_sum += v.sum(axis=0)
        total_prod += products.sum(axis=0)

    n = len(rows)
    biggest, p_value = np.empty(SPLITS), np.empty(SPLITS)
    for r in range(SPLITS):
        moments = []
        for size, s, q in (
            (n_small[r], small_sum[r], small_prod[r]),
            (n - n_small[r], total_sum - small_sum[r], total_prod - small_prod[r]),
        ):
            mean = s / size
            second = np.zeros((12, 12))
            second[iu] = q
            second = second + second.T - np.diag(np.diag(second))
            moments.append((size, mean, (second - size * np.outer(mean, mean)) / (size - 1)))
        (na, ma, sa), (nb, mb, sb) = moments
        d = ma - mb
        biggest[r] = np.abs(d / np.sqrt((np.diag(sa) + np.diag(sb)) / 2)).max()
        q = d @ np.linalg.solve(sa / na + sb / nb, d)
        p_value[r] = stats.chi2.sf(q, 12)
    return biggest, p_value


def main() -> None:
    base = load("criteo_base")
    observed = load("criteo")
    n = base["rows"]
    x = np.memmap(WORK / "x.dat", dtype="float64", mode="r", shape=(CAPACITY, 12))
    flags = np.memmap(WORK / "flags.dat", dtype="uint8", mode="r", shape=(CAPACITY, 4))[:n]
    offset = x[:200_000].mean(axis=0)
    starts = [0] + base["segment_last_rows"][:-1]
    jobs = [
        (s, [(a, b)]) for s, a, b in zip(SEGMENTS, starts, base["segment_last_rows"], strict=False)
    ]
    jobs.append(("ALL", [(0, n)]))
    out = {}
    for number, (name, spans) in enumerate(jobs):
        rows = np.concatenate([treatment_rows(a, b, flags) for a, b in spans])
        biggest, p_value = split_stats(rows, x, offset, np.random.default_rng([SEED, number]))
        real = (observed["all"] if name == "ALL" else observed["segments"][name])["max_smd"]
        out[name] = {
            "median_max_smd": float(np.median(biggest)),
            "largest_max_smd": float(biggest.max()),
            "splits_at_least_real": int((biggest >= real).sum()),
            "median_balance_p": float(np.median(p_value)),
            "share_p_below_0_05": float((p_value < 0.05).mean()),
        }
        print(name, {k: round(v, 5) for k, v in out[name].items()}, flush=True)
    save("placebo", {"seed": SEED, "splits": SPLITS, "segments": out})


if __name__ == "__main__":
    main()
