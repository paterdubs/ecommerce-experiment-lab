import csv
import json
import shutil

import pytest

from explab import config, export

PUBLISHED = [f"{table.name}.csv" for table in export.TABLES]


def read(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def snapshot(directory):
    # Folders such as ga4/ belong to other commands and have their own tests.
    return {p.name: p.read_bytes() for p in sorted(directory.iterdir()) if p.is_file()}


@pytest.fixture
def project(tmp_path):
    """A copy of the committed results, free to be damaged, and an empty target."""
    results = tmp_path / "results"
    shutil.copytree(config.RESULTS_DIR, results)
    return results, tmp_path / "data" / "published"


def run(project, **options):
    results, published = project
    return export.run(results_dir=results, published_dir=published, **options)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    directory = tmp_path_factory.mktemp("export") / "published"
    assert export.run(published_dir=directory) == 0
    return directory


# --- what is published -------------------------------------------------------------------


def test_writes_the_listed_tables_and_documents_only(published):
    expected = {*PUBLISHED, "manifest.json", "LICENSE.md", "README.md"}

    assert {p.name for p in published.iterdir()} == expected
    assert sum(p.stat().st_size for p in published.iterdir()) < 5_000_000


def test_holds_no_person_level_rows_or_identifiers(published):
    for name in PUBLISHED:
        rows = read(published / name)
        assert len(rows) <= export.MAX_TABLE_ROWS, name
        assert not {"user_pseudo_id", "user_id", "rn", "exposure", "f0"} & set(rows[0]), name
        assert "user_pseudo_id" not in (published / name).read_text("utf-8")


def test_values_are_copied_without_rounding(published):
    for name in PUBLISHED:
        source = read(config.RESULTS_DIR / name)
        if name == "validation_checks.csv":
            source = [r for r in source if not r["code"].startswith(("G-ITT-", "G-CACE-"))]
        rows = read(published / name)
        # Columns added by the export (such as `reading` where it was missing) are skipped.
        columns = [column for column in rows[0] if column in source[0]]
        expected = [["" if r[c] == "nan" else r[c] for c in columns] for r in source]
        assert [[r[c] for c in columns] for r in rows] == expected, name


def test_two_runs_give_the_same_bytes(project):
    assert run(project) == 0
    first = snapshot(project[1])

    assert run(project) == 0

    assert snapshot(project[1]) == first


def test_manifest_matches_the_files(published):
    manifest = json.loads((published / "manifest.json").read_text("utf-8"))

    assert [t["file"] for t in manifest["tables"]] == PUBLISHED
    for entry in manifest["tables"] + manifest["documents"]:
        content = (published / entry["file"]).read_bytes()
        assert export._entry(entry["file"], content)["sha256"] == entry["sha256"]
        assert len(content) == entry["bytes"]
        assert b"\r" not in content
    for entry in manifest["tables"]:
        assert entry["rows"] == len(read(published / entry["file"]))


def test_every_column_is_described(published):
    readme = (published / "README.md").read_text("utf-8")
    sections = dict(part.split("\n", 1) for part in readme.split("\n## ")[1:])
    for name in PUBLISHED:
        for column in read(published / name)[0]:
            assert f"| `{column}` | " in sections[name], (name, column)


def test_license_separates_the_sources(published):
    text = (published / "LICENSE.md").read_text("utf-8")
    criteo, rest = text.split("## ASOS Digital Experiments Dataset: CC BY 4.0")
    asos, rest = rest.split("## Bảng không suy ra")
    project_part, ga4 = rest.split("## GA4: giấy phép dữ liệu chưa xác minh")

    assert "CC BY-NC-SA 4.0" in criteo and "thương mại" in criteo
    assert "`ga4/`" in ga4 and "không ghi giấy phép dữ liệu" in ga4
    assert "**chưa xác minh**" in ga4 and "creativecommons" not in ga4
    parts = {"criteo": criteo, "asos": asos, "project": project_part, "ga4": ga4}
    for table in export.TABLES:
        for source, part in parts.items():
            listed = f"`{table.name}.csv`" in part.split("\n\n- ")[0]
            if source == table.source:
                assert listed, (table.name, source)
    assert "c_asos" not in criteo.split("\n\n- ")[0]


def test_every_table_loads_with_its_types(published):
    for table in export.TABLES:
        frame = export.load_table(table.name, published)
        assert list(frame.columns) == list(export.published_columns(table))
        assert len(frame) == len(read(published / f"{table.name}.csv"))


def test_loading_keeps_leading_zeros_and_missing_values(published):
    pairs = export.load_table("c_asos_pairs", published)
    effects = export.load_table("b_effects", published)

    assert pairs["experiment_id"].str.len().eq(6).all()
    assert pairs["experiment_id"].str.startswith("0").any()
    others = effects[effects["segment"].isin(list("EFG"))]
    assert others["would_see_rate_without_ad"].isna().all()
    assert others["itt_sensitivity_low"].isna().all()


def test_loaded_floats_are_exact(published):
    for name in ("b_effects", "a_lambda", "c_asos_looks"):
        frame = export.load_table(name, published)
        rows = read(published / f"{name}.csv")
        for column in frame.select_dtypes("float64"):
            for value, row in zip(frame[column], rows, strict=True):
                assert row[column] == "" or value == float(row[column]), column


def test_missing_values_are_empty_cells(published):
    for name in PUBLISHED:
        assert all("nan" not in row.values() for row in read(published / name)), name


def test_unknown_table_name_is_an_error(published):
    with pytest.raises(KeyError):
        export.load_table("criteo", published)


# --- meaning travels with the numbers ----------------------------------------------------


def test_segment_a_never_comes_without_its_warning(published):
    annotated = [table for table in export.TABLES if table.annotations]
    assert annotated
    for table in annotated:
        for row in read(published / f"{table.name}.csv"):
            if row["segment"] != "A":
                continue
            assert row["segment_meets_causal_criterion"] == "False"
            assert row["reading"] == "hiệu quả, không đạt tiêu chí λ"
            assert float(row["segment_lambda_ci99_high"]) < 1
            if table.annotations == "effect":
                assert float(row["itt_sensitivity_low"]) < float(row["itt_sensitivity_high"])


def test_sensitivity_range_is_the_one_reported(published):
    rows = {
        row["outcome"]: row for row in read(published / "b_effects.csv") if row["segment"] == "A"
    }
    visit = rows["visit"]

    assert round(float(visit["itt_sensitivity_low"]) * 100, 3) == 0.136
    assert round(float(visit["itt_sensitivity_high"]) * 100, 3) == 0.266
    assert round(float(visit["naive_over_cace_sensitivity_high"]), 1) == 4.4


def test_criterion_agrees_with_the_independent_validation(published):
    flags = {
        row["segment"]: row["segment_meets_causal_criterion"]
        for row in read(published / "b_effects.csv")
    }
    for row in read(published / "validation_segments.csv"):
        assert flags[row["segment"]] == str(row["meets_99"] == "có")


@pytest.mark.parametrize(
    ("smd", "low", "high", "expected"),
    [
        ("0.003", "0.98", "1.02", True),
        ("0.02", "0.98", "1.02", False),
        ("0.003", "0.92", "0.998", False),
        ("0.003", "-1", "2", False),
        ("0.003", "", "", False),
    ],
)
def test_causal_criterion(smd, low, high, expected):
    assert export._meets_criterion(smd, low, high) is expected


def test_bare_effect_checks_are_not_published(published):
    codes = [row["code"] for row in read(published / "validation_checks.csv")]

    assert not [c for c in codes if c.startswith(("G-ITT-", "G-CACE-"))]
    assert "G-ITTGAP" in codes and "G-LAMBDA99" in codes


# --- the guards really stop bad data -----------------------------------------------------


def one_table(columns, name="bad"):
    return (export.Table(name, "project", "t", columns),)


def test_extra_source_columns_are_not_copied(project):
    path = project[0] / "c_design.csv"
    write(path, [row | {"user_pseudo_id": "123.456"} for row in read(path)])

    assert run(project) == 0
    assert "123.456" not in (project[1] / "c_design.csv").read_text("utf-8")


@pytest.mark.parametrize(
    "column",
    ["user_pseudo_id", "user_id", "rn", "Email", "session_id", "client_id", "treatment", "f3"],
)
def test_identifier_and_person_columns_are_refused(project, column, capsys):
    write(project[0] / "bad.csv", [{"n": "1", column: "x"}])

    assert run(project, tables=one_table(("n", column))) == export.EXIT_FAILED
    assert column in capsys.readouterr().err
    assert not project[1].exists()


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([{"n": "1"}] * (export.MAX_TABLE_ROWS + 1), "mức người dùng"),
        ([{"n": "someone@example.com"}], "email"),
    ],
)
def test_bad_content_is_refused(project, rows, message, capsys):
    write(project[0] / "bad.csv", rows)

    assert run(project, tables=one_table(("n",))) == export.EXIT_FAILED
    assert message in capsys.readouterr().err
    assert not project[1].exists()


