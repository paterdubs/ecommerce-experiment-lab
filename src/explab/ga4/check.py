"""`explab ga4 dry-run` and `explab ga4 check`.

`check` computes every control number twice, with two independently written queries,
compares the two and then compares them with the numbers in `CONTROLS`. It also writes
the measurements of the data traps K14 to K18. Only aggregates are read and written.
"""

import csv
import io
import math
import os
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from explab import config
from explab.ga4 import client, queries

CONTROL_FILE = "ga4_control.csv"
TRAPS_FILE = "ga4_traps.csv"
EXIT_FAILED = 1
# Revenue is a float sum: its last digits depend on the order BigQuery adds in.
REVENUE_TOLERANCE = 0.005

STEPS = ("session_start", "view_item", "add_to_cart", "begin_checkout", "purchase")

Key = tuple[str, str]  # (metric, dimension)
Value = tuple[int, float | None]  # (count, revenue)

# The control numbers of the whole sample (20201101 to 20210131), measured on BigQuery
# by both computations. A difference means that the data or a query has changed.
CONTROLS: dict[Key, Value] = {
    ("events", ""): (4_295_584, None),
    ("users", ""): (270_154, None),
    ("days", ""): (92, None),
    ("sessions", ""): (360_129, None),
    ("closed_funnel", "session_start"): (354_857, None),
    ("closed_funnel", "view_item"): (75_264, None),
    ("closed_funnel", "add_to_cart"): (14_892, None),
    ("closed_funnel", "begin_checkout"): (5_325, None),
    ("closed_funnel", "purchase"): (2_802, None),
    ("open_funnel", "session_start"): (354_857, None),
    ("open_funnel", "view_item"): (77_020, None),
    ("open_funnel", "add_to_cart"): (15_188, None),
    ("open_funnel", "begin_checkout"): (11_106, None),
    ("open_funnel", "purchase"): (4_848, None),
    ("valid_orders", ""): (4_451, 307_640.0),
}
KEYS = tuple(CONTROLS)

CONTROL_COLUMNS = (
    "metric",
    "dimension",
    "n_first",
    "n_second",
    "revenue_first",
    "revenue_second",
    "match",
)
TRAP_COLUMNS = ("trap", "metric", "dimension", "n", "amount")


@dataclass(frozen=True)
class Comparison:
    metric: str
    dimension: str
    first: Value
    second: Value

    @property
    def match(self) -> bool:
        return _same(self.first, self.second)


def _same(a: Value, b: Value) -> bool:
    if a[0] != b[0]:
        return False
    if a[1] is None and b[1] is None:
        return True
    return math.isclose(a[1] or 0.0, b[1] or 0.0, rel_tol=1e-9, abs_tol=REVENUE_TOLERANCE)


def _values(rows: Sequence[dict]) -> dict[Key, Value]:
    return {(row["metric"], row["dimension"]): (row["n"], row["revenue"]) for row in rows}


def compare(overview: Sequence[dict], crosscheck: Sequence[dict], days: int) -> list[Comparison]:
    """Pair the two computations. A combination without a row counts as 0.

    `overview` counts days as the distinct `event_date` values; `days` is the second
    count, of the daily tables.
    """
    first, second = _values(overview), _values(crosscheck)
    unknown = sorted(set(second) - set(KEYS))
    if unknown:
        raise client.BigQueryError(f"Truy vấn đối chiếu trả về chỉ số lạ: {unknown}")
    first[("days", "")] = (sum(metric == "events_by_date" for metric, _ in first), None)
    second[("days", "")] = (days, None)
    return [Comparison(*key, first.get(key, (0, None)), second.get(key, (0, None))) for key in KEYS]


def consistency_problems(overview: Sequence[dict]) -> list[str]:
    """Relations that must hold whatever the data is."""
    values = {key: value[0] for key, value in _values(overview).items()}
    problems = []
    if values.get(("events", ""), 0) <= 0:
        problems.append("Không có event nào.")
    for total, by_date in (("events", "events_by_date"), ("sessions", "sessions_by_start_date")):
        added = sum(n for (metric, _), n in values.items() if metric == by_date)
        if added != values.get((total, ""), 0):
            problems.append(f"Cộng theo ngày không bằng tổng: {total}.")
    closed = [values.get(("closed_funnel", step), 0) for step in STEPS]
    opened = [values.get(("open_funnel", step), 0) for step in STEPS]
    if any(later > earlier for earlier, later in zip(closed, closed[1:], strict=False)):
        problems.append("Phễu đóng tăng ở một bước.")
    if any(inside > outside for inside, outside in zip(closed, opened, strict=True)):
        problems.append("Phễu đóng lớn hơn phễu mở.")
    return problems


def _money(value: float | None) -> str:
    return "" if value is None else f"{value:.2f}"


