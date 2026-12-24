import dataclasses
import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from explab import build, check, cli

FIXTURES = Path(__file__).parent / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))


def fixture_controls() -> check.Controls:
    criteo, asos = EXPECTED["criteo"], EXPECTED["asos"]
    totals = criteo["totals"]
    segments = tuple(
        check.SegmentControl(
            label="ABC"[s["segment"] - 1],
            **{
                key: s[key]
                for key in (
                    "last_rn",
                    "treatment",
                    "control",
                    "visit_t",
                    "visit_c",
                    "conversion_t",
                    "conversion_c",
                    "exposure",
                )
            },
        )
        for s in criteo["segments"]
    )
    return check.Controls(
        **totals,
        blocks=len(criteo["blocks"]),
        mid_block_cuts=1,
        # Control rows of segment 1 and of segment 2 around the cut (fixture notes, 1.1).
        first_cut_f0=(20.8, 12.0),
        segments=segments,
        asos_rows=asos["rows"],
        asos_experiments=asos["experiments"],
        asos_pairs=asos["pairs"],
        asos_bad_variance_rows=asos["rows_with_blank_or_zero_variance"],
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("built")
    code = build.run(
        criteo_csv=FIXTURES / "criteo_mini.csv.gz",
        asos_csv=FIXTURES / "asos_mini.csv",
        out_dir=out,
    )
    assert code == 0
    return out


@pytest.fixture
def copy(built, tmp_path):
    return Path(shutil.copytree(built, tmp_path / "copy"))


def failures(work_dir: Path, controls: check.Controls | None = None) -> set[str]:
    results = check.evaluate(work_dir, controls or fixture_controls())
    return {result.name for result in results if not result.passed}


def rewrite(work_dir: Path, name: str, column: str, values: pa.Array) -> None:
    table = pq.read_table(work_dir / name)
    position = table.column_names.index(column)
    pq.write_table(table.set_column(position, column, values), work_dir / name)


def test_fixture_tables_pass_every_control(built, capsys):
    assert check.run(work_dir=built, controls=fixture_controls()) == 0

    out = capsys.readouterr().out
    assert "Mong đợi" in out
    assert "LỆCH" not in out
    assert sorted(path.name for path in built.iterdir()) == sorted(
        [build.CRITEO_TABLE, build.MOMENTS_TABLE, build.ASOS_TABLE]
    )


@pytest.mark.parametrize("rows", [-1, 1])
def test_moving_a_boundary_by_one_row_fails(copy, capsys, rows):
    segment = pq.read_table(copy / build.CRITEO_TABLE)["segment"].to_pylist()
    cut = EXPECTED["criteo"]["segments"][0]["last_rn"]
    if rows > 0:
        segment[cut] = "A"
    else:
        segment[cut - 1] = "B"
    rewrite(copy, build.CRITEO_TABLE, "segment", pa.array(segment, pa.string()))

    assert check.run(work_dir=copy, controls=fixture_controls()) != 0

    assert "Đoạn A: dòng cuối" in failures(copy)
    assert "LỆCH" in capsys.readouterr().out


def test_a_changed_value_fails_both_sources(copy):
    visit = pq.read_table(copy / build.CRITEO_TABLE)["visit"].to_pylist()
    visit[0] = 1 - visit[0]
    rewrite(copy, build.CRITEO_TABLE, "visit", pa.array(visit, pa.int8()))

    failed = failures(copy)

    assert {
        "visit = 1",
        "Đoạn A: visit thử",
        "Tổng và tích chéo: lệch tương đối lớn nhất",
    } <= failed


def test_changed_moments_fail_even_when_the_rows_are_right(copy):
    sums = pq.read_table(copy / build.MOMENTS_TABLE)["sum_f2_f3"]
    rewrite(copy, build.MOMENTS_TABLE, "sum_f2_f3", pc.multiply(sums, 1.000001))

    assert failures(copy) == {"Tổng và tích chéo: lệch tương đối lớn nhất"}


@pytest.mark.parametrize(
    ("field", "name"),
    [("visit", "visit = 1"), ("distinct_rows", "Dòng khác nhau")],
)
def test_a_wrong_control_number_is_reported(built, field, name):
    controls = fixture_controls()
    changed = dataclasses.replace(controls, **{field: getattr(controls, field) + 1})

    assert failures(built, changed) == {name}


def test_reordered_rows_fail(copy):
    table = pq.read_table(copy / build.CRITEO_TABLE)
    pq.write_table(table.take(list(range(table.num_rows - 1, -1, -1))), copy / build.CRITEO_TABLE)

    assert "rn chạy 1, 2, 3... theo thứ tự lưu" in failures(copy)


def test_rows_renumbered_after_a_shuffle_fail(copy):
    table = pq.read_table(copy / build.CRITEO_TABLE)
    # Interleave the two halves, then renumber: totals stay right, the blocks do not.
    half = table.num_rows // 2
    order = [i for pair in zip(range(half), range(half, 2 * half), strict=True) for i in pair]
    order += list(range(2 * half, table.num_rows))
    shuffled = table.take(order).set_column(0, "rn", table["rn"])
    pq.write_table(shuffled, copy / build.CRITEO_TABLE)

    assert "Số khối liên tiếp theo treatment" in failures(copy)


def test_missing_tables_say_to_build(tmp_path, capsys):
    assert check.run(work_dir=tmp_path) != 0

    assert "explab build" in capsys.readouterr().err


def test_unreadable_table_fails_with_a_message(copy, capsys):
    (copy / build.CRITEO_TABLE).write_bytes(b"not parquet")

    assert check.run(work_dir=copy, controls=fixture_controls()) != 0

    assert "Không kiểm tra được" in capsys.readouterr().err


def test_real_control_numbers_are_consistent():
    controls = check.CONTROLS

    assert sum(s.treatment for s in controls.segments) == controls.treatment
    assert sum(s.control for s in controls.segments) == controls.control
    assert sum(s.visit_t + s.visit_c for s in controls.segments) == controls.visit
    assert sum(s.conversion_t + s.conversion_c for s in controls.segments) == controls.conversion
    assert sum(s.exposure for s in controls.segments) == controls.exposure
    assert controls.segments[-1].last_rn == controls.rows


@pytest.mark.parametrize("name", ["build", "check"])
def test_cli_runs_the_real_handlers(name, tmp_path, monkeypatch):
    calls = []
    module = {"build": build, "check": check}[name]
    monkeypatch.setattr(module, "run", lambda: calls.append(name) or 0)

    assert cli.main([name]) == 0
    assert calls == [name]
