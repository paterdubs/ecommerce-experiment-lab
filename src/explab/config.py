"""Project locations.

The package is installed in editable mode, so the repository root is found
relative to this file: <root>/src/explab/config.py.
"""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT / "data" / "raw"
INTERIM_DIR = ROOT / "data" / "interim"
PUBLISHED_DIR = ROOT / "data" / "published"
RESULTS_DIR = ROOT / "reports" / "results"

WORK_ENV_VAR = "EXPLAB_WORK"


@dataclass(frozen=True)
class DataSource:
    """A raw file, where it comes from and the checksum that identifies it."""

    name: str
    url: str
    sha256: str
    path: Path


# The commit is pinned so that a later upload cannot change the data.
_CRITEO_COMMIT = "2424920019e49d52d72c13ac1143ec5d53af276b"
_CRITEO_FILE = "criteo-research-uplift-v2.1.csv.gz"

CRITEO = DataSource(
    name="Criteo",
    url=(
        "https://huggingface.co/datasets/criteo/criteo-uplift/resolve/"
        f"{_CRITEO_COMMIT}/{_CRITEO_FILE}"
    ),
    sha256="2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc",
    path=RAW_DIR / "criteo" / _CRITEO_FILE,
)
ASOS = DataSource(
    name="ASOS",
    url="https://files.osf.io/v1/resources/64jsb/providers/osfstorage/61295e4185c905012b6e00fe",
    sha256="aa0cc3f8304fac545f232ec0bc363373f932919f6e72e28908958bc10651ce22",
    path=RAW_DIR / "asos" / "asos_digital_experiments_dataset.csv",
)
SOURCES = (CRITEO, ASOS)


def work_dir() -> Path:
    """Return the working directory, `EXPLAB_WORK` or `data/interim`.

    Read on every call so the variable can change after import. A relative value
    is resolved against the repository root, not the current directory.
    """
    value = os.environ.get(WORK_ENV_VAR)
    return ROOT / value if value else INTERIM_DIR