def test_bare_effect_row_is_refused_even_if_it_gets_past_the_filter():
    tables = one_table(("code",))

    with pytest.raises(export.ExportError, match="G-CACE-visit"):
        export.check_tables(tables, {"bad": [{"code": "G-CACE-visit"}]})


def test_missing_sensitivity_results_stop_the_export(project, capsys):
    path = project[0] / "b_sensitivity_control.csv"
    rows = [row | {"segment": "B"} for row in read(path)]
    write(path, rows)
    sampling = project[0] / "b_sensitivity_sampling.csv"
    write(sampling, [row | {"segment": "B"} for row in read(sampling)])

    assert run(project) == export.EXIT_FAILED
    assert "khoảng độ nhạy" in capsys.readouterr().err


def test_too_large_output_is_refused_and_the_old_one_kept(project, monkeypatch, capsys):
    assert run(project) == 0
    before = snapshot(project[1])
    monkeypatch.setattr(export, "MAX_TOTAL_BYTES", 10_000)

    assert run(project) == export.EXIT_FAILED
    assert "vượt giới hạn" in capsys.readouterr().err
    assert snapshot(project[1]) == before


@pytest.mark.parametrize("damage", ["delete", "drop_column", "short_row", "empty"])
def test_damaged_source_leaves_the_old_output(project, damage):
    assert run(project) == 0
    before = snapshot(project[1])
    path = project[0] / "c_design.csv"
    if damage == "delete":
        path.unlink()
    elif damage == "drop_column":
        rows = read(path)
        write(path, [{k: v for k, v in row.items() if k != "power"} for row in rows])
    elif damage == "short_row":
        path.write_text(path.read_text("utf-8") + "7,pocock\n", encoding="utf-8")
    else:
        path.write_text(path.read_text("utf-8").splitlines()[0] + "\n", encoding="utf-8")

    assert run(project) == export.EXIT_FAILED
    assert snapshot(project[1]) == before


