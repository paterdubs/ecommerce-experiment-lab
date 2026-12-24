"""Compare the working tables with the control numbers.

The control numbers were measured on the raw files independently of `build.py`.
Criteo counts are taken twice, from the person-level table and from the moments
table, and both must give the expected value. A failed number means the data or
the code is wrong; the expected values are not tuned to the output.
"""

import math
import shutil
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from explab import build, config

# Low enough that the exact distinct count spills instead of growing past 1 GB.
MEMORY_LIMIT = "500MB"
THREADS = 3

# Rows compared on each side of a cut that falls inside a block.
JUMP_WINDOW = 5_000
# With no change at the cut, the largest of 12 two-sample z statistics is very
# unlikely (under 1 in 100,000) to exceed this.
JUMP_MIN_Z = 5.0
# Relative tolerance between sums recomputed from rows and the stored moments.
MOMENT_TOLERANCE = 1e-9

EXIT_FAILED = 1


@dataclass(frozen=True)
class SegmentControl:
    label: str
    last_rn: int
    treatment: int
    control: int
    visit_t: int
    visit_c: int
    conversion_t: int
    conversion_c: int
    exposure: int


@dataclass(frozen=True)
class Controls:
    rows: int
    treatment: int
    control: int
    visit: int
    conversion: int
    exposure: int
    exposure_in_control: int
    conversion_without_visit: int
    distinct_rows: int
    blocks: int
    mid_block_cuts: int
    # Mean of f0 before and after the first cut inside a block, to one decimal.
    first_cut_f0: tuple[float, float]
    segments: tuple[SegmentControl, ...]
    asos_rows: int
    asos_experiments: int
    asos_pairs: int
    asos_bad_variance_rows: int


CONTROLS = Controls(
    rows=13_979_592,
    treatment=11_882_655,
    control=2_096_937,
    visit=656_929,
    conversion=40_774,
    exposure=428_212,
    exposure_in_control=0,
    conversion_without_visit=0,
    distinct_rows=12_720_047,
    blocks=13,
    mid_block_cuts=3,
    first_cut_f0=(21.7, 17.0),
    segments=tuple(
        SegmentControl(*values)
        for values in (
            ("A", 6_555_058, 5_571_799, 983_259, 139_410, 21_983, 26_522, 3_389, 146_766),
            ("B", 8_206_083, 1_403_372, 247_653, 88_248, 12_569, 2_050, 178, 39_108),
            ("C", 10_219_736, 1_711_605, 302_048, 146_916, 18_049, 3_574, 205, 127_234),
            ("D", 12_110_763, 1_607_373, 283_654, 138_283, 18_966, 2_545, 131, 70_903),
            ("E", 12_622_820, 435_249, 76_808, 371, 37, 26, 2, 1_152),
            ("F", 12_759_992, 116_597, 20_575, 21, 1, 1, 0, 432),
            ("G", 13_025_373, 225_574, 39_807, 29, 0, 9, 0, 98),
            ("H", 13_979_592, 811_086, 143_133, 63_546, 8_500, 1_984, 158, 42_519),
        )
    ),
    asos_rows=24_153,
    asos_experiments=78,
    asos_pairs=99,
    asos_bad_variance_rows=788,
)


@dataclass(frozen=True)
class Result:
    """One control number. `from_moments` is None when only the rows can tell."""

    name: str
    expected: object
    actual: object
    from_moments: object
    passed: bool


@dataclass(frozen=True)
class _Cell:
    n: int
    visit: int
    conversion: int
    both: int  # visit = 1 and conversion = 1


Cells = dict[tuple[str, int, int], _Cell]


def _exact(name: str, expected: object, actual: object) -> Result:
    return Result(name, expected, actual, None, actual == expected)


def _twice(name: str, expected: int, actual: int, from_moments: int) -> Result:
    return Result(name, expected, actual, from_moments, actual == expected == from_moments)


def _sum(
    cells: Cells,
    field: str,
    segment: str | None = None,
    arm: int | None = None,
    exposure: int | None = None,
) -> int:
    return sum(
        getattr(cell, field)
        for (label, t, e), cell in cells.items()
        if segment in (None, label) and arm in (None, t) and exposure in (None, e)
    )


