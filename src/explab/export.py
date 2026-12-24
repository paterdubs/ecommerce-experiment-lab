"""Publish the aggregate tables that the web app reads.

`explab export` copies an allow list of tables and columns from `reports/results/`
into `data/published/`. Values are copied as text, so nothing is rounded and the
same input gives the same bytes. Nothing is written unless every check passes,
and the folder is replaced as a whole.

The app reads a table with `load_table(name)`; only pandas is needed.

Effect tables carry, on every row, what the reader must not lose: how the
difference may be read, whether the segment meets the causal criterion, its
lambda diagnosis and, for segment A, the range over the sensitivity scenarios.
"""

import csv
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from explab import config
from explab.export_tables import (
    DIAGNOSIS_COLUMNS,
    LICENSE_FILE,
    MANIFEST,
    RANGE_COLUMNS,
    README_FILE,
    SENSITIVITY_METRICS,
    SENSITIVITY_SOURCES,
    TABLES,
    ExportError,
    Table,
    column_type,
    license_text,
    published_columns,
    readme_text,
)

MAX_TOTAL_BYTES = 5_000_000
# The largest aggregate has a few thousand rows; anything far above is not an aggregate.
MAX_TABLE_ROWS = 10_000
# Balance limit of the causal criterion: the largest SMD between the arms.
MAX_SMD = 0.01
MAIN_SEGMENT = "A"
# Folders that another command owns (`explab ga4 extract`): kept, without a warning.
OWNED_ELSEWHERE = frozenset(("ga4",))

# Names that would point at a person, a session or a row of the raw files.
FORBIDDEN_COLUMNS = frozenset(
    ("rn", "row_number", "email", "ip", "ip_address", "id", "userid", "treatment", "exposure")
    + ("visit", "conversion")
    + tuple(f"f{index}" for index in range(12))
)
# Identifiers that describe an experiment, not a person.
ALLOWED_ID_COLUMNS = frozenset(("experiment_id", "variant_id", "metric_id"))
# Head counts, not identities. Exact names only: any other column that mentions a user is refused.
ALLOWED_COUNT_COLUMNS = frozenset(("n_users", "reference_n_users", "new_users_per_day"))
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
# Checks that repeat the headline effects without any of the warnings that go with them.
BARE_EFFECT_CODE = re.compile(r"^G-(ITT|CACE)-")

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130


# --- reading and annotating --------------------------------------------------------------

Row = dict[str, str]


def _read_source(results_dir: Path, name: str, required: Sequence[str]) -> list[Row]:
    path = results_dir / f"{name}.csv"
    if not path.is_file():
        raise ExportError(f"thiếu {path}; hãy chạy `explab analyze` trước")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        missing = [column for column in required if column not in (reader.fieldnames or ())]
        if missing:
            raise ExportError(f"{path.name} thiếu cột: {', '.join(missing)}")
        rows = list(reader)
    if not rows:
        raise ExportError(f"{path.name} không có dòng nào")
    if any(None in row or None in row.values() for row in rows):
        raise ExportError(f"{path.name} có dòng sai số cột")
    return rows


def _meets_criterion(smd: str, low: str, high: str) -> bool:
    if not (smd and low and high):
        return False
    return (
        float(smd) < MAX_SMD
        and float(low) <= 1 <= float(high)
        and not (float(low) <= 0 <= float(high))
    )


def _diagnoses(results_dir: Path) -> dict[str, Row]:
    balance = _read_source(results_dir, "a_balance", ("segment", "max_smd"))
    smd = {row["segment"]: row["max_smd"] for row in balance}
    result = {}
    required = ("segment", "lambda", "ci99_low", "ci99_high", "diagnosis")
    for row in _read_source(results_dir, "a_lambda", required):
        meets = _meets_criterion(smd.get(row["segment"], ""), row["ci99_low"], row["ci99_high"])
        values = (str(meets), row["lambda"], row["ci99_low"], row["ci99_high"], row["diagnosis"])
        result[row["segment"]] = dict(zip(DIAGNOSIS_COLUMNS, values, strict=True))
    return result


def _ranges(results_dir: Path) -> dict[str, Row]:
    """Lowest and highest value of each effect of segment A over every scenario, by outcome."""
    rows = []
    for name in SENSITIVITY_SOURCES:
        required = ("segment", "outcome", *SENSITIVITY_METRICS)
        rows += _read_source(results_dir, name, required)
    result = {}
    for outcome in sorted({row["outcome"] for row in rows}):
        part = [r for r in rows if r["segment"] == MAIN_SEGMENT and r["outcome"] == outcome]
        ranges = {}
        for metric in SENSITIVITY_METRICS:
            values = [row[metric] for row in part]
            ranges[f"{metric}_sensitivity_low"] = min(values, key=float, default="")
            ranges[f"{metric}_sensitivity_high"] = max(values, key=float, default="")
        result[outcome] = ranges
    return result


