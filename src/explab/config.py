"""Project locations.

The package is installed in editable mode, so the repository root is found
relative to this file: <root>/src/explab/config.py.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT / "data" / "raw"
INTERIM_DIR = ROOT / "data" / "interim"
PUBLISHED_DIR = ROOT / "data" / "published"
RESULTS_DIR = ROOT / "reports" / "results"

WORK_ENV_VAR = "EXPLAB_WORK"


def work_dir() -> Path:
    """Return the working directory, `EXPLAB_WORK` or `data/interim`.

    Read on every call so the variable can change after import. A relative value
    is resolved against the repository root, not the current directory.
    """
    value = os.environ.get(WORK_ENV_VAR)
    return ROOT / value if value else INTERIM_DIR
