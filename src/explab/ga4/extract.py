"""`explab ga4 extract`: aggregate funnel tables, saved as Parquet for offline use.

Four tables are written to `data/published/ga4/`, with a manifest. Only counts leave
BigQuery: every column is on an allow list and every text value is screened for
anything shaped like an identifier. Nothing is written unless the tables add up to the
control numbers of `explab ga4 check` and agree with each other, and the folder is
replaced as a whole. The same data gives the same Parquet bytes.

Later steps read a table with `load(name)`; it needs pandas and pyarrow, no network.
"""

import hashlib
import json
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from explab import config
from explab.export import _swap
from explab.ga4 import check, client, queries

MANIFEST = "manifest.json"
MAX_TOTAL_BYTES = 5_000_000
EXIT_FAILED = 1
EXIT_INTERRUPTED = 130

PERIODS = ("full", "main")
DIMENSIONS = ("all", "device", "channel")
# `step_from` is text because the open funnel starts from every session.
ALL_SESSIONS = "all_sessions"
CLOSED_PAIRS = (("1", 2), ("2", 3), ("3", 4), ("4", 5), ("1", 5))
ENTRY_STEPS = (1, 2, 3, 4)

# The allow list. A column that is not here stops the extraction.
TABLES: dict[str, tuple[tuple[str, type], ...]] = {
    "funnel": (
        ("session_date", str),
        ("device_category", str),
        ("traffic_source_channel", str),
        ("step_number", int),
        ("step_name", str),
        ("sessions_closed", int),
        ("sessions_open", int),
        ("n", int),
    ),
    "user_ratio": (
        ("period", str),
        ("sessions", int),
        ("converting_sessions", int),
        ("users", int),
    ),
    "step_user_ratio": (
        ("period", str),
        ("dimension", str),
        ("value", str),
        ("step_from", str),
        ("step_to", int),
        ("funnel", str),
        ("sessions_from", int),
        ("sessions_to", int),
        ("users", int),
    ),
    "daily_users": (
        ("session_date", str),
        ("step_number", int),
        ("step_name", str),
        ("sessions", int),
        ("users", int),
        ("new_users", int),
        ("new_users_purchasing_14d", int),
        ("follow_up_complete", bool),
    ),
}
# The queries behind the tables; `user_ratio` is only used to check the full period.
SQL_NAMES = ("funnel", "user_ratio", "step_user_ratio", "daily_users")

ALLOWED_VALUES = {
    "period": PERIODS,
    "dimension": DIMENSIONS,
    "funnel": ("closed", "open"),
    "step_from": ("1", "2", "3", "4", ALL_SESSIONS),
    "step_name": check.STEPS,
}
# A `user_pseudo_id` or a session ID is a long run of digits; an e-mail address has "@".
IDENTIFIER = re.compile(r"\d{6,}|@")
MAX_TEXT_LENGTH = 100

LICENSE_NOTE = "trang chính thức không ghi giấy phép dữ liệu; chỉ có số tổng hợp"

Rows = list[dict[str, Any]]


class ExtractError(Exception):
    """A reason, in Vietnamese, why nothing was written or read."""


# --- safety ------------------------------------------------------------------------------


def _is_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y%m%d")
    except ValueError:
        return False
    return len(value) == 8


def check_rows(name: str, rows: Sequence[Mapping[str, Any]]) -> None:
    """Refuse an empty table, an unknown column, a wrong type or a suspicious text."""
    if not rows:
        raise ExtractError(f"bảng {name} không có dòng nào")
    columns = dict(TABLES[name])
    for row in rows:
        if set(row) != set(columns):
            raise ExtractError(f"bảng {name} có cột ngoài danh sách cho phép: {sorted(row)}")
        for column, kind in columns.items():
            value = row[column]
            # `type`, not `isinstance`: True must not pass as a count.
            if type(value) is not kind or (kind is int and value < 0):
                raise ExtractError(f"bảng {name}, cột {column}: giá trị sai kiểu")
            if kind is str:
                _check_text(name, column, value)


def _check_text(name: str, column: str, value: str) -> None:
    # The value itself is never printed: it could be the identifier we are blocking.
    if column == "session_date":
        ok = _is_date(value)
    elif column in ALLOWED_VALUES:
        ok = value in ALLOWED_VALUES[column]
    else:
        ok = len(value) <= MAX_TEXT_LENGTH and not IDENTIFIER.search(value)
    if not ok:
        raise ExtractError(f"bảng {name}, cột {column}: giá trị lạ hoặc giống mã định danh")


# --- reconciliation ----------------------------------------------------------------------


def _expect(problems: list[str], condition: bool, message: str) -> None:
    if not condition and message not in problems:
        problems.append(message)


def _in_periods(session_date: str) -> tuple[str, ...]:
    return PERIODS if queries.MAIN_START <= session_date <= queries.MAIN_END else ("full",)