def _csv_text(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def control_csv(comparisons: Sequence[Comparison]) -> str:
    rows = [
        (
            c.metric,
            c.dimension,
            c.first[0],
            c.second[0],
            _money(c.first[1]),
            _money(c.second[1]),
            "true" if c.match else "false",
        )
        for c in comparisons
    ]
    return _csv_text(CONTROL_COLUMNS, rows)


def traps_csv(traps: Sequence[dict]) -> str:
    for row in traps:
        # A new column could carry identifiers into a published file.
        if set(row) != set(TRAP_COLUMNS):
            raise client.BigQueryError(f"Truy vấn đo bẫy trả về cột lạ: {sorted(row)}")
    ordered = sorted(traps, key=lambda r: (r["trap"], r["metric"], r["dimension"]))
    rows = [(r["trap"], r["metric"], r["dimension"], r["n"], _money(r["amount"])) for r in ordered]
    return _csv_text(TRAP_COLUMNS, rows)


def _write_all(directory: Path, contents: dict[str, str]) -> None:
    """Write every file to a temporary name first, so that none is left half written."""
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory, prefix=".ga4-") as temporary:
        for name, text in contents.items():
            (Path(temporary) / name).write_text(text, encoding="utf-8", newline="")
        for name in contents:
            os.replace(Path(temporary) / name, directory / name)


def _format(comparisons: Sequence[Comparison], controls: dict[Key, Value] | None) -> str:
    def text(value: Value) -> str:
        return str(value[0]) if value[1] is None else f"{value[0]} / {_money(value[1])}"

    lines = [("Chỉ số", "Cách 1", "Cách 2", "Số kiểm soát", "Đạt")]
    for c in comparisons:
        expected = None if controls is None else controls[(c.metric, c.dimension)]
        passed = c.match and (expected is None or _same(c.first, expected))
        lines.append(
            (
                f"{c.metric} {c.dimension}".rstrip(),
                text(c.first),
                text(c.second),
                "" if expected is None else text(expected),
                "đạt" if passed else "LỆCH",
            )
        )
    widths = [max(len(line[i]) for line in lines) for i in range(len(lines[0]))]
    return "\n".join(
        "  ".join(v.ljust(w) for v, w in zip(line, widths, strict=True)).rstrip() for line in lines
    )


def _check(
    connection: client.BigQuery, results_dir: Path, controls: dict[Key, Value] | None
) -> int:
    params = queries.date_params()
    billed = 0

    def rows_of(sql: str) -> tuple[dict[str, Any], ...]:
        nonlocal billed
        result = connection.run_query(sql, params=params)
        billed += result.billed_bytes or 0
        return result.rows or ()

    overview = rows_of(queries.read_sql("overview"))
    crosscheck = rows_of(queries.read_sql("crosscheck"))
    days = rows_of(queries.DAYS_SQL)[0]["n"]
    traps = rows_of(queries.read_sql("traps"))

    comparisons = compare(overview, crosscheck, days)
    _write_all(
        results_dir,
        {CONTROL_FILE: control_csv(comparisons), TRAPS_FILE: traps_csv(traps)},
    )
    print(_format(comparisons, controls))
    print(f"Tổng dung lượng đã tính phí: {client.format_bytes(billed)}.")

    failures = consistency_problems(overview)
    for c in comparisons:
        name = f"{c.metric} {c.dimension}".rstrip()
        if not c.match:
            failures.append(f"Hai cách tính lệch nhau: {name}.")
        elif controls is not None and not _same(c.first, controls[(c.metric, c.dimension)]):
            failures.append(f"Lệch số kiểm soát: {name}.")
    for failure in failures:
        print(failure, file=sys.stderr)
    if failures:
        return EXIT_FAILED
    print(f"Đạt cả {len(comparisons)} số kiểm soát.")
    return 0


def run(
    *,
    connection: client.BigQuery | None = None,
    results_dir: Path | None = None,
    controls: dict[Key, Value] | None = CONTROLS,
) -> int:
    """Run the queries, write both CSV files and return 0 only if every number matches."""
    try:
        connection = connection or client.connect()
        return _check(connection, results_dir or config.RESULTS_DIR, controls)
    except (client.BigQueryError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_FAILED


def dry_run(*, connection: client.BigQuery | None = None) -> int:
    """Print what every query file would scan, without running any of them."""
    total = 0
    try:
        connection = connection or client.connect(echo=lambda _: None)
        for name in queries.NAMES:
            result = connection.run_query(
                queries.read_sql(name), params=queries.params_for(name), dry_run_only=True
            )
            total += result.estimated_bytes
            print(f"{name}.sql: {client.format_bytes(result.estimated_bytes)}")
    except (client.BigQueryError, OSError) as error:
        print(error, file=sys.stderr)
        return EXIT_FAILED
    print(f"Tổng nếu chạy cả {len(queries.NAMES)} truy vấn: {client.format_bytes(total)}.")
    return 0
