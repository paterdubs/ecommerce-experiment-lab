"""Part C: what does looking at an experiment early and often cost?

C1 is in `c_aa` (random A/A splits of real Criteo users), C2 in `c_asos` (real time points
of the ASOS experiments). The two data sets come from different sources and are never
combined. Writes `reports/results/c_*.csv`. Run with

    uv run --no-sync python analysis/c_peeking.py

Cost of a sequential boundary (`c_design.csv`), for equally spaced looks and 80% power:

    inflation_factor = maximum sample size / sample size of a single look
    average share of the maximum = E[information at which the experiment stops]
    average relative to a single look = inflation_factor * that share
"""

import os

# Set before NumPy is imported: keeps the matrix products on three threads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "3")
os.environ.setdefault("OMP_NUM_THREADS", "3")

import csv  # noqa: E402

import c_aa  # noqa: E402
import c_asos  # noqa: E402
import numpy as np  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from explab import build, config  # noqa: E402
from explab.stats.sequential import sequential_design  # noqa: E402

POWER = 0.8


def write_csv(name: str, rows: list[dict]) -> None:
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RESULTS_DIR / name, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def design_rows() -> list[dict]:
    rows = []
    for n_looks in c_aa.LOOKS:
        fractions = np.arange(1, n_looks + 1) / n_looks
        for rule, spending in c_aa.SPENDING.items():
            design = sequential_design(fractions, c_aa.ALPHA, POWER, spending)
            rows.append(
                {
                    "looks": n_looks,
                    "rule": rule,
                    "alpha": c_aa.ALPHA,
                    "power": POWER,
                    "inflation_factor": design.inflation_factor,
                    "final_z_bound": design.boundaries.z_bounds[-1],
                    "average_share_of_maximum_with_effect": (
                        design.under_alternative.expected_information
                    ),
                    "average_share_of_maximum_no_effect": design.under_null.expected_information,
                    "average_vs_single_look_with_effect": design.average_sample_ratio_alternative,
                    "average_vs_single_look_no_effect": design.average_sample_ratio_null,
                }
            )
    return rows


def control_counts() -> tuple[int, dict[str, int]]:
    """People and outcomes of the control group of segment A."""
    moments = build.read_moments(config.INTERIM_DIR / build.MOMENTS_TABLE)
    # Nobody in a control group saw an ad, so this one cell is the whole group.
    if ("A", 0, 1) in moments:
        raise ValueError("control group of segment A has exposed people")
    control = moments[("A", 0, 0)]
    totals = {
        name: round(float(control.total[control.columns.index(name)])) for name in c_aa.OUTCOMES
    }
    return control.n, totals


def main() -> None:
    n_people, successes = control_counts()
    summary, by_look = c_aa.run(n_people, successes)
    write_csv("c_aa.csv", summary)
    write_csv("c_aa_by_look.csv", by_look)
    write_csv("c_design.csv", design_rows())

    frame = pq.read_table(config.INTERIM_DIR / build.ASOS_TABLE).to_pandas()
    pairs, looks = c_asos.analyse(frame)
    write_csv("c_asos_pairs.csv", pairs.to_dict("records"))
    write_csv("c_asos_summary.csv", c_asos.summarise(pairs))
    write_csv("c_asos_looks.csv", looks[looks["binary"]].to_dict("records"))
    print("Wrote reports/results/c_*.csv")


if __name__ == "__main__":
    main()
