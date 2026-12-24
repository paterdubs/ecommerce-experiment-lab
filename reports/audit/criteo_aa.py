"""A/A on segment A's control group: random halves and random "days", seed of our own."""

from __future__ import annotations

import numpy as np
from common import load, save
from sequential import equal_looks, spent_obf, spent_pocock, walk

SEED = 41_227
RUNS = 20_000


def z_paths(people: int, successes: int, looks: int, rng) -> np.ndarray:
    cells = np.full(2 * looks, 1 / (2 * looks))
    hit = rng.multinomial(successes, cells, size=RUNS).reshape(RUNS, looks, 2)
    miss = rng.multinomial(people - successes, cells, size=RUNS).reshape(RUNS, looks, 2)
    x = hit.cumsum(axis=1).astype(float)
    n = x + miss.cumsum(axis=1)
    p = x / n
    se = np.sqrt((p * (1 - p) / n).sum(axis=2))
    return (p[..., 1] - p[..., 0]) / se


def main() -> None:
    a = load("criteo")["segments"]["A"]
    people = int(round(a["n_c"]))
    out = {"people": people, "seed": SEED, "runs": RUNS}
    for number, name in enumerate(("visit", "conversion")):
        successes = int(round(a["events"][name]["C"]))
        for looks in (7, 14, 28):
            z = np.abs(
                z_paths(people, successes, looks, np.random.default_rng([SEED, number, looks]))
            )
            times = equal_looks(looks)
            out[f"{name}_{looks}"] = {
                "successes": successes,
                "every_look_1_96": float((z > 1.96).any(axis=1).mean()),
                "final_look_only": float((z[:, -1] > 1.96).mean()),
                "obrien_fleming": float((z >= walk(times, spending=spent_obf)[2]).any(1).mean()),
                "pocock": float((z >= walk(times, spending=spent_pocock)[2]).any(1).mean()),
            }
            print(name, looks, out[f"{name}_{looks}"], flush=True)
    save("criteo_aa", out)


if __name__ == "__main__":
    main()
