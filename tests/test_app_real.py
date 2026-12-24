"""The two pages about the published experiment and the method, run in process."""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from explab import config

ROOT = Path(__file__).resolve().parents[1]
HOME = str(ROOT / "app" / "Home.py")
RESULTS = ROOT / "reports" / "results"
REAL, METHOD = "app_pages/thi_nghiem_that.py", "app_pages/phuong_phap.py"
SECTIONS = ("Ba cách đo", "Nếu lệch là thật", "Đoạn không dùng được", "Gộp 8 đoạn", "Nhìn trộm")


def vn(value: float, decimals: int) -> str:
    return f"{float(value):,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def results(name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / f"{name}.csv", encoding="utf-8", dtype={"experiment_id": str})


def row(name: str, **where) -> pd.Series:
    table = results(name)
    for column, value in where.items():
        table = table[table[column] == value]
    return table.iloc[0]


def open_page(page: str, **query: str) -> AppTest:
    at = AppTest.from_file(HOME, default_timeout=60)
    for key, value in query.items():
        at.query_params[key] = value
    at.run()
    at.switch_page(page)
    at.run()
    assert not at.exception
    return at


def text_of(node) -> str:
    """Everything readable under a node: headings, paragraphs and table cells."""
    kind = getattr(node, "type", "")
    if kind == "table":
        frame = node.value
        return " | ".join([*map(str, frame.columns), *map(str, frame.to_numpy().ravel())])
    children = getattr(node, "children", None)
    if children:
        return "\n".join(text_of(child) for child in children.values())
    value = getattr(node, "value", None)
    return value if isinstance(value, str) and kind not in ("radio", "selectbox") else ""


def everything(at: AppTest) -> str:
    return text_of(at.main)


def split_by_flagged(node, flagged: list[str], outside: list[str]) -> None:
    """Separate the blocks keyed `a_*` or `verdict_*` (they carry effects of segment A)."""
    block_id = getattr(getattr(node, "proto", None), "id", "") or ""
    children = getattr(node, "children", None)
    if children and ("-a_" in block_id or "-verdict_" in block_id):
        flagged.append(text_of(node))
    elif children:
        for child in children.values():
            split_by_flagged(child, flagged, outside)
    else:
        outside.append(text_of(node))


def effect_numbers() -> list[str]:
    numbers = []
    for outcome in ("visit", "conversion"):
        r = row("b_effects", segment="A", outcome=outcome)
        numbers += [
            vn(100 * r.diff_t_minus_c, 3),
            vn(100 * r.diff_over_exposed_share, 2),
            vn(100 * r.naive, 2),
            f"{vn(r.naive_over_cace, 1)} lần",
        ]
    return numbers


def test_first_screen_answers_with_the_published_ratios():
    at = open_page(REAL)
    visit, conversion = (row("b_effects", segment="A", outcome=o) for o in ("visit", "conversion"))
    assert f"{vn(visit.naive_over_cace, 1)} lần (vào trang)" in at.header[0].value
    assert f"{vn(conversion.naive_over_cace, 1)} lần (chuyển đổi)" in at.header[0].value
    assert "lấy mẫu lại" in everything(at)
    assert "133" not in everything(at)


@pytest.mark.parametrize("section", SECTIONS)
def test_every_effect_of_segment_a_carries_the_flag_and_the_range(section):
    at = open_page(REAL, phan=section)
    assert not at.error and not at.warning
    flagged, outside = [], []
    split_by_flagged(at.main, flagged, outside)
    assert flagged
    for block in flagged:
        assert "không đạt tiêu chí λ" in block
        assert "Độ nhạy (không phải khoảng tin cậy)" in block
    loose = "\n".join(outside)
    for number in effect_numbers():
        assert number not in loose, number


def test_three_ways_match_the_results():
    at = open_page(REAL)
    table = at.table[0].value
    for column, outcome in (("Vào trang", "visit"), ("Chuyển đổi", "conversion")):
        r = row("b_effects", segment="A", outcome=outcome)
        cells = list(table[column])
        assert cells[0].startswith(vn(100 * r.diff_t_minus_c, 3))
        assert cells[2].startswith(vn(100 * r.diff_over_exposed_share, 2))
        assert cells[4].startswith(vn(100 * r.naive, 2))
        assert cells[5] == f"{vn(r.naive_over_cace, 1)} lần"
        # The published range spans both what-if tables.
        cace = pd.concat([results("b_sensitivity_control"), results("b_sensitivity_sampling")])
        cace = cace[cace.outcome == outcome].cace
        assert cells[3] == f"{vn(100 * cace.min(), 2)} đến {vn(100 * cace.max(), 2)}"
    assert len(at.get("plotly_chart")) == 2


def scenario_values(label: str, outcome: str) -> pd.Series:
    control = results("b_sensitivity_control")
    control = control[control.outcome == outcome]
    if label.startswith("Như đã đo"):
        return control[control["lambda"] == 1].iloc[0]
    number = label.rsplit("= ", 1)[1]
    if label.startswith("Nhóm chứng"):
        return control[[vn(v, 3) == number for v in control["lambda"]]].iloc[0]
    sampling = results("b_sensitivity_sampling")
    sampling = sampling[sampling.outcome == outcome]
    return sampling[[vn(v, 2) == number for v in sampling.weight_visit0]].iloc[0]


