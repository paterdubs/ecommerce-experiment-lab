"""`explab ga4 check` and `dry-run` against a fake connection, without any network."""

import csv

import pytest

from explab import cli
from explab.ga4 import check, client, queries

STEPS = check.STEPS
CLOSED = (8, 6, 4, 3, 2)
OPEN = (8, 7, 5, 4, 3)


def row(metric, dimension, n, revenue=None):
    return {"metric": metric, "dimension": dimension, "n": n, "revenue": revenue}


def shared_rows():
    rows = [row("events", "", 30), row("users", "", 5), row("sessions", "", 9)]
    rows += [row("closed_funnel", s, n) for s, n in zip(STEPS, CLOSED, strict=True)]
    rows += [row("open_funnel", s, n) for s, n in zip(STEPS, OPEN, strict=True)]
    rows.append(row("valid_orders", "", 2, 40.0))
    return rows


def overview_rows():
    extra = [
        row("events_by_date", "20201101", 10),
        row("events_by_date", "20201102", 20),
        row("sessions_by_start_date", "20201101", 4),
        row("sessions_by_start_date", "20201102", 5),
    ]
    return shared_rows() + extra


def trap(name, metric, n, amount=None, dimension=""):
    return {"trap": name, "metric": metric, "dimension": dimension, "n": n, "amount": amount}


TRAPS = [trap("K18", "duplicate_events", 1, 12.5), trap("K16", "sessions", 9)]

FIXTURE_CONTROLS = {
    **{(r["metric"], r["dimension"]): (r["n"], r["revenue"]) for r in shared_rows()},
    ("days", ""): (2, None),
}


class FakeConnection:
    def __init__(self, **answers):
        self.answers = {
            "overview": overview_rows(),
            "crosscheck": shared_rows(),
            "days": [{"n": 2}],
            "traps": TRAPS,
            **answers,
        }
        self.sql_names = {queries.read_sql(name): name for name in queries.NAMES}
        self.sql_names[queries.DAYS_SQL] = "days"
        self.calls = []

    def run_query(self, sql, *, params=(), dry_run_only=False):
        name = self.sql_names[sql]
        self.calls.append((name, dry_run_only, [p.value for p in params]))
        if dry_run_only:
            return client.QueryResult(client.GIB, client.DEFAULT_MAX_BYTES, None, None)
        rows = self.answers[name]
        if isinstance(rows, Exception):
            raise rows
        return client.QueryResult(100, client.DEFAULT_MAX_BYTES, 1024**2, tuple(rows))


def run(tmp_path, controls=FIXTURE_CONTROLS, **answers):
    connection = FakeConnection(**answers)
    return check.run(connection=connection, results_dir=tmp_path, controls=controls)


