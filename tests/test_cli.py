import os
import subprocess
import sys

import pytest

from explab import cli

PIPELINE = ["ingest", "build", "check", "analyze", "export"]
GA4_COMMANDS = ["login", "dry-run", "extract", "check"]


def recorder(calls, name, code=0):
    def handler(args):
        calls.append(name)
        return code

    return handler


def run_python(code, **env):
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        env={**os.environ, **env},
        timeout=60,
        check=False,
    )


def test_help_lists_every_command(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--help"])

    out = capsys.readouterr().out
    assert exit_info.value.code == 0
    for name in [*PIPELINE, "all", "ga4"]:
        assert name in out


def test_ga4_help_lists_every_subcommand(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["ga4", "--help"])

    out = capsys.readouterr().out
    assert exit_info.value.code == 0
    for name in GA4_COMMANDS:
        assert name in out


@pytest.mark.parametrize("argv", [[], ["ga4"], ["unknown"], ["ga4", "unknown"]])
def test_incomplete_or_unknown_command_is_a_usage_error(argv):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(argv)

    assert exit_info.value.code == 2


def test_default_tables_cover_every_command():
    assert list(cli.HANDLERS) == PIPELINE
    assert list(cli.GA4_HANDLERS) == GA4_COMMANDS


@pytest.mark.parametrize("name", PIPELINE)
def test_command_runs_its_handler_and_returns_its_exit_code(name):
    calls = []

    code = cli.main([name], handlers={name: recorder(calls, name, code=7)})

    assert code == 7
    assert calls == [name]


@pytest.mark.parametrize("name", GA4_COMMANDS)
def test_ga4_command_runs_its_handler(name):
    calls = []

    code = cli.main(["ga4", name], ga4_handlers={name: recorder(calls, name)})

    assert code == 0
    assert calls == [name]


@pytest.mark.parametrize(
    ("argv", "label"),
    [(["ingest"], "ingest"), (["ga4", "extract"], "ga4 extract")],
)
def test_command_without_handler_fails_with_a_message(argv, label, capsys):
    code = cli.main(argv, handlers={"ingest": None}, ga4_handlers={"extract": None})

    assert code == cli.EXIT_NOT_IMPLEMENTED != 0
    assert f"'{label}' chưa được cài đặt" in capsys.readouterr().err


def test_all_runs_the_pipeline_in_order_without_ga4():
    calls = []
    handlers = {name: recorder(calls, name) for name in reversed(PIPELINE)}
    ga4_handlers = {name: recorder(calls, f"ga4 {name}") for name in GA4_COMMANDS}

    code = cli.main(["all"], handlers=handlers, ga4_handlers=ga4_handlers)

    assert code == 0
    assert calls == PIPELINE


def test_all_stops_at_the_first_failing_step():
    calls = []
    handlers = {name: recorder(calls, name) for name in PIPELINE}
    handlers["check"] = recorder(calls, "check", code=5)

    code = cli.main(["all"], handlers=handlers)

    assert code == 5
    assert calls == ["ingest", "build", "check"]


def test_all_stops_at_a_step_without_handler():
    calls = []
    handlers = {name: recorder(calls, name) for name in PIPELINE}
    handlers["build"] = None

    code = cli.main(["all"], handlers=handlers)

    assert code == cli.EXIT_NOT_IMPLEMENTED
    assert calls == ["ingest"]


def test_importing_the_cli_does_not_load_heavy_modules():
    result = run_python(
        "import sys, explab.cli; "
        "print([m for m in ('duckdb', 'google.cloud.bigquery') if m in sys.modules])"
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == b"[]"


@pytest.mark.parametrize(
    "code",
    [
        "from explab.cli import main; main(['--help'])",
        "import sys; from explab.cli import main; "
        "sys.exit(main(['ingest'], handlers={'ingest': None}))",
    ],
)
def test_vietnamese_output_survives_a_non_utf8_console(code):
    result = run_python(code, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")

    assert b"UnicodeEncodeError" not in result.stderr
    assert "ư" in (result.stdout + result.stderr).decode("utf-8")
