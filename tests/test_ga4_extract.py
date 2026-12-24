"""`explab ga4 extract` without any network: the fake connection runs the SQL in DuckDB."""

import hashlib
import json
import subprocess
import sys
from datetime import date

import pytest
from test_ga4_sql import (
    EVENTS,
    EXPECTED,
    load,
    python_daily_users,
    python_step_user_ratio,
    run,
)

from explab import cli, config, export
from explab.ga4 import check, client, extract, queries
from explab.stats.ratio import ratio_from_table

pytest.importorskip("google.cloud.bigquery")

DAY = date(2026, 1, 2)
PARQUETS = [f"{name}.parquet" for name in extract.TABLES]
CONTROLS = {
    ("sessions", ""): (EXPECTED["sessions"], None),
    ("users", ""): (EXPECTED["users_with_a_session"], None),
    ("days", ""): (len(EXPECTED["dates"]), None),
    **{
        ("closed_funnel", s): (n, None)
        for s, n in zip(check.STEPS, EXPECTED["closed_funnel"], strict=True)
    },
    **{
        ("open_funnel", s): (n, None)
        for s, n in zip(check.STEPS, EXPECTED["open_funnel"], strict=True)
    },
}


@pytest.fixture(autouse=True)
def fixture_period(monkeypatch):
    monkeypatch.setattr(queries, "MAIN_START", "20201102")
    monkeypatch.setattr(queries, "MAIN_END", "20201103")


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    return load(EVENTS, tmp_path_factory.mktemp("extract") / "events.jsonl")


class FakeConnection:
    def __init__(self, database, change=None):
        self.database = database
        self.change = change or (lambda name, rows: rows)
        self.names = {queries.read_sql(name): name for name in queries.NAMES}

    def run_query(self, sql, *, params=()):
        values = {p.name: p.value for p in params}
        rows = self.change(self.names[sql], run(self.database, sql, values))
        return client.QueryResult(1, client.DEFAULT_MAX_BYTES, 1024**2, tuple(rows))


def extract_to(directory, database, change=None, controls=CONTROLS, today=DAY):
    connection = FakeConnection(database, change)
    return extract.run(connection=connection, directory=directory, controls=controls, today=today)


def contents(directory):
    return {p.name: p.read_bytes() for p in sorted(directory.iterdir())}


@pytest.fixture
def target(tmp_path):
    return tmp_path / "data" / "published" / "ga4"


def leftovers(target):
    return list((target.parent.parent / "work").iterdir())


