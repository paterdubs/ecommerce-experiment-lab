from pathlib import Path

from explab import config


def test_root_is_the_project_directory():
    assert (config.ROOT / "pyproject.toml").is_file()
    assert Path(config.__file__).is_relative_to(config.ROOT / "src")


def test_data_directories_live_under_root():
    assert config.RAW_DIR == config.ROOT / "data" / "raw"
    assert config.INTERIM_DIR == config.ROOT / "data" / "interim"
    assert config.PUBLISHED_DIR == config.ROOT / "data" / "published"
    assert config.RESULTS_DIR == config.ROOT / "reports" / "results"


def test_work_dir_defaults_to_interim(monkeypatch):
    monkeypatch.delenv("EXPLAB_WORK", raising=False)

    assert config.work_dir() == config.INTERIM_DIR


def test_empty_work_variable_means_default(monkeypatch):
    monkeypatch.setenv("EXPLAB_WORK", "")

    assert config.work_dir() == config.INTERIM_DIR


def test_work_dir_is_read_at_call_time(monkeypatch, tmp_path):
    monkeypatch.setenv("EXPLAB_WORK", str(tmp_path / "first"))
    assert config.work_dir() == tmp_path / "first"

    monkeypatch.setenv("EXPLAB_WORK", str(tmp_path / "second"))
    assert config.work_dir() == tmp_path / "second"


def test_relative_work_dir_does_not_depend_on_current_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("EXPLAB_WORK", "data/work/example")
    monkeypatch.chdir(tmp_path)

    assert config.work_dir() == config.ROOT / "data" / "work" / "example"
