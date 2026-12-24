"""Build the working tables from the raw files.

Outputs, all written to the working directory:

- `criteo.parquet`: one row per person, in the order of the source file, with its
  line number `rn` and the recovered `segment`;
- `criteo_moments.parquet`: one row per segment x treatment x exposure cell with the
  count, sums and cross-products of the features and outcomes;
- `asos.parquet`: the ASOS rows with proper types.

The order of the Criteo file carries information, so the file is read as one
sequential stream and `rn` is the running position in that stream.

The output does not depend on the number of threads or on where the CSV reader
happens to cut its batches: rows are regrouped into chunks of a fixed size, and
all floating-point sums are accumulated in file order by NumPy ufuncs (not BLAS).

Segments
--------
The file is a sequence of blocks that hold one arm only. Every experiment in the
data was resampled to 85% treatment, and a segment is taken to be exactly one
treatment run followed or preceded by one control run. Walking from the start of
the file, a segment takes what is left of the current block and then, from the
next block, as many people as the 17:3 ratio asks for. This is an inference from
the data, not something the publisher states.
"""

import os
import shutil
import sys
import tempfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from string import ascii_uppercase

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from explab import config
from explab.stats.moments import Moments

FEATURES = tuple(f"f{index}" for index in range(12))
FLAGS = ("treatment", "conversion", "visit", "exposure")
CSV_COLUMNS = FEATURES + FLAGS
OUTCOMES = ("visit", "conversion")
MOMENT_COLUMNS = FEATURES + OUTCOMES

CRITEO_TABLE = "criteo.parquet"
MOMENTS_TABLE = "criteo_moments.parquet"
ASOS_TABLE = "asos.parquet"

# 85% treatment is 17 people in the treatment arm for every 3 in the control arm.
TREATMENT_PARTS = 17
CONTROL_PARTS = 3
# A block that misses the required size by no more than this is taken whole.
# Runs that are whole blocks miss 85/15 by under one person, which is a few
# people on the treatment side (1 / 0.15 is about 7).
SNAP_ROWS = 10

# Rows per Parquet row group, and per step of the moment sums.
CHUNK_ROWS = 500_000
CSV_BLOCK_BYTES = 8 << 20

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130


class BuildError(Exception):
    """The raw data cannot be turned into the working tables."""


@dataclass(frozen=True)
class Segment:
    """A contiguous range of rows, both ends included, numbered from 1."""

    label: str
    first_rn: int
    last_rn: int


def split_segments(
    blocks: Sequence[tuple[int, int]], *, snap_rows: int = SNAP_ROWS
) -> list[Segment]:
    """Cut a file, given as `(treatment, length)` blocks in order, into segments.

    Raise `BuildError` if the blocks cannot be split by the rule described in the
    module docstring.
    """
    _validate_blocks(blocks)
    segments: list[Segment] = []
    last_rn = 0
    index = 0
    used = 0  # rows of block `index` that already belong to the previous segment
    while index < len(blocks):
        arm, length = blocks[index]
        remaining = length - used
        if index + 1 == len(blocks):
            raise BuildError(f"còn {remaining} dòng cuối file chỉ có một nhóm, không chia được")
        parts, other = (
            (TREATMENT_PARTS, CONTROL_PARTS) if arm == 1 else (CONTROL_PARTS, TREATMENT_PARTS)
        )
        # Nearest integer to remaining * other / parts, without floating point.
        needed = (2 * remaining * other + parts) // (2 * parts)
        available = blocks[index + 1][1]
        if abs(available - needed) <= snap_rows:
            taken, index, used = available, index + 2, 0
        elif available > needed > 0:
            taken, index, used = needed, index + 1, needed
        else:
            raise BuildError(
                f"đoạn bắt đầu ở dòng {last_rn + 1} cần {needed} người của nhóm còn lại "
                f"nhưng khối kế tiếp chỉ có {available}"
            )
        if len(segments) == len(ascii_uppercase):
            raise BuildError("số đoạn vượt quá số chữ cái dùng để đặt tên")
        label = ascii_uppercase[len(segments)]
        segments.append(Segment(label, last_rn + 1, last_rn + remaining + taken))
        last_rn += remaining + taken
    return segments


def _validate_blocks(blocks: Sequence[tuple[int, int]]) -> None:
    if not blocks:
        raise BuildError("file không có dòng dữ liệu nào")
    previous = None
    for arm, length in blocks:
        if arm not in (0, 1) or length <= 0 or arm == previous:
            raise BuildError("danh sách khối không hợp lệ: nhóm phải là 0/1 và đổi xen kẽ")
        previous = arm


def _open_criteo(path: Path, columns: Sequence[str] | None = None) -> pacsv.CSVStreamingReader:
    types = {name: pa.float64() for name in FEATURES} | {name: pa.int8() for name in FLAGS}
    return pacsv.open_csv(
        path,
        read_options=pacsv.ReadOptions(block_size=CSV_BLOCK_BYTES),
        convert_options=pacsv.ConvertOptions(column_types=types, include_columns=columns),
    )