def collect(results_dir: Path, tables: Sequence[Table] = TABLES) -> dict[str, list[Row]]:
    """The rows of every published table, holding the allowed columns only."""
    annotated = any(table.annotations for table in tables)
    diagnoses = _diagnoses(results_dir) if annotated else {}
    ranges = _ranges(results_dir) if annotated else {}
    readings = {}
    if annotated:
        for row in _read_source(results_dir, "b_effects", ("segment", "outcome", "reading")):
            readings[row["segment"], row["outcome"]] = row["reading"]
    result = {}
    for table in tables:
        rows = []
        for source in _read_source(results_dir, table.name, table.columns):
            if table.name == "validation_checks" and BARE_EFFECT_CODE.match(source["code"]):
                continue
            # The results spell some missing numbers "nan"; publish them as empty cells.
            row = {c: "" if source[c] == "nan" else source[c] for c in table.columns}
            if table.annotations:
                segment, outcome = row["segment"], row["outcome"]
                if "reading" not in row:
                    row["reading"] = readings.get((segment, outcome), "")
                # A combined row such as "B+C+D+H" has no diagnosis of its own.
                blank = dict.fromkeys(DIAGNOSIS_COLUMNS, "")
                blank["segment_meets_causal_criterion"] = "False"
                row |= diagnoses.get(segment, blank)
                if table.annotations == "effect":
                    empty = dict.fromkeys(RANGE_COLUMNS, "")
                    row |= ranges.get(outcome, empty) if segment == MAIN_SEGMENT else empty
            rows.append(row)
        result[table.name] = rows
    return result


# --- safety checks -----------------------------------------------------------------------


def check_tables(tables: Sequence[Table], data: dict[str, list[Row]]) -> None:
    """Refuse identifiers, person-level tables and effects without their warnings."""
    for table in tables:
        rows = data[table.name]
        if len(rows) > MAX_TABLE_ROWS:
            raise ExportError(
                f"{table.name} có {len(rows)} dòng, quá {MAX_TABLE_ROWS}: giống dữ liệu mức "
                "người dùng"
            )
        for column in published_columns(table):
            name = column.strip().lower()
            is_id = name.endswith("_id") and name not in ALLOWED_ID_COLUMNS
            names_a_user = "user" in name and name not in ALLOWED_COUNT_COLUMNS
            if name in FORBIDDEN_COLUMNS or is_id or "email" in name or names_a_user:
                raise ExportError(f"{table.name} có cột định danh hoặc mức người dùng: {column}")
        for row in rows:
            if any(EMAIL.search(value) for value in row.values()):
                raise ExportError(f"{table.name} có giá trị giống địa chỉ email")
            if BARE_EFFECT_CODE.match(row.get("code", "")):
                raise ExportError(f"{table.name} có số hiệu quả không kèm cảnh báo: {row['code']}")
            if table.annotations and row.get("segment") == MAIN_SEGMENT:
                required = ["reading", *DIAGNOSIS_COLUMNS]
                if table.annotations == "effect":
                    required += RANGE_COLUMNS
                if not all(row.get(column) for column in required):
                    raise ExportError(
                        f"{table.name}: dòng đoạn A thiếu cảnh báo λ hoặc khoảng độ nhạy"
                    )