def read(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def control_row(tmp_path, metric, dimension=""):
    [found] = [
        r
        for r in read(tmp_path / check.CONTROL_FILE)
        if (r["metric"], r["dimension"]) == (metric, dimension)
    ]
    return found


def test_matching_numbers_pass_and_are_written(tmp_path, capsys):
    assert run(tmp_path) == 0

    rows = read(tmp_path / check.CONTROL_FILE)
    assert [(r["metric"], r["dimension"]) for r in rows] == list(check.KEYS)
    assert {r["match"] for r in rows} == {"true"}
    assert control_row(tmp_path, "valid_orders") == {
        "metric": "valid_orders",
        "dimension": "",
        "n_first": "2",
        "n_second": "2",
        "revenue_first": "40.00",
        "revenue_second": "40.00",
        "match": "true",
    }
    traps = read(tmp_path / check.TRAPS_FILE)
    assert [(r["trap"], r["amount"]) for r in traps] == [("K16", ""), ("K18", "12.50")]
    assert "4,00 MiB" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == [check.CONTROL_FILE, check.TRAPS_FILE]


def test_two_runs_give_the_same_bytes_whatever_the_row_order(tmp_path):
    assert run(tmp_path / "a") == 0
    reordered = {"overview": overview_rows()[::-1], "traps": TRAPS[::-1]}
    assert run(tmp_path / "b", **reordered) == 0

    for name in (check.CONTROL_FILE, check.TRAPS_FILE):
        content = (tmp_path / "a" / name).read_bytes()
        assert content == (tmp_path / "b" / name).read_bytes()
        assert b"\r" not in content


@pytest.mark.parametrize(
    ("metric", "dimension", "change"),
    [
        ("users", "", {"n": 6}),
        ("closed_funnel", "purchase", {"n": 1}),
        ("valid_orders", "", {"revenue": 40.01}),
    ],
)
def test_a_difference_between_the_two_computations_fails(
    tmp_path, capsys, metric, dimension, change
):
    second = [
        {**r, **change} if (r["metric"], r["dimension"]) == (metric, dimension) else r
        for r in shared_rows()
    ]

    assert run(tmp_path, controls=None, crosscheck=second) == check.EXIT_FAILED

    assert control_row(tmp_path, metric, dimension)["match"] == "false"
    assert "Hai cách tính lệch nhau" in capsys.readouterr().err


def test_a_float_sum_that_differs_in_the_last_digits_passes(tmp_path):
    second = shared_rows()[:-1] + [row("valid_orders", "", 2, 40.0 + 1e-9)]

    assert run(tmp_path, crosscheck=second) == 0


def test_a_missing_row_counts_as_zero(tmp_path):
    def without_purchase(rows):
        return [r for r in rows if (r["metric"], r["dimension"]) != ("closed_funnel", "purchase")]

    zero = [
        {**r, "n": 0} if (r["metric"], r["dimension"]) == ("closed_funnel", "purchase") else r
        for r in shared_rows()
    ]

    assert (
        run(tmp_path, controls=None, crosscheck=zero, overview=without_purchase(overview_rows()))
        == 0
    )
    assert control_row(tmp_path, "closed_funnel", "purchase")["n_first"] == "0"
    assert (
        run(tmp_path, controls=None, overview=without_purchase(overview_rows()))
        == check.EXIT_FAILED
    )


def test_both_computations_agreeing_on_a_new_number_still_fails(tmp_path, capsys):
    controls = {**FIXTURE_CONTROLS, ("users", ""): (4, None)}

    assert run(tmp_path, controls=controls) == check.EXIT_FAILED

    assert "Lệch số kiểm soát: users" in capsys.readouterr().err


def test_the_two_ways_of_counting_days_are_compared(tmp_path):
    assert run(tmp_path, controls=None, days=[{"n": 3}]) == check.EXIT_FAILED
    assert control_row(tmp_path, "days")["match"] == "false"


def change_overview(metric, dimension, n):
    return [
        {**r, "n": n} if (r["metric"], r["dimension"]) == (metric, dimension) else r
        for r in overview_rows()
    ]


@pytest.mark.parametrize(
    ("overview", "message"),
    [
        (change_overview("events_by_date", "20201101", 9), "Cộng theo ngày"),
        (change_overview("closed_funnel", "purchase", 4), "tăng ở một bước"),
        (change_overview("open_funnel", "purchase", 1), "lớn hơn phễu mở"),
        ([], "Không có event"),
    ],
)
def test_impossible_numbers_are_reported(overview, message):
    assert any(message in problem for problem in check.consistency_problems(overview))


def test_the_committed_controls_are_consistent():
    closed = [check.CONTROLS[("closed_funnel", step)][0] for step in STEPS]
    opened = [check.CONTROLS[("open_funnel", step)][0] for step in STEPS]

    assert closed == sorted(closed, reverse=True)
    assert all(c <= o for c, o in zip(closed, opened, strict=True))


@pytest.mark.parametrize(
    "answers",
    [
        {"traps": client.BigQueryError("Đã hết hạn mức BigQuery.")},
        {"traps": [{**TRAPS[0], "user_pseudo_id": "u1"}]},
        {"crosscheck": shared_rows() + [row("transaction", "T-1", 1)]},
    ],
)
def test_a_failed_or_unexpected_answer_writes_nothing(tmp_path, capsys, answers):
    assert run(tmp_path, **answers) == check.EXIT_FAILED

    assert list(tmp_path.iterdir()) == []
    assert capsys.readouterr().err


def test_no_column_holds_a_person_or_order_identifier():
    columns = set(check.CONTROL_COLUMNS) | set(check.TRAP_COLUMNS)

    assert not columns & {"user_pseudo_id", "user_id", "transaction_id", "ga_session_id"}


def test_every_query_gets_the_full_date_range(tmp_path):
    connection = FakeConnection()
    check.run(connection=connection, results_dir=tmp_path, controls=FIXTURE_CONTROLS)

    assert [name for name, _, _ in connection.calls] == ["overview", "crosscheck", "days", "traps"]
    assert all(values == ["20201101", "20210131"] for _, _, values in connection.calls)


def test_dry_run_prints_every_file_and_the_total_without_running(capsys):
    connection = FakeConnection()

    assert check.dry_run(connection=connection) == 0

    out = capsys.readouterr().out
    assert all(f"{name}.sql: 1,00 GiB" in out for name in queries.NAMES)
    assert f"{len(queries.NAMES)},00 GiB" in out
    assert [(name, dry) for name, dry, _ in connection.calls] == [(n, True) for n in queries.NAMES]


def test_dry_run_reports_a_failure(monkeypatch, capsys):
    def fail(**_):
        raise client.BigQueryError("Chưa đăng nhập.")

    monkeypatch.setattr(client, "connect", fail)

    assert check.dry_run() == check.EXIT_FAILED
    assert check.run() == check.EXIT_FAILED
    assert "Chưa đăng nhập" in capsys.readouterr().err


@pytest.mark.parametrize(("command", "function"), [("dry-run", "dry_run"), ("check", "run")])
def test_cli_calls_the_command(monkeypatch, command, function):
    monkeypatch.setattr(check, function, lambda: 7)

    assert cli.main(["ga4", command]) == 7
