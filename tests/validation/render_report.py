"""Fill report_template.md with values from reports/results/validation_*.csv.

    uv run python tests/validation/render_report.py

Placeholders are {{CODE:format}} or {{CODE.column:format}}; `seg.A.column` reads the segment file.
"""

import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = HERE / "report_template.md"
REPORT = ROOT / "reports" / "validation.md"
RESULTS = ROOT / "reports" / "results"

PLACEHOLDER = re.compile(r"\{\{([^}:]+)(?::([a-z0-9]+))?\}\}")


def _read(name, key):
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return {line[key]: line for line in csv.DictReader(handle)}


def vietnamese(text):
    """1,234.5 -> 1.234,5."""
    return text.translate(str.maketrans(",.", ".,"))


def fmt(value, kind):
    if kind in (None, "text"):
        return value
    if kind == "vn":
        return value.replace(".", ",")
    number = float(value)
    if kind.startswith("pct"):
        return vietnamese(f"{100 * number:,.{kind[3:]}f}") + "%"
    if kind.startswith("f"):
        return vietnamese(f"{number:,.{kind[1:]}f}")
    if kind == "int":
        return vietnamese(f"{round(number):,}")
    if kind == "sci":
        return "0" if number == 0 else f"{number:.1e}".replace(".", ",")
    raise ValueError(f"unknown format {kind}")


def summary(checks, what, prefix):
    """Aggregate over rows with a threshold whose code starts with `prefix` (ALL = every row)."""
    rows = [
        r
        for code, r in checks.items()
        if (prefix == "ALL" or code.startswith(prefix)) and r["verdict"] != "ghi nhận"
    ]
    failed = sum(r["verdict"] != "đạt" for r in rows)
    if what == "count":
        return str(len(rows))
    if what == "verdict":
        return "đạt" if not failed else f"không đạt ({failed}/{len(rows)} phép kiểm)"
    pick = min if what == "min" else max
    return str(pick(float(r["value"]) for r in rows))


def render():
    checks = _read("validation_checks.csv", "code")
    segments = _read("validation_segments.csv", "segment")

    def fill(match):
        key, kind = match.group(1).strip(), match.group(2)
        parts = key.split(".")
        if parts[0] in ("min", "max", "count", "verdict"):
            return fmt(summary(checks, parts[0], parts[1]), kind)
        if parts[0] == "seg":
            return fmt(segments[parts[1]][parts[2]], kind)
        column = parts[1] if len(parts) > 1 else "value"
        return fmt(checks[parts[0]][column], kind)

    return PLACEHOLDER.sub(fill, TEMPLATE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    REPORT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