def scan_blocks(path: Path) -> list[tuple[int, int]]:
    """Return the runs of equal `treatment` in file order as `(treatment, length)`."""
    blocks: list[tuple[int, int]] = []
    with _open_criteo(path, ["treatment"]) as reader:
        for batch in reader:
            values = _flag_values(batch.column(0), "treatment")
            if not len(values):
                continue
            starts = np.concatenate(([0], np.flatnonzero(np.diff(values)) + 1, [len(values)]))
            for start, stop in zip(starts[:-1], starts[1:], strict=True):
                arm, length = int(values[start]), int(stop - start)
                if blocks and blocks[-1][0] == arm:
                    blocks[-1] = (arm, blocks[-1][1] + length)
                else:
                    blocks.append((arm, length))
    return blocks


def _flag_values(column: pa.Array | pa.ChunkedArray, name: str) -> np.ndarray:
    if column.null_count or not pc.all(pc.is_in(column, pa.array([0, 1], pa.int8()))).as_py():
        raise BuildError(f"cột {name} có giá trị khác 0 và 1")
    return column.to_numpy(zero_copy_only=False)


def _fixed_chunks(batches: Iterable[pa.RecordBatch], size: int) -> Iterator[pa.Table]:
    """Regroup record batches into tables of exactly `size` rows (the last may be shorter)."""
    pending: list[pa.RecordBatch] = []
    rows = 0
    for batch in batches:
        pending.append(batch)
        rows += batch.num_rows
        while rows >= size:
            table = pa.Table.from_batches(pending)
            yield table.slice(0, size).combine_chunks()
            pending = table.slice(size).to_batches()
            rows -= size
    if rows:
        yield pa.Table.from_batches(pending).combine_chunks()