def _totals(cells: Cells) -> dict[str, int]:
    return {
        "rows": _sum(cells, "n"),
        "treatment": _sum(cells, "n", arm=1),
        "control": _sum(cells, "n", arm=0),
        "visit": _sum(cells, "visit"),
        "conversion": _sum(cells, "conversion"),
        "exposure": _sum(cells, "n", exposure=1),
        "exposure_in_control": _sum(cells, "n", arm=0, exposure=1),
        "conversion_without_visit": _sum(cells, "conversion") - _sum(cells, "both"),
    }


def _segment_counts(cells: Cells, label: str) -> dict[str, int]:
    return {
        "treatment": _sum(cells, "n", label, arm=1),
        "control": _sum(cells, "n", label, arm=0),
        "visit_t": _sum(cells, "visit", label, arm=1),
        "visit_c": _sum(cells, "visit", label, arm=0),
        "conversion_t": _sum(cells, "conversion", label, arm=1),
        "conversion_c": _sum(cells, "conversion", label, arm=0),
        "exposure": _sum(cells, "n", label, exposure=1),
    }


_TOTAL_NAMES = {
    "rows": "Số dòng",
    "treatment": "Nhóm thử",
    "control": "Nhóm chứng",
    "visit": "visit = 1",
    "conversion": "conversion = 1",
    "exposure": "exposure = 1",
    "exposure_in_control": "exposure = 1 ở nhóm chứng",
    "conversion_without_visit": "conversion = 1 nhưng visit = 0",
}
_SEGMENT_NAMES = {
    "treatment": "thử",
    "control": "chứng",
    "visit_t": "visit thử",
    "visit_c": "visit chứng",
    "conversion_t": "chuyển đổi thử",
    "conversion_c": "chuyển đổi chứng",
    "exposure": "đã thấy",
}


def _scan_order(path: Path) -> tuple[bool, list[int]]:
    """Read `rn` and `treatment` in stored order.

    Return whether `rn` runs 1, 2, 3... and the last row position of every block.
    """
    in_order = True
    ends: list[int] = []
    previous = None
    position = 0
    for batch in pq.ParquetFile(path).iter_batches(columns=["rn", "treatment"]):
        rn = batch.column("rn").to_numpy()
        arm = batch.column("treatment").to_numpy()
        in_order &= bool(np.array_equal(rn, np.arange(position + 1, position + len(rn) + 1)))
        if previous is not None and len(arm) and arm[0] != previous:
            ends.append(position)
        ends.extend((np.flatnonzero(np.diff(arm)) + position + 1).tolist())
        previous = arm[-1] if len(arm) else previous
        position += len(rn)
    if position:
        ends.append(position)
    return in_order, ends