def _funnel_totals(rows: Rows, problems: list[str]) -> dict[tuple[str, str, str], dict]:
    """Totals by (period, dimension, value), after checking every cell of the funnel."""
    cells: dict[tuple[str, str, str], dict[int, dict]] = defaultdict(dict)
    for row in rows:
        key = (row["session_date"], row["device_category"], row["traffic_source_channel"])
        step = row["step_number"]
        _expect(problems, step not in cells[key], "funnel: trùng dòng")
        named = 1 <= step <= 5 and row["step_name"] == check.STEPS[step - 1]
        _expect(problems, named, "funnel: sai tên bước")
        cells[key][step] = row

    totals: dict[tuple[str, str, str], dict] = {}
    for (day, device, channel), steps in cells.items():
        if sorted(steps) != [1, 2, 3, 4, 5]:
            _expect(problems, False, "funnel: ô thiếu bước")
            continue
        closed = [steps[k]["sessions_closed"] for k in range(1, 6)]
        opened = [steps[k]["sessions_open"] for k in range(1, 6)]
        sessions = steps[1]["n"]
        _expect(problems, len({s["n"] for s in steps.values()}) == 1, "funnel: n không nhất quán")
        _expect(problems, closed == sorted(closed, reverse=True), "funnel: phễu đóng tăng")
        _expect(
            problems,
            all(c <= o <= sessions for c, o in zip(closed, opened, strict=True)),
            "funnel: phễu đóng lớn hơn phễu mở hoặc lớn hơn số phiên",
        )
        groups = (("all", "all"), ("device", device), ("channel", channel))
        for period in _in_periods(day):
            for dimension, value in groups:
                total = totals.setdefault(
                    (period, dimension, value),
                    {"sessions": 0, "closed": [0] * 5, "open": [0] * 5},
                )
                total["sessions"] += sessions
                total["closed"] = [a + b for a, b in zip(total["closed"], closed, strict=True)]
                total["open"] = [a + b for a, b in zip(total["open"], opened, strict=True)]
    return totals


def _check_controls(
    tables: Mapping[str, Rows],
    totals: Mapping,
    controls: Mapping[check.Key, check.Value],
    problems: list[str],
) -> None:
    full = totals[("full", "all", "all")]
    actual = {
        ("sessions", ""): full["sessions"],
        ("days", ""): len({r["session_date"] for r in tables["funnel"]}),
        ("users", ""): sum(r["users"] for r in tables["user_ratio"] if r["period"] == "full"),
    }
    for metric, numbers in (("closed_funnel", full["closed"]), ("open_funnel", full["open"])):
        actual |= {(metric, step): n for step, n in zip(check.STEPS, numbers, strict=True)}
    for key, number in actual.items():
        name = f"{key[0]} {key[1]}".rstrip()
        _expect(problems, number == controls[key][0], f"lệch số kiểm soát: {name}")


def _check_user_ratio(
    rows: Rows, full_check: Sequence[Mapping], totals: Mapping, problems: list[str]
) -> None:
    users = {}
    for period in PERIODS:
        part = [r for r in rows if r["period"] == period]
        total = totals[(period, "all", "all")]
        _expect(
            problems,
            all(1 <= r["sessions"] >= r["converting_sessions"] for r in part),
            "user_ratio: số phiên không hợp lệ",
        )
        _expect(
            problems,
            sum(r["sessions"] * r["users"] for r in part) == total["sessions"],
            f"user_ratio {period}: không bằng số phiên",
        )
        _expect(
            problems,
            sum(r["converting_sessions"] * r["users"] for r in part) == total["open"][4],
            f"user_ratio {period}: không bằng số phiên có mua",
        )
        users[period] = sum(r["users"] for r in part)
    _expect(problems, users["main"] <= users["full"], "user_ratio: kỳ chính nhiều người hơn cả kỳ")

    def keyed(source: Sequence[Mapping]) -> dict:
        return {(r["sessions"], r["converting_sessions"]): r["users"] for r in source}

    full = [r for r in rows if r["period"] == "full"]
    _expect(problems, keyed(full) == keyed(full_check), "user_ratio full: lệch user_ratio.sql")


