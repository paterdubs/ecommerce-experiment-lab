import csv
import gzip
import io
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from explab import build

FIXTURES = Path(__file__).parent / "fixtures"
CRITEO_CSV = FIXTURES / "criteo_mini.csv.gz"
ASOS_CSV = FIXTURES / "asos_mini.csv"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))["criteo"]
LABELS = {1: "A", 2: "B", 3: "C"}
TABLES = (build.CRITEO_TABLE, build.MOMENTS_TABLE, build.ASOS_TABLE)


def build_fixture(out_dir: Path) -> Path:
    assert build.run(criteo_csv=CRITEO_CSV, asos_csv=ASOS_CSV, out_dir=out_dir) == 0
    return out_dir


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build_fixture(tmp_path_factory.mktemp("built"))


def raw_rows() -> list[list[str]]:
    with gzip.open(CRITEO_CSV, "rt", encoding="utf-8", newline="") as file:
        return list(csv.reader(file))[1:]


def fixture_blocks() -> list[tuple[int, int]]:
    return [(block["treatment"], block["rows"]) for block in EXPECTED["blocks"]]


def test_split_of_the_fixture_blocks():
    segments = build.split_segments(fixture_blocks())

    assert [(s.label, s.first_rn, s.last_rn) for s in segments] == [
        (LABELS[s["segment"]], s["first_rn"], s["last_rn"]) for s in EXPECTED["segments"]
    ]


def test_split_takes_a_block_whole_when_it_is_a_few_people_off():
    # 1700 treated people need 300 controls; 305 is within the tolerance, 311 is not.
    assert [s.last_rn for s in build.split_segments([(1, 1700), (0, 305)])] == [2005]
    with pytest.raises(build.BuildError):
        build.split_segments([(1, 1700), (0, 311)])


def test_split_rounds_a_cut_inside_a_block_to_the_nearest_person():
    # 100 treated need 17.6 controls; the other 170 controls need 963.3 treated.
    segments = build.split_segments([(1, 100), (0, 188), (1, 963)])

    assert [s.last_rn for s in segments] == [118, 1251]


@pytest.mark.parametrize(
    "blocks",
    [
        [],
        [(1, 100)],
        [(1, 1700), (0, 100)],  # the next block is far too small
        [(1, 1700), (0, 300), (1, 50)],  # a lone block is left at the end
        [(1, 10), (1, 10)],  # not alternating
        [(2, 10), (0, 10)],
        [(1, 0), (0, 10)],
    ],
)
def test_split_refuses_blocks_it_cannot_explain(blocks):
    with pytest.raises(build.BuildError):
        build.split_segments(blocks)


def test_criteo_table_keeps_the_file_order_and_values(built):
    table = pq.read_table(built / build.CRITEO_TABLE)
    rows = raw_rows()

    assert table.column_names == ["rn", "segment", *build.CSV_COLUMNS]
    assert table["rn"].to_pylist() == list(range(1, len(rows) + 1))
    for position, name in enumerate(build.CSV_COLUMNS):
        assert table[name].to_pylist() == [float(row[position]) for row in rows], name
    assert all(table.schema.field(name).type == pa.float64() for name in build.FEATURES)
    for expected in EXPECTED["segments"]:
        ends = table["segment"].to_pylist()[expected["first_rn"] - 1 : expected["last_rn"]]
        assert set(ends) == {LABELS[expected["segment"]]}


def test_moments_match_the_hand_computed_cells(built):
    moments = build.read_moments(built / build.MOMENTS_TABLE)

    assert len(moments) == len(EXPECTED["moments"])
    for cell in EXPECTED["moments"]:
        got = moments[LABELS[cell["segment"]], cell["treatment"], cell["exposure"]]
        column = {name: index for index, name in enumerate(got.columns)}
        assert got.columns == build.MOMENT_COLUMNS
        assert got.n == cell["n"]
        for key, value in cell.items():
            if key in ("visit", "conversion"):
                assert got.total[column[key]] == value, key
            elif key.startswith("sum_"):
                names = key.removeprefix("sum_").split("_")
                if len(names) == 1:
                    actual = got.total[column[names[0]]]
                else:
                    actual = got.cross[column[names[0]], column[names[1]]]
                assert actual == pytest.approx(value, rel=1e-12), key


def test_moment_cells_add_up_to_an_arm(built):
    moments = build.read_moments(built / build.MOMENTS_TABLE)
    arm = moments["A", 1, 0] + moments["A", 1, 1]

    visit = arm.columns.index("visit")
    assert arm.n == EXPECTED["segments"][0]["treatment"]
    assert arm.total[visit] == EXPECTED["segments"][0]["visit_t"]