@pytest.mark.parametrize("error", [OSError("disk full"), KeyboardInterrupt()])
def test_failure_while_writing_keeps_the_old_output(project, monkeypatch, error):
    assert run(project) == 0
    before = snapshot(project[1])
    real_rename = export.Path.rename

    def failing(self, target):
        if self.name == "new":
            raise error
        return real_rename(self, target)

    monkeypatch.setattr(export.Path, "rename", failing)

    assert run(project) in (export.EXIT_FAILED, export.EXIT_INTERRUPTED)
    assert snapshot(project[1]) == before
    assert not list(project[1].parent.rglob(".publish-*"))


def test_unknown_files_are_kept_and_reported(project, capsys):
    assert run(project) == 0
    (project[1] / "ga4_funnel.parquet").write_bytes(b"other")

    assert run(project) == 0

    assert (project[1] / "ga4_funnel.parquet").read_bytes() == b"other"
    assert "ga4_funnel.parquet" in capsys.readouterr().err


def test_files_of_an_earlier_export_are_dropped_and_reported(project, capsys):
    assert run(project) == 0

    assert run(project, tables=export.TABLES[:-1]) == 0

    assert not (project[1] / "a_literature.csv").exists()
    assert "a_literature.csv" in capsys.readouterr().err


def test_committed_data_is_current(published):
    """`data/published/` in the repository must be what the committed results give."""
    committed = snapshot(config.PUBLISHED_DIR)
    # Only the files of this command: other commands may add their own tables later.
    assert {name: committed.get(name) for name in snapshot(published)} == snapshot(published)


def test_the_ga4_folder_is_kept_without_a_warning(project, capsys):
    published = project[1]
    (published / "ga4").mkdir(parents=True)
    (published / "ga4" / "funnel.parquet").write_bytes(b"x")
    (published / "notes.txt").write_text("y", encoding="utf-8")

    assert run(project) == 0

    err = capsys.readouterr().err
    assert "notes.txt" in err and "ga4" not in err
    assert (published / "ga4" / "funnel.parquet").read_bytes() == b"x"


# --- funnel tables -----------------------------------------------------------------------


def test_publishes_the_funnel_tables_the_web_reads_and_not_the_plan(published):
    names = {p.name for p in published.glob("d_*.csv")}

    assert names == {f"{t.name}.csv" for t in export.TABLES if t.source == "ga4"}
    assert {"d_dropoff.csv", "d_segments.csv", "d_baseline.csv"} <= names
    assert not [name for name in names if name.startswith("d_plan")]


def test_funnel_groups_stay_text_and_counts_stay_whole(published):
    segments = export.load_table("d_segments", published)

    assert {"desktop", "unknown"} <= set(segments["value"])
    assert str(segments["n_users"].dtype) == "Int64"
    assert str(segments["reliable"].dtype) == "boolean"


@pytest.mark.parametrize("column", sorted(export.ALLOWED_COUNT_COLUMNS))
def test_head_count_columns_are_allowed_by_exact_name(column):
    export.check_tables(one_table((column,)), {"bad": [{column: "10"}]})


@pytest.mark.parametrize("column", ["users", "n_user_ids", "new_users", "user_count"])
def test_other_columns_about_users_are_still_refused(column):
    with pytest.raises(export.ExportError, match=column):
        export.check_tables(one_table((column,)), {"bad": [{column: "10"}]})