def _check_step_user_ratio(rows: Rows, totals: Mapping, problems: list[str]) -> None:
    sums: dict[tuple, list[int]] = {}
    pairs_of = {
        "closed": CLOSED_PAIRS,
        "open": tuple((ALL_SESSIONS, step) for step in range(1, 6)),
    }
    for row in rows:
        pair_of_row = (row["step_from"], row["step_to"])
        valid = (
            1 <= row["sessions_from"] >= row["sessions_to"]
            and pair_of_row in pairs_of[row["funnel"]]
        )
        _expect(problems, valid, "step_user_ratio: dòng không hợp lệ")
        key = (row["period"], row["dimension"], row["value"], row["funnel"], *pair_of_row)
        pair = sums.setdefault(key, [0, 0])
        pair[0] += row["sessions_from"] * row["users"]
        pair[1] += row["sessions_to"] * row["users"]
    closed, opened = {}, {}
    for group, total in totals.items():
        for start, end in CLOSED_PAIRS:
            reached = total["closed"][int(start) - 1]
            if reached > 0:
                closed[(*group, "closed", start, end)] = [reached, total["closed"][end - 1]]
        for step, events in enumerate(total["open"], start=1):
            opened[(*group, "open", ALL_SESSIONS, step)] = [total["sessions"], events]
    for funnel, expected, name in (("closed", closed, "đóng"), ("open", opened, "mở")):
        found = {key: value for key, value in sums.items() if key[3] == funnel}
        _expect(problems, found == expected, f"step_user_ratio: không cộng ra đúng phễu {name}")


def _check_daily_users(tables: Mapping[str, Rows], problems: list[str]) -> None:
    closed: dict[tuple[str, int], int] = defaultdict(int)
    for row in tables["funnel"]:
        if "main" in _in_periods(row["session_date"]) and row["step_number"] in ENTRY_STEPS:
            closed[(row["session_date"], row["step_number"])] += row["sessions_closed"]
    daily = tables["daily_users"]
    _expect(
        problems,
        {(r["session_date"], r["step_number"]): r["sessions"] for r in daily}
        == {key: n for key, n in closed.items() if n > 0}
        and len(daily) == len({(r["session_date"], r["step_number"]) for r in daily}),
        "daily_users: số phiên lệch phễu đóng",
    )
    _expect(
        problems,
        all(
            r["new_users_purchasing_14d"] <= r["new_users"] <= r["users"] <= r["sessions"]
            and r["step_name"] == check.STEPS[r["step_number"] - 1]
            for r in daily
        ),
        "daily_users: số người không nhất quán",
    )
    for step in ENTRY_STEPS:
        people = sum(
            r["users"]
            for r in tables["step_user_ratio"]
            if (r["period"], r["dimension"], r["funnel"], r["step_from"], r["step_to"])
            == ("main", "all", "closed", str(step), step + 1)
        )
        _expect(
            problems,
            sum(r["new_users"] for r in daily if r["step_number"] == step) == people,
            f"daily_users: cộng người mới ở bước {step} lệch step_user_ratio",
        )


def reconcile(
    tables: Mapping[str, Rows],
    full_user_ratio: Sequence[Mapping],
    controls: Mapping[check.Key, check.Value],
) -> list[str]:
    """Every way the tables disagree with the control numbers or with each other."""
    problems: list[str] = []
    totals = _funnel_totals(tables["funnel"], problems)
    if any((period, "all", "all") not in totals for period in PERIODS):
        return [*problems, "funnel: một kỳ không có phiên nào"]
    _check_controls(tables, totals, controls, problems)
    _check_user_ratio(tables["user_ratio"], full_user_ratio, totals, problems)
    _check_step_user_ratio(tables["step_user_ratio"], totals, problems)
    _check_daily_users(tables, problems)
    return problems


# --- building and writing ----------------------------------------------------------------


def shape(results: Mapping[str, Sequence[Mapping]]) -> dict[str, Rows]:
    """Turn query results into the published tables, sorted so that bytes are stable."""
    funnel = [dict(row) for row in results["funnel"]]
    for row in funnel:
        if "first_acquisition_channel" in row:
            # The field is not stable per person, so it is not called "acquisition".
            row["traffic_source_channel"] = row.pop("first_acquisition_channel")
    steps, ratio = [], []
    for row in results["step_user_ratio"]:
        if row.get("funnel") == "any_purchase":
            ratio.append(
                {
                    "period": row["period"],
                    "sessions": row["sessions_from"],
                    "converting_sessions": row["sessions_to"],
                    "users": row["users"],
                }
            )
        else:
            steps.append(dict(row))
    tables = {
        "funnel": funnel,
        "user_ratio": ratio,
        "step_user_ratio": steps,
        "daily_users": [dict(row) for row in results["daily_users"]],
    }
    for name, rows in tables.items():
        check_rows(name, rows)
        columns = [column for column, _ in TABLES[name]]
        rows.sort(key=lambda row, order=columns: tuple(row[c] for c in order))
    return tables


def _parquet_bytes(name: str, rows: Rows) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    kinds = {str: pa.string(), int: pa.int64(), bool: pa.bool_()}
    table = pa.table(
        {
            column: pa.array([row[column] for row in rows], type=kinds[kind])
            for column, kind in TABLES[name]
        }
    )
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink, compression="zstd")
    return sink.getvalue().to_pybytes()


