from explab import analyze, config


def make_project(tmp_path, codes=(0, 0, 0, 0)):
    """A project whose scripts log their name, print Vietnamese and exit with a given code."""
    directory = tmp_path / "analysis"
    directory.mkdir()
    for name, code in zip(analyze.STEPS, codes, strict=True):
        (directory / name).write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "with Path('ran.log').open('a', encoding='utf-8') as log:\n"
            f"    log.write('{name} ' + sys.executable + '\\n')\n"
            "print('đã ghi kết quả')\n"
            f"sys.exit({code})\n",
            encoding="utf-8",
        )
    return tmp_path


def ran(root):
    return [line.split()[0] for line in (root / "ran.log").read_text("utf-8").splitlines()]


def test_runs_every_step_in_order_from_the_project_root(tmp_path, monkeypatch):
    (tmp_path / "project").mkdir()
    root = make_project(tmp_path / "project")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")

    assert analyze.run(root=root) == 0
    # The log is written with a relative path, so it proves the working directory.
    assert ran(root) == list(analyze.STEPS)


def test_uses_the_current_interpreter(tmp_path):
    root = make_project(tmp_path)

    analyze.run(root=root)

    assert analyze.sys.executable in (root / "ran.log").read_text("utf-8")


def test_stops_at_the_failing_step_and_names_it(tmp_path, capfd):
    root = make_project(tmp_path, codes=(0, 7, 0, 0))

    assert analyze.run(root=root) == 7
    assert ran(root) == list(analyze.STEPS[:2])
    assert "b_effects.py lỗi (mã 7)" in capfd.readouterr().err


def test_missing_scripts_give_a_readable_error(tmp_path, capsys):
    assert analyze.run(root=tmp_path) == analyze.EXIT_FAILED
    assert "bản mã nguồn đầy đủ" in capsys.readouterr().err


def test_the_scripts_receive_the_work_variable(tmp_path, monkeypatch):
    monkeypatch.setenv(config.WORK_ENV_VAR, "data/work/x")

    assert analyze._environment()[config.WORK_ENV_VAR] == "data/work/x"


def test_default_root_holds_the_real_scripts():
    assert all((config.ROOT / "analysis" / name).is_file() for name in analyze.STEPS)


# Part D has no intermediate files: it starts from the committed GA4 aggregates.
FROM_PUBLISHED = ("d_funnel.py",)


def test_the_real_scripts_read_the_work_directory():
    for name in analyze.STEPS:
        source = (config.ROOT / "analysis" / name).read_text("utf-8")
        assert "INTERIM_DIR" not in source, name
        if name not in FROM_PUBLISHED:
            assert "config.work_dir()" in source, name


def test_the_funnel_scripts_need_no_network_and_no_download():
    for script in (config.ROOT / "analysis").glob("d_*.py"):
        source = script.read_text("utf-8")
        for needle in ("work_dir", "RAW_DIR", "INTERIM_DIR", "ga4.client", "connect("):
            assert needle not in source, f"{script.name}: {needle}"