def test_two_builds_give_the_same_bytes(built, tmp_path):
    again = build_fixture(tmp_path)

    for name in TABLES:
        assert (again / name).read_bytes() == (built / name).read_bytes(), name
    assert sorted(path.name for path in again.iterdir()) == sorted(TABLES)


def test_result_does_not_depend_on_csv_batch_size(built, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "CSV_BLOCK_BYTES", 4096)

    again = build_fixture(tmp_path)

    for name in TABLES:
        assert (again / name).read_bytes() == (built / name).read_bytes(), name


def test_chunked_sums_equal_one_pass_sums(built, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "CHUNK_ROWS", 100)

    again = build_fixture(tmp_path)

    whole = build.read_moments(built / build.MOMENTS_TABLE)
    chunked = build.read_moments(again / build.MOMENTS_TABLE)
    assert whole.keys() == chunked.keys()
    for key, value in whole.items():
        assert chunked[key].n == value.n
        np.testing.assert_allclose(chunked[key].total, value.total, rtol=1e-12)
        np.testing.assert_allclose(chunked[key].cross, value.cross, rtol=1e-12)
    assert pq.read_table(again / build.CRITEO_TABLE).equals(
        pq.read_table(built / build.CRITEO_TABLE)
    )


def test_asos_rows_are_kept_with_their_types(tmp_path):
    header = ASOS_CSV.read_text(encoding="utf-8").splitlines()[0]
    source = tmp_path / "asos.csv"
    source.write_text(
        f"{header}\n001e10,1,2,0.5,10.0,11.0,0.1,0.2,,0.0\nnan,2,1,1.0,5.0,6.0,0.3,0.4,0.2,0.3\n",
        encoding="utf-8",
    )

    assert build.build_asos(source, tmp_path / "asos.parquet") == 2

    table = pq.read_table(tmp_path / "asos.parquet")
    assert table.column_names == header.split(",")
    assert table["experiment_id"].to_pylist() == ["001e10", "nan"]
    assert table["variance_c"].to_pylist() == [None, 0.2]
    assert table["variance_t"].to_pylist() == [0.0, 0.3]
    assert table.schema.field("count_c").type == pa.int64()


def test_asos_fixture_has_every_row(built):
    with ASOS_CSV.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    table = pq.read_table(built / build.ASOS_TABLE)

    assert table.num_rows == len(rows)
    assert table["experiment_id"].to_pylist() == [row["experiment_id"] for row in rows]


def write_criteo(path: Path, rows: list[list[str]]) -> Path:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(build.CSV_COLUMNS)
    writer.writerows(rows)
    path.write_bytes(gzip.compress(text.getvalue().encode("utf-8"), mtime=0))
    return path


def with_value(rows: list[list[str]], column: str, value: str) -> list[list[str]]:
    position = build.CSV_COLUMNS.index(column)
    first = [*rows[0][:position], value, *rows[0][position + 1 :]]
    return [first, *rows[1:]]


@pytest.mark.parametrize(
    ("column", "value"), [("visit", "2"), ("exposure", ""), ("f3", ""), ("f0", "abc")]
)
def test_bad_values_fail_with_a_message(tmp_path, capsys, column, value):
    source = write_criteo(tmp_path / "bad.csv.gz", with_value(raw_rows(), column, value))

    code = build.run(criteo_csv=source, asos_csv=ASOS_CSV, out_dir=tmp_path / "out")

    assert code != 0
    assert "Không dựng được bảng" in capsys.readouterr().err
    assert list((tmp_path / "out").iterdir()) == []


def test_failed_build_keeps_the_previous_tables(tmp_path, monkeypatch):
    out = build_fixture(tmp_path)
    before = {name: (out / name).read_bytes() for name in TABLES}

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(build._CellSums, "table", fail)

    assert build.run(criteo_csv=CRITEO_CSV, asos_csv=ASOS_CSV, out_dir=out) != 0
    assert {path.name: path.read_bytes() for path in out.iterdir()} == before


def test_missing_raw_file_says_to_ingest(tmp_path, capsys):
    code = build.run(criteo_csv=tmp_path / "none.gz", asos_csv=ASOS_CSV, out_dir=tmp_path)

    assert code != 0
    assert "explab ingest" in capsys.readouterr().err


def test_default_output_is_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("EXPLAB_WORK", str(tmp_path / "work"))

    assert build.run(criteo_csv=CRITEO_CSV, asos_csv=ASOS_CSV) == 0

    assert sorted(path.name for path in (tmp_path / "work").iterdir()) == sorted(TABLES)
    assert len(build.read_moments()) == len(EXPECTED["moments"])
