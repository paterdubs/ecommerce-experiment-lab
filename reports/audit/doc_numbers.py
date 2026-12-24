"""List every number written in the published documents and look for it in the result tables.

A hit only says that some table cell rounds to the written number. It is strong evidence
for numbers with four or more significant digits and weak evidence for short ones, so the
output keeps the number of significant digits and the number of distinct source columns.
Numbers without any hit were read one by one; `reviewed` holds what each of them is and
the value obtained for it from the other audit scripts.
"""

from __future__ import annotations

import bisect
import math
import re

import pandas as pd
from common import OUT, ROOT, load
from scipy.stats import norm

DOCS = [
    "README.md",
    "README.en.md",
    "docs/METHODS.md",
    "docs/SYSTEM_DESIGN.md",
    "reports/recommendations.md",
    "reports/experiment_design.md",
    "reports/trustworthiness.md",
    "reports/validation.md",
    "reports/results/notes_effects.md",
    "reports/results/notes_funnel.md",
    "reports/results/notes_peeking.md",
]
# the three per-cell grids are left out: they are so dense that any short number hits them
DENSE = {"a_label_sampling_grid", "c_asos_looks", "c_asos_pairs"}
SECTIONS = ("4", "7", "9")  # measured numbers of the design document
TOKEN = re.compile(r"(?<![\w.,/-])\d+(?:[.,]\d+)*(?![\w])")


def parse(token: str, english: bool) -> tuple[float, int, int]:
    """Value, decimal places and significant digits of a written number."""
    thousands, decimal = (",", ".") if english else (".", ",")
    grouped = re.fullmatch(rf"\d{{1,3}}(\{thousands}\d{{3}})+(\{decimal}\d+)?", token)
    if not grouped and token.count(thousands) == 1 and decimal not in token:
        # a lone "thousands" mark that does not group three digits is a decimal mark
        token = token.replace(thousands, decimal)
    plain = token.replace(thousands, "").replace(decimal, ".")
    places = len(plain.split(".")[1]) if "." in plain else 0
    digits = plain.replace(".", "").lstrip("0")
    if places == 0:
        digits = digits.rstrip("0")
    return float(plain), places, max(len(digits), 1)


def pool() -> tuple[list[float], list[str]]:
    pairs = []
    for folder in ("reports/results", "data/published"):
        for path in sorted((ROOT / folder).glob("*.csv")):
            if path.stem in DENSE:
                continue
            frame = pd.read_csv(path)
            for column in frame.columns:
                values = pd.to_numeric(frame[column], errors="coerce").dropna().abs().unique()
                source = f"{path.stem}.{column}"
                pairs += [(float(v) * scale, source) for v in values for scale in (1, 100)]
    pairs.sort()
    return [p[0] for p in pairs], [p[1] for p in pairs]