def _csv_bytes(columns: Sequence[str], rows: Sequence[Row]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _entry(file: str, content: bytes) -> dict:
    return {"file": file, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}


def render(tables: Sequence[Table], data: dict[str, list[Row]]) -> dict[str, bytes]:
    """Every file to publish, as bytes, keyed by file name."""
    files: dict[str, bytes] = {}
    listed = []
    for table in tables:
        columns = published_columns(table)
        content = _csv_bytes(columns, data[table.name])
        files[f"{table.name}.csv"] = content
        listed.append(
            {"name": table.name, "source": table.source, "rows": len(data[table.name])}
            | _entry(f"{table.name}.csv", content)
            | {"columns": [{"name": c, "type": column_type(table.name, c)} for c in columns]}
        )
    documents = []
    for name, text in ((LICENSE_FILE, license_text(tables)), (README_FILE, readme_text(tables))):
        files[name] = text.encode("utf-8")
        documents.append(_entry(name, files[name]))
    manifest = {"tables": listed, "documents": documents}
    files[MANIFEST] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return files


# --- writing -----------------------------------------------------------------------------


def _previous_files(published_dir: Path) -> set[str]:
    """Files that an earlier export wrote, according to its manifest."""
    path = published_dir / MANIFEST
    if not path.is_file():
        return set()
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        entries = manifest["tables"] + manifest["documents"]
        return {entry["file"] for entry in entries} | {MANIFEST}
    except (ValueError, KeyError, TypeError) as error:
        raise ExportError(f"{path} hỏng, hãy kiểm tra thư mục rồi xóa file này: {error}") from error


def publish(files: dict[str, bytes], published_dir: Path, staging_root: Path) -> list[str]:
    """Replace `published_dir` in one step; return warnings about files left in it.

    Files that no export wrote are carried over untouched and count towards the
    size limit. Files of an earlier export that are no longer produced are dropped.
    """
    previous = _previous_files(published_dir)
    present = sorted(published_dir.iterdir()) if published_dir.is_dir() else []
    foreign = [p for p in present if p.name not in files and p.name not in previous]
    stale = [p.name for p in present if p.name not in files and p.name in previous]
    total = sum(map(len, files.values()))
    for path in foreign:
        inside = path.rglob("*") if path.is_dir() else [path]
        total += sum(item.stat().st_size for item in inside if item.is_file())
    if total > MAX_TOTAL_BYTES:
        raise ExportError(f"tổng dung lượng {total} byte vượt giới hạn {MAX_TOTAL_BYTES} byte")

    staging_root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(dir=staging_root, prefix=".publish-"))
    try:
        new, old = temporary / "new", temporary / "old"
        new.mkdir()
        for name, content in files.items():
            (new / name).write_bytes(content)
        for path in foreign:
            copy = shutil.copytree if path.is_dir() else shutil.copy2
            copy(path, new / path.name)
        published_dir.parent.mkdir(parents=True, exist_ok=True)
        _swap(new, published_dir, old)
    finally:
        shutil.rmtree(temporary, ignore_errors=True)

    warnings = [
        f"giữ nguyên file lạ, không do lệnh này tạo: {path.name}"
        for path in foreign
        if not (path.name in OWNED_ELSEWHERE and path.is_dir())
    ]
    warnings += [f"đã bỏ file của lần xuất trước: {name}" for name in stale]
    return warnings


def _swap(new: Path, target: Path, old: Path) -> None:
    had_target = target.exists()
    if had_target:
        target.rename(old)
    try:
        new.rename(target)
    except BaseException:
        if had_target:
            old.rename(target)
        raise


def run(
    *,
    results_dir: Path | None = None,
    published_dir: Path | None = None,
    staging_root: Path | None = None,
    tables: Sequence[Table] = TABLES,
) -> int:
    """Export every table and return an exit code."""
    results_dir = results_dir or config.RESULTS_DIR
    published_dir = published_dir or config.PUBLISHED_DIR
    # Next to the target (same drive, so renaming works) and ignored by Git.
    staging_root = staging_root or published_dir.parent / "work"
    try:
        data = collect(results_dir, tables)
        check_tables(tables, data)
        files = render(tables, data)
        warnings = publish(files, published_dir, staging_root)
    except (ExportError, OSError, UnicodeError, ValueError, csv.Error) as error:
        print(f"Không xuất được dữ liệu: {error}", file=sys.stderr)
        return EXIT_FAILED
    except KeyboardInterrupt:
        print("Đã dừng khi đang xuất dữ liệu.", file=sys.stderr)
        return EXIT_INTERRUPTED
    for warning in warnings:
        print(f"Cảnh báo: {warning}", file=sys.stderr)
    size = sum(map(len, files.values()))
    print(f"Đã ghi {len(tables)} bảng ({size} byte) vào {published_dir}")
    return 0


def load_table(name: str, published_dir: Path | None = None):
    """Read one published table as a pandas DataFrame with the right column types.

    Empty cells are missing values. Identifiers stay text, so leading zeros survive.
    """
    import pandas as pd

    published_dir = published_dir or config.PUBLISHED_DIR
    manifest = json.loads((published_dir / MANIFEST).read_text(encoding="utf-8"))
    entry = next((item for item in manifest["tables"] if item["name"] == name), None)
    if entry is None:
        raise KeyError(f"không có bảng {name!r} trong {published_dir / MANIFEST}")
    kinds = {"str": "string", "int": "Int64", "float": "float64", "bool": "boolean"}
    return pd.read_csv(
        published_dir / entry["file"],
        encoding="utf-8",
        dtype={column["name"]: kinds[column["type"]] for column in entry["columns"]},
        keep_default_na=False,
        na_values=[""],
    )