def test_every_scenario_shows_its_own_row():
    at = open_page(REAL, phan="Nếu lệch là thật")
    labels = list(at.radio(key="kichban").options)
    assert len(labels) == 7
    for label in labels:
        at.radio(key="kichban").set_value(label).run()
        assert not at.exception and not at.error
        table = at.table[0].value
        for column, outcome in (("Vào trang", "visit"), ("Chuyển đổi", "conversion")):
            expected = scenario_values(label, outcome)
            assert list(table[column]) == [
                vn(100 * expected.itt, 3),
                vn(100 * expected.cace, 2),
                f"{vn(expected.naive_over_cace, 1)} lần",
            ]
            assert expected.itt > 0 and expected.cace > 0  # the page says "still above 0"


def test_other_segments_are_differences_only():
    at = open_page(REAL, phan="Đoạn không dùng được")
    readings = set(results("b_effects").reading)
    flagged, outside = [], []
    split_by_flagged(at.main, flagged, outside)
    body = "\n".join(outside)
    body = body[body.index("Vì sao không dùng đoạn") :]
    for reading in readings:
        body = body.replace(reading, "")
    assert "hiệu quả" not in body and "CACE" not in body
    assert "giả thuyết" in body
    table = at.table[1].value
    for segment, cell in zip(table["Đoạn"], table["Vào trang (visit)"], strict=True):
        expected = row("b_effects", segment=segment, outcome="visit").diff_t_minus_c
        assert cell.startswith(vn(100 * expected, 3))
    lambdas = at.table[0].value
    assert (
        lambdas["λ [khoảng 99%]"].iloc[0].startswith(vn(row("a_lambda", segment="A")["lambda"], 3))
    )


def test_pooling_matches_the_results():
    text = everything(open_page(REAL, phan="Gộp 8 đoạn"))
    a = row("b_pooling", segment="A", outcome="visit")
    mixed = row("b_pooling", segment="B+C+D+H", outcome="visit")
    for number in (a.pooled_diff, a.diff_t_minus_c, mixed.weighted_contribution):
        assert vn(100 * number, 3) in text
    pooled_lin = row("b_adjustment", segment="ALL", outcome="visit", method="lin")
    assert vn(100 * pooled_lin.estimate, 3) in text


def test_peeking_numbers_and_every_asos_pair():
    at = open_page(REAL, phan="Nhìn trộm")
    text = everything(at)
    for outcome in ("visit", "conversion"):
        for rule in ("every_look_1_96", "obrien_fleming"):
            rate = row("c_aa", looks=14, rule=rule, outcome=outcome).false_alarm_rate
            assert f"{vn(100 * rate, 1)}%" in text
    summary = row("c_asos_summary", metric_id=1, subset="all")
    assert f"{summary.naive_lost} cặp từng có ý nghĩa rồi mất" in text
    assert f"{summary.obf_ever} cặp vượt biên" in text
    assert "không thể gọi đó là báo động giả" in text

    labels = list(at.selectbox(key="cap").options)
    assert len(labels) == summary.naive_lost
    pairs = results("c_asos_pairs")
    for label in labels:
        at.selectbox(key="cap").set_value(label).run()
        assert not at.exception and not at.error
        experiment, variant = label.split(", biến thể ")
        pair = pairs[
            (pairs.metric_id == 1)
            & (pairs.experiment_id == experiment)
            & (pairs.variant_id == int(variant))
        ].iloc[0]
        assert f"đến cuối z = {vn(pair.final_z, 2)}" in everything(at)


@pytest.mark.parametrize(
    "query",
    [
        {"phan": "<img src=x>"},
        {"phan": ""},
        {"phan": "Nếu lệch là thật", "kichban": "<img src=x>"},
        {"phan": "Nhìn trộm", "cap": "<img src=x>"},
    ],
)
def test_bad_links_fall_back_without_echoing(query):
    at = open_page(REAL, **query)
    assert at.header
    assert not at.error
    assert "không hợp lệ" in at.warning[0].value
    assert "<img" not in everything(at)


def test_method_page_shows_the_failures():
    at = open_page(METHOD)
    checks = results("validation_checks")
    graded = checks[checks.verdict.isin(["đạt", "không đạt"])]
    failed = graded[graded.verdict == "không đạt"]
    assert at.header[0].value.startswith(f"{len(failed)} trong {len(graded)}")
    text = everything(at)
    assert text.count("KHÔNG ĐẠT") == failed.group.nunique()
    assert "2/12 trường hợp không đạt" in text
    segment = row("validation_segments", segment="A")
    assert vn(segment.lambda_library, 3) in text
    for value in failed[failed.group == "diagnosis"].value.astype(float):
        assert f"{vn(100 * value, 1)}%" in text
    for licence in ("CC BY-NC-SA 4.0", "CC BY 4.0", "phi thương mại"):
        assert licence in text


@pytest.fixture
def published_copy(tmp_path, monkeypatch) -> Path:
    target = tmp_path / "published"
    shutil.copytree(config.PUBLISHED_DIR, target)
    monkeypatch.setattr(config, "PUBLISHED_DIR", target)
    return target


@pytest.mark.parametrize(
    ("page", "table", "query"),
    [
        (REAL, "b_effects", {}),
        (REAL, "a_lambda", {"phan": "Đoạn không dùng được"}),
        (REAL, "c_asos_looks", {"phan": "Nhìn trộm"}),
        (METHOD, "validation_checks", {}),
    ],
)
@pytest.mark.parametrize("damage", ["missing", "empty", "header only"])
def test_unusable_table_gives_a_message(published_copy, page, table, query, damage):
    path = published_copy / f"{table}.csv"
    if damage == "missing":
        path.unlink()
    elif damage == "empty":
        path.write_bytes(b"")
    else:
        path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
    at = open_page(page, **query)
    assert at.error and table in at.error[0].value


def test_missing_data_folder_gives_a_message(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PUBLISHED_DIR", tmp_path / "nothing")
    for page in (REAL, METHOD):
        assert "data/published" in open_page(page).error[0].value