def reviewed() -> dict[float, tuple[float | None, str]]:
    """Written value -> (value recomputed by this audit, what the number is)."""
    base, asos, ga4 = load("criteo_base"), load("asos"), load("ga4_totals")
    table = load("sequential")["table_7_3"]
    found: dict[float, tuple[float | None, str]] = {
        13_979_592: (base["rows"], "khớp: số dòng Criteo"),
        13.98: (base["rows"] / 1e6, "khớp: số dòng Criteo, đơn vị triệu"),
        656_929: (base["visit"], "khớp: tổng visit"),
        40_774: (base["conversion"], "khớp: tổng conversion"),
        12_720_047: (base["distinct_rows"], "khớp: số dòng khác nhau"),
        24_153: (asos["rows"], "khớp: số dòng ASOS"),
        788: (asos["bad_rows"], "khớp: dòng phương sai trống hoặc bằng 0"),
        20_224: (ga4["users_multi_clear_source"], "khớp: GA4, truy vấn riêng"),
        10_584: (ga4["sessions"] - ga4["session_ids_alone"], "khớp: GA4, truy vấn riêng"),
        79.9: (100 * table["single_look"]["power"], "trong sai số mô phỏng (mục 7.3)"),
        69.6: (100 * table["pocock"]["power"], "trong sai số mô phỏng (mục 7.3)"),
        1187: (None, "khớp: đếm bằng pytest trên bản clone sạch"),
        1_000_000: (None, "tham số: số lượt mô phỏng của lần kiểm này"),
        98.67: (None, "khớp: độ phủ mã đo trên bản clone sạch, bằng mã của dự án"),
        99.53: (None, "khớp: độ phủ mã đo trên bản clone sạch, bằng mã của dự án"),
        311: (None, "khớp: cỡ tệp Criteo"),
        3.12: (None, "khớp: requires-python trong pyproject.toml"),
        5000: (None, "tham số: cửa sổ tính trung bình f0"),
        8000: (None, "không kiểm: tham số cấu hình mô phỏng của bộ kiểm chứng"),
        10000: (None, "không kiểm: tham số cấu hình mô phỏng của bộ kiểm chứng"),
        94.5: (None, "ngưỡng đặt trước, không phải số đo"),
        95.5: (None, "ngưỡng đặt trước, không phải số đo"),
    }
    for year in (1969, 2003, 2005, 2013, 2020, 2021, 2026):
        found[year] = (None, "năm (tài liệu trích dẫn hoặc giai đoạn dữ liệu)")
    for segment, last_row in zip("ABCDEFGH", base["segment_last_rows"], strict=True):
        found.setdefault(last_row, (last_row, f"khớp: dòng cuối đoạn {segment}"))
    # sample size example of the design document: baseline 2.236 %, two equal arms
    z = (norm.ppf(0.975) + norm.ppf(0.8)) ** 2
    for written, lift in ((71_981, 0.10), (281_239, 0.05)):
        p, q = 0.02236, 0.02236 * (1 + lift)
        size = math.ceil(z * (p * (1 - p) + q * (1 - q)) / (q - p) ** 2)
        found[written] = (size, "khớp: tính lại theo công thức cỡ mẫu")
    return found


def lines_of(doc: str):
    """(line number, text) of the parts of a document that carry published numbers."""
    wanted = True
    fenced = False
    for number, line in enumerate((ROOT / doc).read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("```"):
            fenced = not fenced
        if doc.endswith("SYSTEM_DESIGN.md") and line.startswith("## "):
            wanted = line.split()[1].rstrip(".") in SECTIONS
        if wanted and not fenced:
            # headings numbers, link targets and inline code are not results
            text = re.sub(r"^#+\s+[\d.]+", "", line)
            text = re.sub(r"\]\([^)]*\)|`[^`]*`|https?://\S+|§\s?[\d.]+", " ", text)
            yield number, text


def main() -> None:
    values, sources = pool()
    by_hand = reviewed()
    rows = []
    for doc in DOCS:
        english = doc.endswith(".en.md")
        for number, text in lines_of(doc):
            for match in TOKEN.finditer(text):
                value, places, digits = parse(match.group(), english)
                half = 0.5 * 10**-places * (1 + 1e-9)
                low = bisect.bisect_left(values, value - half)
                high = bisect.bisect_right(values, value + half)
                hits = sorted(set(sources[low:high]))
                recomputed, note = by_hand.get(value, (None, "")) if not hits else (None, "")
                rows.append(
                    {
                        "file": doc,
                        "line": number,
                        "written": match.group(),
                        "significant_digits": digits,
                        "source_columns": len(hits),
                        "example_source": hits[0] if hits else "",
                        "recomputed": recomputed,
                        "note": "có trong bảng kết quả" if hits else note,
                    }
                )
    table = pd.DataFrame(rows)
    table.to_csv(OUT / "doc_numbers.csv", index=False, lineterminator="\n")
    table["kind"] = "no hit"
    table.loc[table.source_columns > 0, "kind"] = "hit, 3 digits or fewer"
    table.loc[(table.source_columns > 0) & (table.significant_digits >= 4), "kind"] = (
        "hit, 4 digits or more"
    )
    print(table.groupby(["file", "kind"]).size().unstack(fill_value=0).to_string())
    missing = table[table.source_columns == 0]
    print(f"{len(table)} numbers, {len(missing)} without a hit")
    print(missing.note.str.split(":").str[0].value_counts().to_string())
    missing = missing[missing.note == ""]
    print(f"not explained: {len(missing)}")
    for doc, part in missing.groupby("file", sort=False):
        print(f"\n== {doc}")
        print("  ".join(f"{r.line}:{r.written}" for r in part.itertuples()))


if __name__ == "__main__":
    main()