class _CellSums:
    """Running count, sums and cross-products for every segment x arm x exposure cell."""

    def __init__(self) -> None:
        width = len(MOMENT_COLUMNS)
        self.upper = [(i, j) for i in range(width) for j in range(i, width)]
        self.cells: dict[tuple[int, int, int], tuple[int, np.ndarray, np.ndarray]] = {}

    def add(self, segment: np.ndarray, chunk: dict[str, np.ndarray]) -> None:
        code = segment * 4 + chunk["treatment"] * 2 + chunk["exposure"]
        for value in np.unique(code):
            mask = code == value
            columns = [chunk[name][mask].astype(np.float64) for name in MOMENT_COLUMNS]
            total = np.array([column.sum() for column in columns])
            cross = np.array([(columns[i] * columns[j]).sum() for i, j in self.upper])
            key = (int(value) // 4, int(value) // 2 % 2, int(value) % 2)
            n, old_total, old_cross = self.cells.get(key, (0, 0.0, 0.0))
            self.cells[key] = (n + int(mask.sum()), old_total + total, old_cross + cross)

    def table(self, segments: Sequence[Segment]) -> pa.Table:
        keys = sorted(self.cells)
        columns = {
            "segment": pa.array([segments[key[0]].label for key in keys], pa.string()),
            "treatment": pa.array([key[1] for key in keys], pa.int8()),
            "exposure": pa.array([key[2] for key in keys], pa.int8()),
            "n": pa.array([self.cells[key][0] for key in keys], pa.int64()),
        }
        for position, name in enumerate(MOMENT_COLUMNS):
            columns[f"sum_{name}"] = pa.array([self.cells[key][1][position] for key in keys])
        for position, (i, j) in enumerate(self.upper):
            name = f"sum_{MOMENT_COLUMNS[i]}_{MOMENT_COLUMNS[j]}"
            columns[name] = pa.array([self.cells[key][2][position] for key in keys])
        return pa.table(columns)


def build_criteo(source: Path, table_path: Path, moments_path: Path) -> list[Segment]:
    """Write the person-level table and its moments; return the segments found.

    The file is read twice: the segments depend on the block lengths, which are
    only known after a full pass over `treatment`.
    """
    blocks = scan_blocks(source)
    segments = split_segments(blocks)
    rows = sum(length for _, length in blocks)
    ends = np.array([segment.last_rn for segment in segments])
    labels = pa.array([segment.label for segment in segments], pa.string())
    schema = pa.schema(
        [("rn", pa.int64()), ("segment", pa.string())]
        + [(name, pa.float64()) for name in FEATURES]
        + [(name, pa.int8()) for name in FLAGS]
    )
    sums = _CellSums()
    done = 0
    with _open_criteo(source) as reader:
        if tuple(reader.schema.names) != CSV_COLUMNS:
            raise BuildError(f"tiêu đề file Criteo không đúng, cần: {','.join(CSV_COLUMNS)}")
        with pq.ParquetWriter(table_path, schema, compression="zstd") as writer:
            for chunk in _fixed_chunks(reader, CHUNK_ROWS):
                rn = np.arange(done + 1, done + chunk.num_rows + 1, dtype=np.int64)
                if done + chunk.num_rows > rows:
                    raise BuildError("file Criteo thay đổi trong lúc đang đọc")
                segment = np.searchsorted(ends, rn)
                values = {name: _flag_values(chunk[name], name) for name in FLAGS}
                for name in FEATURES:
                    values[name] = chunk[name].to_numpy()
                    if not np.isfinite(values[name]).all():
                        raise BuildError(f"cột {name} có giá trị trống hoặc không hữu hạn")
                sums.add(segment, values)
                columns = [pa.array(rn), labels.take(pa.array(segment))]
                columns += [chunk[name] for name in CSV_COLUMNS]
                writer.write_table(pa.table(columns, schema=schema), row_group_size=CHUNK_ROWS)
                done += chunk.num_rows
    if done != rows:
        raise BuildError("file Criteo thay đổi trong lúc đang đọc")
    pq.write_table(sums.table(segments), moments_path, compression="zstd")
    return segments


def build_asos(source: Path, table_path: Path) -> int:
    """Write the ASOS rows unchanged, with proper types; return the number of rows."""
    counts = ("count_c", "count_t")
    reals = ("time_since_start", "mean_c", "mean_t", "variance_c", "variance_t")
    types = {name: pa.float64() for name in counts + reals}
    types |= {"experiment_id": pa.string(), "variant_id": pa.int64(), "metric_id": pa.int64()}
    table = pacsv.read_csv(
        source,
        # Only an empty field is missing; identifiers stay text, even "nan" or "001".
        convert_options=pacsv.ConvertOptions(
            column_types=types, null_values=[""], strings_can_be_null=False
        ),
    )
    missing = sorted(set(types) - set(table.column_names))
    if missing:
        raise BuildError(f"file ASOS thiếu cột: {', '.join(missing)}")
    for name in counts:
        # A safe cast raises if a count has a fractional part.
        position = table.column_names.index(name)
        table = table.set_column(position, name, table[name].cast(pa.int64()))
    pq.write_table(table, table_path, compression="zstd")
    return table.num_rows


def read_moments(path: Path | None = None) -> dict[tuple[str, int, int], Moments]:
    """Read `criteo_moments.parquet` as `{(segment, treatment, exposure): Moments}`.

    Empty cells (such as exposed people in a control arm) have no entry. Add the
    two exposure cells to get a whole arm, and arms of several segments to pool.
    """
    table = pq.read_table(path or config.work_dir() / MOMENTS_TABLE)
    width = len(MOMENT_COLUMNS)
    result = {}
    for row in table.to_pylist():
        total = [row[f"sum_{name}"] for name in MOMENT_COLUMNS]
        cross = np.zeros((width, width))
        for i in range(width):
            for j in range(i, width):
                value = row[f"sum_{MOMENT_COLUMNS[i]}_{MOMENT_COLUMNS[j]}"]
                cross[i, j] = cross[j, i] = value
        key = (row["segment"], row["treatment"], row["exposure"])
        result[key] = Moments(MOMENT_COLUMNS, row["n"], total, cross)
    return result


def run(
    *,
    criteo_csv: Path | None = None,
    asos_csv: Path | None = None,
    out_dir: Path | None = None,
) -> int:
    """Build all tables and return an exit code.

    The tables are written to a temporary directory and moved into place only
    after all of them are complete, so a failed build keeps the previous ones.
    """
    criteo_csv = criteo_csv or config.CRITEO.path
    asos_csv = asos_csv or config.ASOS.path
    out_dir = out_dir or config.work_dir()
    for source in (criteo_csv, asos_csv):
        if not source.is_file():
            print(f"Thiếu file gốc {source}. Hãy chạy `explab ingest` trước.", file=sys.stderr)
            return EXIT_FAILED
    temporary = None
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(dir=out_dir, prefix=".build-"))
        asos_rows = build_asos(asos_csv, temporary / ASOS_TABLE)
        segments = build_criteo(criteo_csv, temporary / CRITEO_TABLE, temporary / MOMENTS_TABLE)
        for name in (CRITEO_TABLE, MOMENTS_TABLE, ASOS_TABLE):
            os.replace(temporary / name, out_dir / name)
    except (BuildError, OSError, pa.ArrowException) as error:
        print(f"Không dựng được bảng: {error}", file=sys.stderr)
        return EXIT_FAILED
    except KeyboardInterrupt:
        print("Đã dừng khi đang dựng bảng.", file=sys.stderr)
        return EXIT_INTERRUPTED
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    print(f"Đã ghi {CRITEO_TABLE}, {MOMENTS_TABLE}, {ASOS_TABLE} vào {out_dir}")
    print(f"ASOS: {asos_rows} dòng. Criteo: {segments[-1].last_rn} dòng, {len(segments)} đoạn:")
    for segment in segments:
        print(f"  {segment.label}: dòng {segment.first_rn} đến {segment.last_rn}")
    return 0
