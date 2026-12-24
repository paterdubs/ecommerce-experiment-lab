"""Shared paths and small helpers of the independent number audit.

Every script here recomputes numbers from the raw data (or from the GA4 extract) with its
own numpy/scipy code and writes aggregates to `reports/audit/out/`. Nothing imports the
project's statistics package or its analysis scripts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
WORK = Path(os.environ.get("EXPLAB_WORK") or ROOT / "data" / "work" / "audit")
if not WORK.is_absolute():
    WORK = ROOT / WORK


def _plain(value):
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    return value


def save(name: str, data) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(_plain(data), handle, ensure_ascii=False, indent=1)
        handle.write("\n")


def load(name: str):
    with open(OUT / f"{name}.json", encoding="utf-8") as handle:
        return json.load(handle)