def sql_sha256(name: str) -> str:
    """Hash of a query file with LF line endings, so that a checkout does not change it."""
    text = queries.read_sql(name).replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render(tables: Mapping[str, Rows], extracted_on: date) -> dict[str, bytes]:
    files = {f"{name}.parquet": _parquet_bytes(name, tables[name]) for name in TABLES}
    manifest = {
        "extracted_on": extracted_on.isoformat(),
        "source": queries.SOURCE_TABLE,
        "license_note": LICENSE_NOTE,
        "table_suffix_range": [queries.START_SUFFIX, queries.END_SUFFIX],
        "periods": {
            "full": [queries.START_SUFFIX, queries.END_SUFFIX],
            "main": [queries.MAIN_START, queries.MAIN_END],
        },
        "sql_sha256": {f"{name}.sql": sql_sha256(name) for name in SQL_NAMES},
        "tables": [
            {
                "name": name,
                "file": f"{name}.parquet",
                "rows": len(tables[name]),
                "bytes": len(files[f"{name}.parquet"]),
                "sha256": hashlib.sha256(files[f"{name}.parquet"]).hexdigest(),
                "columns": [column for column, _ in TABLES[name]],
            }
            for name in TABLES
        ],
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    files[MANIFEST] = text.encode("utf-8")
    total = sum(map(len, files.values()))
    if total >= MAX_TOTAL_BYTES:
        raise ExtractError(f"tổng dung lượng {total} byte vượt giới hạn {MAX_TOTAL_BYTES} byte")
    return files


def _previous_manifest(directory: Path) -> dict | None:
    try:
        return json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(files: Mapping[str, bytes], directory: Path) -> None:
    """Replace `directory` as a whole; a failure leaves the old one as it was."""
    # data/work is ignored by Git and on the same drive, so renaming works.
    staging_root = directory.parent.parent / "work"
    staging_root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(dir=staging_root, prefix=".ga4-extract-"))
    try:
        new, old = temporary / "new", temporary / "old"
        new.mkdir()
        for name, content in files.items():
            (new / name).write_bytes(content)
        directory.parent.mkdir(parents=True, exist_ok=True)
        _swap(new, directory, old)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def data_dir() -> Path:
    return config.PUBLISHED_DIR / "ga4"


def _unchanged(previous: dict | None, files: Mapping[str, bytes]) -> bool:
    if previous is None:
        return False
    current = json.loads(files[MANIFEST])
    return all(previous.get(key) == current[key] for key in ("sql_sha256", "tables"))


def _extract(
    connection: client.BigQuery,
    directory: Path,
    controls: Mapping[check.Key, check.Value],
    today: date,
) -> int:
    results, billed = {}, 0
    for name in SQL_NAMES:
        result = connection.run_query(queries.read_sql(name), params=queries.params_for(name))
        results[name] = result.rows or ()
        billed += result.billed_bytes or 0
    print(f"Tổng dung lượng đã tính phí: {client.format_bytes(billed)}.")

    tables = shape(results)
    problems = reconcile(tables, results["user_ratio"], controls)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        print("Không ghi dữ liệu vì số không khớp.", file=sys.stderr)
        return EXIT_FAILED

    files = render(tables, today)
    previous = _previous_manifest(directory)
    _write(files, directory)
    if _unchanged(previous, files):
        print(f"Số không đổi so với lần trích ngày {previous.get('extracted_on')}.")
    size = sum(map(len, files.values()))
    print(f"Đã ghi {len(TABLES)} bảng ({size} byte) vào {directory}")
    return 0


def run(
    *,
    connection: client.BigQuery | None = None,
    directory: Path | None = None,
    controls: Mapping[check.Key, check.Value] = check.CONTROLS,
    today: date | None = None,
) -> int:
    """Query, check and write; return an exit code."""
    try:
        connection = connection or client.connect()
        return _extract(connection, directory or data_dir(), controls, today or date.today())
    except (client.BigQueryError, ExtractError, OSError) as error:
        print(f"Không trích được dữ liệu: {error}", file=sys.stderr)
        return EXIT_FAILED
    except KeyboardInterrupt:
        print("Đã dừng khi đang trích dữ liệu.", file=sys.stderr)
        return EXIT_INTERRUPTED


# --- reading (offline) -------------------------------------------------------------------


def load(name: str, directory: Path | None = None):
    """Read one extracted table as a pandas DataFrame. No network, no Google library."""
    import pandas as pd

    if name not in TABLES:
        raise KeyError(f"không có bảng GA4 {name!r}")
    path = (directory or data_dir()) / f"{name}.parquet"
    if not path.is_file():
        raise ExtractError(f"thiếu {path}; hãy chạy `explab ga4 extract`")
    return pd.read_parquet(path, engine="pyarrow")