def _recomputed_cells(connection: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Per cell: key, count, then every sum and cross-product, from the rows."""
    names = build.MOMENT_COLUMNS
    terms = [f"sum({name}::double)" for name in names]
    terms += [f"sum({a}::double * {b}::double)" for i, a in enumerate(names) for b in names[i:]]
    query = f"""
        select segment, treatment, exposure, count(*), {", ".join(terms)}
        from criteo
        group by segment, treatment, exposure
        order by segment, treatment, exposure
    """
    return connection.execute(query).fetchall()


def _cells_from_rows(rows: list[tuple]) -> Cells:
    names = build.MOMENT_COLUMNS
    width = len(names)
    upper = [(i, j) for i in range(width) for j in range(i, width)]
    visit, conversion = names.index("visit"), names.index("conversion")
    both = upper.index((visit, conversion))
    return {
        (row[0], row[1], row[2]): _Cell(
            row[3],
            round(row[4 + visit]),
            round(row[4 + conversion]),
            round(row[4 + width + both]),
        )
        for row in rows
    }


def _cells_from_moments(moments: dict) -> Cells:
    cells = {}
    for key, value in moments.items():
        visit, conversion = (value.columns.index(name) for name in ("visit", "conversion"))
        cells[key] = _Cell(
            value.n,
            round(float(value.total[visit])),
            round(float(value.total[conversion])),
            round(float(value.cross[visit, conversion])),
        )
    return cells


def _moment_gap(rows: list[tuple], moments: dict) -> float:
    """Largest difference between recomputed and stored sums, relative to their scale.

    The scale of sum(x*y) is sqrt(sum(x*x) * sum(y*y)), which bounds it and does
    not vanish when positive and negative terms cancel.
    """
    if {(row[0], row[1], row[2]) for row in rows} != set(moments):
        return math.inf
    width = len(build.MOMENT_COLUMNS)
    upper = np.triu_indices(width)
    worst = 0.0
    for row in rows:
        stored = moments[row[0], row[1], row[2]]
        if stored.n != row[3]:
            return math.inf
        norm = np.sqrt(np.diag(stored.cross))
        scale = np.concatenate((norm * math.sqrt(stored.n), np.outer(norm, norm)[upper]))
        expected = np.concatenate((stored.total, stored.cross[upper]))
        gap = np.abs(np.array(row[4:], dtype=np.float64) - expected)
        relative = np.divide(gap, scale, out=np.where(gap == 0, 0.0, np.inf), where=scale > 0)
        worst = max(worst, float(relative.max()))
    return worst


def _window(connection: duckdb.DuckDBPyConnection, first: int, last: int) -> np.ndarray:
    """Count, then the mean and sample variance of every feature, for rows first..last."""
    terms = [f"avg({name}), var_samp({name})" for name in build.FEATURES]
    query = f"select count(*), {', '.join(terms)} from criteo where rn between ? and ?"
    [row] = connection.execute(query, [first, last]).fetchall()
    return np.array([0.0 if value is None else value for value in row], dtype=np.float64)


def _largest_z(before: np.ndarray, after: np.ndarray) -> float:
    difference = np.abs(before[1::2] - after[1::2])
    error = np.sqrt(before[2::2] / before[0] + after[2::2] / after[0])
    z = np.divide(difference, error, out=np.where(difference == 0, 0.0, np.inf), where=error > 0)
    return float(z.max())


def _jump_results(
    connection: duckdb.DuckDBPyConnection,
    cuts: Iterable[int],
    block_ends: list[int],
    controls: Controls,
) -> list[Result]:
    """Second piece of evidence: the features change abruptly at cuts inside a block."""
    ends = [0, *block_ends]
    inside = [cut for cut in cuts if cut not in ends]
    results = [_exact("Điểm cắt nằm giữa khối", controls.mid_block_cuts, len(inside))]
    for number, cut in enumerate(inside):
        start = max(end for end in ends if end < cut)
        stop = min(end for end in ends if end > cut)
        before = _window(connection, max(start + 1, cut - JUMP_WINDOW + 1), cut)
        after = _window(connection, cut + 1, min(stop, cut + JUMP_WINDOW))
        z = _largest_z(before, after)
        results.append(
            Result(
                f"Đặc trưng đổi sau dòng {cut} (|z| lớn nhất)",
                f"> {JUMP_MIN_Z:g}",
                f"{z:.1f}",
                None,
                z > JUMP_MIN_Z,
            )
        )
        if number == 0:
            for side, window, expected in zip(
                ("trước", "sau"), (before, after), controls.first_cut_f0, strict=True
            ):
                name = f"Trung bình f0 {side} dòng {cut}"
                results.append(_exact(name, expected, round(float(window[1]), 1)))
    return results


def _criteo_results(
    connection: duckdb.DuckDBPyConnection,
    table_path: Path,
    moments_path: Path,
    controls: Controls,
) -> list[Result]:
    connection.read_parquet(str(table_path)).create_view("criteo")
    in_order, block_ends = _scan_order(table_path)
    moments = build.read_moments(moments_path)
    recomputed = _recomputed_cells(connection)
    cells, stored = _cells_from_rows(recomputed), _cells_from_moments(moments)

    totals, stored_totals = _totals(cells), _totals(stored)
    results = [
        _twice(name, getattr(controls, key), totals[key], stored_totals[key])
        for key, name in _TOTAL_NAMES.items()
    ]
    columns = ", ".join(build.CSV_COLUMNS)
    [(distinct,)] = connection.execute(
        f"select count(*) from (select distinct {columns} from criteo)"
    ).fetchall()
    results.append(_exact("Dòng khác nhau", controls.distinct_rows, distinct))
    results.append(_exact("rn chạy 1, 2, 3... theo thứ tự lưu", True, in_order))
    results.append(_exact("Số khối liên tiếp theo treatment", controls.blocks, len(block_ends)))

    ranges = {
        label: (first, last, count)
        for label, first, last, count in connection.execute(
            "select segment, min(rn), max(rn), count(*) from criteo group by segment"
        ).fetchall()
    }
    expected_labels = [segment.label for segment in controls.segments]
    results.append(_exact("Tên các đoạn", "".join(expected_labels), "".join(sorted(ranges))))
    previous_last = 0
    for segment in controls.segments:
        label = segment.label
        first, last, count = ranges.get(label, (None, None, 0))
        results.append(_exact(f"Đoạn {label}: dòng cuối", segment.last_rn, last))
        contiguous = first == previous_last + 1 and count == last - first + 1
        results.append(_exact(f"Đoạn {label}: liền mạch", True, contiguous))
        previous_last = segment.last_rn
        counts, stored_counts = _segment_counts(cells, label), _segment_counts(stored, label)
        results.extend(
            _twice(
                f"Đoạn {label}: {name}",
                getattr(segment, key),
                counts[key],
                stored_counts[key],
            )
            for key, name in _SEGMENT_NAMES.items()
        )

    gap = _moment_gap(recomputed, moments)
    results.append(
        Result(
            "Tổng và tích chéo: lệch tương đối lớn nhất",
            f"<= {MOMENT_TOLERANCE:g}",
            f"{gap:.1e}",
            None,
            gap <= MOMENT_TOLERANCE,
        )
    )
    cuts = sorted(last for _, last, _ in ranges.values())[:-1]
    results.extend(_jump_results(connection, cuts, block_ends, controls))
    return results


def _asos_results(
    connection: duckdb.DuckDBPyConnection, path: Path, controls: Controls
) -> list[Result]:
    connection.read_parquet(str(path)).create_view("asos")
    [(rows, experiments, pairs, bad)] = connection.execute(
        """
        select
            count(*),
            count(distinct experiment_id),
            count(distinct (experiment_id, variant_id)),
            count(*) filter (
                where variance_c is null or variance_t is null
                    or variance_c = 0 or variance_t = 0
            )
        from asos
        """
    ).fetchall()
    return [
        _exact("ASOS: số dòng", controls.asos_rows, rows),
        _exact("ASOS: số thí nghiệm", controls.asos_experiments, experiments),
        _exact("ASOS: số cặp so sánh", controls.asos_pairs, pairs),
        _exact("ASOS: dòng phương sai trống hoặc 0", controls.asos_bad_variance_rows, bad),
    ]


def evaluate(work_dir: Path, controls: Controls = CONTROLS) -> list[Result]:
    """Measure every control number on the tables in `work_dir`."""
    temporary = Path(tempfile.mkdtemp(dir=work_dir, prefix=".check-"))
    try:
        settings = {
            "memory_limit": MEMORY_LIMIT,
            "threads": THREADS,
            "temp_directory": str(temporary),
            # Row order never matters to these queries, and keeping it costs memory.
            "preserve_insertion_order": False,
        }
        with duckdb.connect(config=settings) as connection:
            return _criteo_results(
                connection,
                work_dir / build.CRITEO_TABLE,
                work_dir / build.MOMENTS_TABLE,
                controls,
            ) + _asos_results(connection, work_dir / build.ASOS_TABLE, controls)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def format_results(results: list[Result]) -> str:
    header = ("Số kiểm soát", "Mong đợi", "Thực tế", "Từ moments", "Đạt")
    lines = [header]
    for result in results:
        moments = "" if result.from_moments is None else str(result.from_moments)
        verdict = "đạt" if result.passed else "LỆCH"
        lines.append((result.name, str(result.expected), str(result.actual), moments, verdict))
    widths = [max(len(line[column]) for line in lines) for column in range(len(header))]
    return "\n".join(
        "  ".join(value.ljust(width) for value, width in zip(line, widths, strict=True)).rstrip()
        for line in lines
    )


def run(*, work_dir: Path | None = None, controls: Controls = CONTROLS) -> int:
    """Print the comparison table and return 0 only if every number matches."""
    work_dir = work_dir or config.work_dir()
    tables = (build.CRITEO_TABLE, build.MOMENTS_TABLE, build.ASOS_TABLE)
    missing = [name for name in tables if not (work_dir / name).is_file()]
    if missing:
        print(
            f"Thiếu {', '.join(missing)} trong {work_dir}. Hãy chạy `explab build` trước.",
            file=sys.stderr,
        )
        return EXIT_FAILED
    try:
        results = evaluate(work_dir, controls)
    except (duckdb.Error, pa.ArrowException, OSError, KeyError, ValueError) as error:
        first_line = str(error).splitlines()[0] if str(error) else type(error).__name__
        print(f"Không kiểm tra được dữ liệu trong {work_dir}: {first_line}", file=sys.stderr)
        return EXIT_FAILED
    print(format_results(results))
    failed = sum(not result.passed for result in results)
    if failed:
        print(f"{failed} trên {len(results)} số kiểm soát bị lệch.", file=sys.stderr)
        return EXIT_FAILED
    print(f"Đạt cả {len(results)} số kiểm soát.")
    return 0
