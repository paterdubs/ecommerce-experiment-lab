"""Run the whole plan and write reports/results/validation_*.csv.

uv run python tests/validation/run_validation.py
"""

import csv
import os
import sys
import time

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")

from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import checks_behaviour as behaviour  # noqa: E402
import checks_coverage as coverage  # noqa: E402
import checks_diagnosis as diagnosis  # noqa: E402
import checks_reference as reference  # noqa: E402
import checks_segments as segments  # noqa: E402
import checks_sequential as seq  # noqa: E402
import plan  # noqa: E402
from common import COLUMNS, row, share_row  # noqa: E402

RESULTS = HERE.parents[1] / "reports" / "results"
WORKERS = 3
VERDICTS = {
    "cons": "consistent_with_random_assignment",
    "miss": "control_missing_exposed",
    "anom": "anomalous",
    "nodist": "not_distinguishable",
}


def tasks():
    out = []
    for family, (function, configs) in coverage.FAMILIES.items():
        for name in configs:
            out += [
                (("coverage", family, name), function, (name, i)) for i in range(coverage.CHUNKS)
            ]
    for kind, function, cases in (
        ("alpha", seq.type_one_chunk, seq.ALPHA_CASES),
        ("power", seq.power_chunk, seq.POWER_CASES),
        ("peek", seq.peek_chunk, seq.PEEK_CASES),
    ):
        for name in cases:
            out += [((kind, name), function, (name, i)) for i in range(seq.CHUNKS)]
    for kind, function, cases in (
        ("decide", behaviour.decide_chunk, tuple(plan.DECIDE_CONFIGS)),
        ("session", behaviour.session_chunk, behaviour.SESSION_CASES),
    ):
        for name in cases:
            out += [((kind, name), function, (name, i)) for i in range(behaviour.CHUNKS)]
    for case, *_ in diagnosis.CASES:
        out += [
            (("diagnosis", case), diagnosis.diagnosis_chunk, (case, i))
            for i in range(diagnosis.CHUNKS)
        ]
    return out


def combine(parts):
    total = {}
    for part in parts:
        for key, value in part.items():
            if key == "control_min":
                total[key] = min(total.get(key, value), value)
            else:
                total[key] = total.get(key, 0) + value
    return total


def rows_for(key, hits):
    kind = key[0]
    if kind == "coverage":
        _, _, name = key
        rows = []
        for suffix, count in hits.items():
            label, limited = coverage.LABELS[suffix]
            rows.append(
                share_row(
                    f"C-{suffix}-{name}",
                    "coverage",
                    f"Độ phủ 95%: {label}, cấu hình {name}",
                    int(count),
                    plan.COVERAGE_RUNS,
                    band=plan.COVERAGE_BAND if limited else None,
                )
            )
        return rows
    if kind == "alpha":
        return seq.type_one_rows(key[1], hits["hits"])
    if kind == "power":
        return seq.power_rows(key[1], hits["hits"])
    if kind == "peek":
        return seq.peek_rows(key[1], hits["hits"])
    if kind == "decide":
        return behaviour.decide_rows(key[1], hits)
    if kind == "session":
        return behaviour.session_rows(key[1], hits)
    case = key[1]
    _, source, scenario, rate = next(c for c in diagnosis.CASES if c[0] == case)
    label = {"library": "bộ sinh của dự án", "own": "bộ sinh viết riêng"}[source]
    extra = f", tỷ lệ thấy {rate:g}" if rate else ""
    rows = [
        share_row(
            f"L-{case}",
            "diagnosis",
            f"Chẩn đoán λ đúng: {scenario}, {label}{extra}",
            hits["correct"],
            plan.DIAGNOSIS_RUNS,
            minimum=plan.DIAGNOSIS_MIN_CORRECT,
        )
    ]
    rows.append(
        row(
            f"L-{case}-n",
            "diagnosis",
            f"Nhóm chứng nhỏ nhất: {scenario}, {label}{extra}",
            hits["control_min"],
            "",
            plan.DIAGNOSIS_RUNS,
        )
    )
    described = f"{scenario}, {label}{extra}"
    for short, verdict in VERDICTS.items():
        rows.append(
            row(
                f"L-{case}-{short}",
                "diagnosis",
                f"Số lượt trả {verdict}: {described}",
                hits.get(f"v_{verdict}", 0),
                "",
                plan.DIAGNOSIS_RUNS,
            )
        )
    rows.append(
        row(
            f"L-{case}-mean",
            "diagnosis",
            f"λ ước lượng trung bình: {described}",
            float(hits["lambda_sum"] / plan.DIAGNOSIS_RUNS),
            "",
            plan.DIAGNOSIS_RUNS,
        )
    )
    if case == "own_label_sampled":
        rows.append(
            row(
                f"L-{case}-alt",
                "diagnosis",
                f"Số lượt khoảng 99% của ước lượng viết lại chứa 1: {described}",
                hits["own_keeps_one"],
                "",
                plan.DIAGNOSIS_RUNS,
            )
        )
    return rows


def write(path, rows, columns):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    start = time.time()
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows = reference.run() + seq.boundary_rows() + behaviour.rule_rows()
    segment_rows, table = segments.run()
    rows += segment_rows
    print(f"deterministic checks done in {time.time() - start:.0f}s", flush=True)
    grouped = {}
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        submitted = [(key, pool.submit(function, *args)) for key, function, args in tasks()]
        for done, (key, future) in enumerate(submitted, 1):
            grouped.setdefault(key, []).append(future.result())
            if done % 10 == 0 or done == len(submitted):
                print(f"{done}/{len(submitted)} parts, {time.time() - start:.0f}s", flush=True)
    for key, parts in grouped.items():
        rows += rows_for(key, combine(parts))
    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)), "duplicate check codes"
    write(RESULTS / "validation_checks.csv", sorted(rows, key=lambda r: r["code"]), COLUMNS)
    write(RESULTS / "validation_segments.csv", table, tuple(table[0]))
    failed = sorted(r["code"] for r in rows if r["verdict"] == "không đạt")
    print(f"{len(rows)} checks, not passed: {failed}")


if __name__ == "__main__":
    main()