def test_writes_tables_and_manifest(target, database):
    assert extract_to(target, database) == 0

    assert sorted(contents(target)) == sorted([*PARQUETS, "manifest.json"])
    manifest = json.loads((target / "manifest.json").read_text("utf-8"))
    assert manifest["extracted_on"] == "2026-01-02"
    assert manifest["periods"]["main"] == ["20201102", "20201103"]
    assert manifest["license_note"] == extract.LICENSE_NOTE
    assert set(manifest["sql_sha256"]) == {f"{n}.sql" for n in extract.SQL_NAMES}
    for entry in manifest["tables"]:
        content = (target / entry["file"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
        frame = extract.load(entry["name"], target)
        assert (len(frame), list(frame.columns)) == (entry["rows"], entry["columns"])
    assert not leftovers(target)


def test_values_match_the_python_computation(target, database):
    assert extract_to(target, database) == 0

    steps = extract.load("step_user_ratio", target)
    ratio = extract.load("user_ratio", target)
    expected = python_step_user_ratio(EVENTS, "20201102", "20201103")
    got = {tuple(row[:-1]): row[-1] for row in steps.itertuples(index=False, name=None)}
    assert got == {k: v for k, v in expected.items() if k[5] in ("closed", "open")}
    got = {tuple(row[:-1]): row[-1] for row in ratio.itertuples(index=False, name=None)}
    assert got == {(k[0], k[6], k[7]): v for k, v in expected.items() if k[5] == "any_purchase"}
    daily = extract.load("daily_users", target)
    assert list(daily.itertuples(index=False, name=None)) == python_daily_users(
        EVENTS, "20201102", "20201103", "20210131"
    )
    funnel = extract.load("funnel", target)
    assert "traffic_source_channel" in funnel.columns
    assert not [c for c in funnel.columns if "acquisition" in c]


def test_no_identifier_reaches_the_files(target, database):
    assert extract_to(target, database) == 0
    identifiers = {e["user_pseudo_id"] for e in EVENTS} - {None}
    for name in extract.TABLES:
        frame = extract.load(name, target)
        assert not identifiers & {str(v) for v in frame.to_numpy().ravel()}


def test_a_second_extraction_gives_the_same_bytes(target, database, capsys):
    assert extract_to(target, database) == 0
    before = contents(target)
    assert "không đổi" not in capsys.readouterr().out

    reversed_rows = lambda name, rows: rows[::-1]  # noqa: E731
    assert extract_to(target, database, reversed_rows, today=date(2026, 3, 4)) == 0

    after = contents(target)
    assert {n: after[n] for n in PARQUETS} == {n: before[n] for n in PARQUETS}
    old, new = (json.loads(files["manifest.json"]) for files in (before, after))
    assert new == old | {"extracted_on": "2026-03-04"}
    assert "Số không đổi so với lần trích ngày 2026-01-02" in capsys.readouterr().out


def drop_first(table, keep=lambda row: True):
    def change(name, rows):
        if name != table:
            return rows
        index = next(i for i, row in enumerate(rows) if keep(row))
        return rows[:index] + rows[index + 1 :]

    return change


@pytest.mark.parametrize(
    "change",
    [
        drop_first("funnel"),
        drop_first("user_ratio"),
        drop_first("step_user_ratio", lambda r: r["funnel"] == "closed"),
        drop_first("step_user_ratio", lambda r: r["funnel"] == "open"),
        drop_first("step_user_ratio", lambda r: r["funnel"] == "any_purchase"),
        drop_first("daily_users"),
    ],
)
def test_tables_that_do_not_add_up_are_not_written(target, database, change, capsys):
    assert extract_to(target, database) == 0
    before = contents(target)

    assert extract_to(target, database, change) == extract.EXIT_FAILED

    assert contents(target) == before and not leftovers(target)
    assert "Không ghi dữ liệu" in capsys.readouterr().err


def test_a_wrong_control_number_stops_the_extraction(target, database, capsys):
    controls = CONTROLS | {("sessions", ""): (EXPECTED["sessions"] + 1, None)}
    assert extract_to(target, database, controls=controls) == extract.EXIT_FAILED
    assert not target.exists()
    assert "lệch số kiểm soát: sessions" in capsys.readouterr().err


def edit_first(table, **values):
    def change(name, rows):
        return [rows[0] | values, *rows[1:]] if name == table else rows

    return change


@pytest.mark.parametrize(
    "change",
    [
        edit_first("funnel", user_pseudo_id="x"),
        edit_first("funnel", first_acquisition_channel="1234567.7654321"),
        edit_first("funnel", device_category="someone@example.com"),
        edit_first("funnel", session_date="12345678"),
        edit_first("funnel", sessions_open=True),
        edit_first("funnel", n=-1),
        edit_first("step_user_ratio", period="week"),
        edit_first("step_user_ratio", step_from="5"),
        edit_first("daily_users", follow_up_complete=1),
        lambda name, rows: [] if name == "daily_users" else rows,
    ],
)
def test_unexpected_columns_and_values_are_refused(target, database, change, capsys):
    assert extract_to(target, database, change) == extract.EXIT_FAILED
    assert not target.exists()
    err = capsys.readouterr().err
    assert "bảng" in err and "1234567" not in err and "@" not in err


def test_a_failed_swap_keeps_the_old_folder(target, database, monkeypatch):
    assert extract_to(target, database) == 0
    before = contents(target)
    real = type(target).rename

    def rename(self, destination):
        if self.name == "new":
            raise OSError("disk full")
        return real(self, destination)

    monkeypatch.setattr(type(target), "rename", rename)
    assert extract_to(target, database, today=date(2026, 3, 4)) == extract.EXIT_FAILED
    assert contents(target) == before and not leftovers(target)


@pytest.mark.parametrize(
    ("error", "code"),
    [(client.BigQueryError("hết hạn mức"), 1), (KeyboardInterrupt(), 130)],
)
def test_query_failures_give_an_exit_code(target, database, error, code):
    def change(name, rows):
        raise error

    assert extract_to(target, database, change) == code
    assert not target.exists()


def test_size_limit(target, database, monkeypatch):
    monkeypatch.setattr(extract, "MAX_TOTAL_BYTES", 100)
    assert extract_to(target, database) == extract.EXIT_FAILED
    assert not target.exists()


def test_default_folder_and_cli(tmp_path, database, monkeypatch):
    monkeypatch.setattr(config, "PUBLISHED_DIR", tmp_path / "data" / "published")
    monkeypatch.setattr(client, "connect", lambda: FakeConnection(database))
    for key, value in CONTROLS.items():
        monkeypatch.setitem(check.CONTROLS, key, value)

    assert cli.main(["ga4", "extract"]) == 0
    assert len(extract.load("funnel")) > 0


def test_load_errors(tmp_path):
    with pytest.raises(KeyError):
        extract.load("events", tmp_path)
    with pytest.raises(extract.ExtractError, match="ga4 extract"):
        extract.load("funnel", tmp_path)


def test_export_leaves_the_ga4_folder_alone(tmp_path, database):
    published = tmp_path / "data" / "published"
    assert extract_to(published / "ga4", database) == 0
    before = contents(published / "ga4")
    for _ in range(2):
        assert export.run(published_dir=published) == 0
        assert contents(published / "ga4") == before


def test_published_open_rows_feed_the_delta_method():
    frame = extract.load("step_user_ratio", config.PUBLISHED_DIR / "ga4")
    part = frame[(frame.period == "main") & (frame.dimension == "all") & (frame.funnel == "open")]
    for step, total in enumerate([267_358, 55_498, 14_576, 7_432, 3_625], start=1):
        rows = part[part.step_to == step]
        estimate = ratio_from_table(
            sessions=rows.sessions_from.to_numpy(),
            converting_sessions=rows.sessions_to.to_numpy(),
            users=rows.users.to_numpy(),
        )
        assert (estimate.total_converting_sessions, estimate.total_sessions) == (total, 271_105)


# --- the data committed in the repository ------------------------------------------------

REAL = config.PUBLISHED_DIR / "ga4"
# Main period, also computed with a separate query.
MAIN_SESSIONS = 271_105
MAIN_CLOSED = [267_358, 54_315, 14_290, 5_089, 2_707]
MAIN_OPEN = [267_358, 55_498, 14_576, 7_432, 3_625]


@pytest.fixture
def real_period(monkeypatch):
    monkeypatch.setattr(queries, "MAIN_START", "20201126")
    monkeypatch.setattr(queries, "MAIN_END", "20210131")


def test_published_data_adds_up(real_period):
    tables = {n: extract.load(n, REAL).to_dict("records") for n in extract.TABLES}
    for name, rows in tables.items():
        extract.check_rows(name, rows)
    full = [r for r in tables["user_ratio"] if r["period"] == "full"]
    assert extract.reconcile(tables, full, check.CONTROLS) == []

    funnel = extract.load("funnel", REAL)
    main = funnel[funnel.session_date >= "20201126"]
    by_step = main.groupby("step_number")[["sessions_closed", "sessions_open"]].sum()
    assert main[main.step_number == 1].n.sum() == MAIN_SESSIONS
    assert by_step.sessions_closed.tolist() == MAIN_CLOSED
    assert by_step.sessions_open.tolist() == MAIN_OPEN


def test_published_manifest_is_current():
    manifest = json.loads((REAL / "manifest.json").read_text("utf-8"))
    assert manifest["sql_sha256"] == {f"{n}.sql": extract.sql_sha256(n) for n in extract.SQL_NAMES}
    for entry in manifest["tables"]:
        content = (REAL / entry["file"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
    assert sum(p.stat().st_size for p in REAL.iterdir()) < extract.MAX_TOTAL_BYTES


def test_reading_needs_no_google_library():
    code = (
        "import sys; sys.modules['google'] = None; sys.modules['duckdb'] = None\n"
        "from explab.ga4 import extract\n"
        "assert all(len(extract.load(n)) for n in extract.TABLES)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=120)
