"""The web pages, run in process with Streamlit's test runner."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from explab import config
from explab.decision import decide

HOME = str(Path(__file__).resolve().parents[1] / "app" / "Home.py")
PAGES = {
    "ket_luan": None,
    "co_mau": "app_pages/co_mau.py",
    "nhin_tron": "app_pages/nhin_tron.py",
    "thi_nghiem_that": "app_pages/thi_nghiem_that.py",
    "pheu": "app_pages/pheu.py",
    "phuong_phap": "app_pages/phuong_phap.py",
}


def open_page(name: str, **query: str) -> AppTest:
    at = AppTest.from_file(HOME, default_timeout=30)
    for key, value in query.items():
        at.query_params[key] = value
    if PAGES[name]:
        at.run()
        at.switch_page(PAGES[name])
    at.run()
    assert not at.exception
    return at


def headline(at: AppTest) -> str:
    return at.header[0].value


def error_text(at: AppTest) -> str:
    assert at.error, "expected an error message"
    assert not at.header, "no conclusion may be shown next to an input error"
    return at.error[0].value


@pytest.mark.parametrize("name", PAGES)
def test_page_opens_with_a_conclusion(name):
    at = open_page(name)
    assert headline(at)
    assert not at.error


def test_example_matches_decide_and_is_labelled_assumed():
    at = open_page("ket_luan")
    expected = decide(
        control_conversions=1792,
        control_users=80_000,
        treatment_conversions=2096,
        treatment_users=80_000,
        relative_mde=0.10,
    )
    assert headline(at) == expected.headline
    assert any("giả định" in m.value for m in at.markdown)


@pytest.mark.parametrize(
    ("query", "counts"),
    [
        ({"t_conv": "1.700"}, (1792, 80_000, 1700, 80_000)),
        ({"t_conv": "1500"}, (1792, 80_000, 1500, 80_000)),
        ({"t_users": "90 000"}, (1792, 80_000, 2096, 90_000)),
        ({"c_users": "80,000", "c_conv": "5", "t_conv": "6"}, (5, 80_000, 6, 80_000)),
    ],
)
def test_shared_link_matches_decide(query, counts):
    at = open_page("ket_luan", **query)
    expected = decide(
        control_conversions=counts[0],
        control_users=counts[1],
        treatment_conversions=counts[2],
        treatment_users=counts[3],
        relative_mde=0.10,
    )
    assert headline(at) == expected.headline
    shown = {w.value for w in at.warning}
    assert {n.text for n in expected.notes if n.prominent} <= shown


def test_points_unit_and_repeated_looks_match_decide():
    at = open_page(
        "ket_luan", unit="điểm %", mde="0,2", peeked="true", looks="4", max_users="320.000"
    )
    expected = decide(
        control_conversions=1792,
        control_users=80_000,
        treatment_conversions=2096,
        treatment_users=80_000,
        absolute_mde=0.002,
        information_fractions=[0.125, 0.25, 0.375, 0.5],
    )
    assert headline(at) == expected.headline


def test_typing_updates_the_conclusion():
    at = open_page("ket_luan")
    at.text_input(key="t_conv").set_value("1.500").run()
    assert not at.exception
    assert "Không tung" in headline(at)


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ({"c_conv": "90000"}, "không được lớn hơn"),
        ({"c_users": "0"}, "từ 1 trở lên"),
        ({"c_users": "-5"}, "không được âm"),
        ({"t_conv": "abc"}, "số nguyên"),
        ({"t_conv": "12,5"}, "số nguyên"),
        ({"c_users": ""}, "Hãy nhập"),
        ({"c_users": "9" * 24}, "lớn quá mức"),
        ({"mde": "0"}, "khoảng"),
        ({"share": "0"}, "khoảng"),
        ({"share": "100"}, "khoảng"),
        ({"peeked": "true", "max_users": "1000"}, "cỡ mẫu tối đa"),
        ({"peeked": "true", "looks": "101"}, "không được quá"),
    ],
)
def test_bad_input_on_conclusion_page(query, message):
    assert message in error_text(open_page("ket_luan", **query))


def test_hostile_text_is_not_echoed():
    at = open_page("ket_luan", c_users="<img src=x>")
    assert "<img" not in error_text(at)
    assert not any("<img" in m.value for m in at.markdown)


def test_bad_choice_in_link_falls_back_with_a_message():
    at = open_page("ket_luan", unit="xyz", peeked="maybe")
    assert headline(at)
    assert "không hợp lệ" in at.warning[0].value


def test_sample_ratio_mismatch_hides_the_effect():
    at = open_page("ket_luan", t_users="90.000")
    assert "Không dùng" in headline(at)
    assert not any("Chênh" in m.label for m in at.metric)


@pytest.mark.parametrize(("lift", "per_group"), [("10", "71.981"), ("5", "281.239")])
def test_reference_sample_sizes(lift, per_group):
    at = open_page("co_mau", lift=lift)
    assert any(f"{per_group} mỗi nhóm" in m.value for m in at.markdown)


def test_sample_size_in_whole_weeks_and_with_looks():
    assert "143.962 người, chạy 3 tuần" in headline(open_page("co_mau"))
    at = open_page("co_mau", p_peek="true", p_looks="5")
    assert "147.521 người" in headline(at) or "147.520 người" in headline(at)
    assert "tối đa" in at.info[0].value


def test_points_unit_on_sample_size_page():
    at = open_page("co_mau", p_unit="điểm %", lift="0,2236")
    assert "143.962" in headline(at)


@pytest.mark.parametrize(
    "query",
    [
        {"base": "0"},
        {"base": "100"},
        {"base": "abc"},
        {"base": ""},
        {"lift": "-1"},
        {"split": "100"},
        {"daily": "0"},
        {"base": "60", "lift": "100"},
        {"p_peek": "true", "p_looks": "500"},
    ],
)
def test_bad_input_on_sample_size_page(query):
    assert error_text(open_page("co_mau", **query))


@pytest.mark.parametrize(("looks", "fixed"), [(7, 16.5), (14, 22.1), (28, 27.5)])
def test_peeking_rates(looks, fixed):
    at = open_page("nhin_tron", k=str(looks))
    naive, sequential = (float(m.value.rstrip("%").replace(",", ".")) for m in at.metric)
    assert naive == pytest.approx(fixed, abs=0.5)
    assert sequential == pytest.approx(5.0, abs=0.3)


def test_one_look_and_bad_look_count():
    assert "một lần" in headline(open_page("nhin_tron", k="1"))
    at = open_page("nhin_tron", k="999")
    assert "không hợp lệ" in at.warning[0].value
    assert "14 lần" in headline(at)


def texts(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


@pytest.mark.parametrize(
    ("name", "purpose"),
    [
        ("ket_luan", "có nên tung bản mới không"),
        ("co_mau", "cần bao nhiêu người và chạy bao lâu"),
        ("nhin_tron", "xem kết quả giữa chừng"),
        ("thi_nghiem_that", "đo cách nào thì đúng"),
        ("pheu", "người dùng rời đi ở bước nào"),
        ("phuong_phap", "đã kiểm ra sao"),
    ],
)
def test_each_page_says_what_it_does(name, purpose):
    assert purpose in texts(open_page(name))


@pytest.mark.parametrize("name", PAGES)
def test_links_to_the_other_pages(name):
    at = open_page(name)
    titles = {
        "ket_luan": "Kết luận thí nghiệm",
        "co_mau": "Cần bao nhiêu người",
        "nhin_tron": "Nhìn trộm",
        "thi_nghiem_that": "Thí nghiệm thật",
        "pheu": "Phễu mua hàng",
        "phuong_phap": "Phương pháp và giới hạn",
    }
    expected = [title for key, title in titles.items() if key != name]
    assert [link.proto.label for link in at.get("page_link")] == expected


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ({"looks": "61"}, "không được quá 60"),
        ({"looks": "100"}, "không được quá 60"),
        ({"looks": "28", "max_users": "480.000"}, "hơn 60 lần xem"),
        ({"looks": "1", "max_users": "16.000.000"}, "hơn 60 lần xem"),
    ],
)
def test_too_many_looks_to_compute_quickly(query, message):
    assert message in error_text(open_page("ket_luan", peeked="true", **query))


def test_twenty_eight_looks_are_accepted():
    at = open_page("ket_luan", peeked="true", looks="28", max_users="320.000")
    assert headline(at)
    assert not at.error


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ({"base": "0,001", "lift": "0,001", "daily": "1"}, "cần hơn 10 tỷ người"),
        ({"daily": "10"}, "phải chạy hơn 10 năm"),
    ],
)
def test_impossible_plan_prints_no_huge_number(query, reason):
    at = open_page("co_mau", **query)
    assert headline(at) == f"Không khả thi: {reason}."
    assert not at.metric
    assert "31.395" not in texts(at)


def test_nearly_equal_rates_are_told_apart():
    at = open_page("co_mau", base="0,001", lift="0,001", daily="1")
    assert "từ 0,00100000% lên 0,00100001%" in texts(at)


def test_example_label_on_sample_size_page():
    label = "Ví dụ với số giả định"
    assert label in texts(open_page("co_mau"))
    assert label not in texts(open_page("co_mau", lift="12"))


# --- the funnel page ---------------------------------------------------------------------


def test_funnel_conclusion_shows_the_chosen_step_and_the_bigger_one():
    at = open_page("pheu")
    assert headline(at) == (
        "Nên thử ở bước xem → thêm giỏ: chỉ 26,3% phiên đi tiếp, mất 40.025 phiên."
    )
    words = texts(at)
    assert "vào trang → xem sản phẩm mất nhiều hơn (213.043 phiên)" in words
    assert "không chọn vì" in words
    assert "26/11/2020–31/01/2021" in words and "không được ghi" in words
    assert "không phải quan hệ nhân quả" in words
    assert "n = 44.217 người" in words and "[25,9; 26,7]%" in words
    assert "n = 207.629 người" in at.subheader[0].value


@pytest.mark.parametrize(
    ("query", "title", "sentence"),
    [
        ({"theo": "Thiết bị"}, "Điện thoại:", "Chưa đủ bằng chứng là điện thoại khác máy tính bàn"),
        ({"theo": "Thiết bị", "tb": "Máy tính bàn"}, "Máy tính bàn:", "là nhóm mốc"),
        (
            {"theo": "Kênh", "kenh": "shop.googlemerchandisestore.com / referral"},
            "Kênh shop.googlemerchandisestore.com / referral:",
            "cao hơn kênh google / organic 5,4 điểm %",
        ),
        (
            {"theo": "Kênh", "kenh": "unknown"},
            "Kênh không rõ (unknown):",
            "cao hơn kênh google / organic 2,9 điểm %",
        ),
    ],
)
def test_funnel_filters(query, title, sentence):
    at = open_page("pheu", **query)
    assert headline(at).startswith(title)
    assert sentence in texts(at)
    assert "(đang xem)**" in texts(at)
    assert not at.warning[0].value.startswith("Đường dẫn")


def test_channel_view_says_what_the_channel_is():
    at = open_page("pheu", theo="Kênh")
    assert any("Kênh ghi ở `traffic_source`" in box.value for box in at.info)
    assert "ô ghép thiết bị × kênh có số phiên nhưng không có phân phối theo người" in texts(at)


def test_bad_funnel_link_falls_back_without_echoing_it():
    at = open_page("pheu", theo="<img src=x>", tb="9", kenh="zzz", nen="abc")
    assert headline(at).startswith("Nên thử")
    assert "không hợp lệ (theo, tb, kenh, nen)" in at.warning[0].value
    assert not any("<img" in box.value for box in [*at.warning, *at.markdown])


def published_sample_size(metric: str, scenario: str) -> dict:
    """The 10% row for people who viewed a product, as `reports/results/` has it."""
    with (config.RESULTS_DIR / "d_sample_size.csv").open(encoding="utf-8", newline="") as handle:
        return next(
            row
            for row in csv.DictReader(handle)
            if (row["metric"], row["scenario"], row["step_name"], row["relative_mde"])
            == (metric, scenario, "view_item", "0.1")
        )


@pytest.mark.parametrize(
    ("choice", "metric", "scenario", "words"),
    [
        ("Thêm giỏ, cả kỳ", "next_step", "all", "thêm giỏ, tính theo người, nền cả kỳ"),
        (
            "Mua trong 14 ngày, cả kỳ",
            "purchase_14d",
            "all",
            "mua trong 14 ngày, tính theo người, nền cả kỳ",
        ),
        (
            "Mua trong 14 ngày, tháng 1",
            "purchase_14d",
            "january",
            "mua trong 14 ngày, tính theo người, nền tháng 1",
        ),
    ],
)
def test_button_carries_the_baseline_to_the_sample_size_page(choice, metric, scenario, words):
    at = open_page("pheu", nen=choice)
    assert "người mới xem sản phẩm mỗi ngày" in texts(at)
    assert at.button[0].label.startswith("Mang ")
    at.button[0].click().run()
    assert not at.exception

    expected = published_sample_size(metric, scenario)
    total = f"{int(expected['total_users']):,}".replace(",", ".")
    assert headline(at).startswith(f"Cần {total} người, chạy {expected['enrolment_weeks']} tuần")
    assert f"({words})" in headline(at)
    assert ("cộng 2 tuần theo dõi" in headline(at)) == (metric == "purchase_14d")
    note = at.info[0].value
    assert "phễu GA4" in note and "Cách tính số tuần" in note and words.split(",")[-1] in note
    assert ("experiment_design.md" in note) == (metric == "next_step")


def test_the_button_says_which_way_the_season_bends_the_length():
    assert "ngắn hơn nền tháng 1" in open_page("pheu").warning[0].value
    january = open_page("pheu", nen="Mua trong 14 ngày, tháng 1")
    assert any("dài hơn so với nền cả kỳ" in box.value for box in january.info)


def test_source_note_disappears_once_the_baseline_is_changed():
    at = open_page("co_mau", base="26,68657", daily="660", nguon="ga4-gio")
    assert "phễu GA4" in at.info[0].value
    at.text_input(key="base").set_value("3").run()
    assert not at.exception
    assert not at.info
    assert "nền" not in headline(at)


def test_unknown_source_in_the_link_is_reported_not_echoed():
    at = open_page("co_mau", nguon="<b>x</b>")
    assert "không hợp lệ (nguon)" in at.warning[0].value
    assert "<b>" not in at.warning[0].value


@pytest.fixture
def without_funnel_tables(tmp_path, monkeypatch):
    """A copy of the published folder with the funnel tables gone; the real one stays put."""
    directory = tmp_path / "published"
    shutil.copytree(config.PUBLISHED_DIR, directory)
    removed = list(directory.glob("d_*.csv"))
    assert removed
    for path in removed:
        path.unlink()
    monkeypatch.setattr(config, "PUBLISHED_DIR", directory)
    return directory


def test_funnel_page_says_the_data_is_missing(without_funnel_tables):
    message = error_text(open_page("pheu"))
    assert "phễu" in message and "Các trang khác vẫn dùng được" in message


@pytest.mark.parametrize("name", [name for name in PAGES if name != "pheu"])
def test_other_pages_run_without_the_funnel_data(without_funnel_tables, name):
    at = open_page(name)
    assert headline(at)
    assert not at.error


def test_sample_size_page_ignores_a_source_it_cannot_read(without_funnel_tables):
    at = open_page("co_mau", base="26,68657", daily="660", nguon="ga4-gio")
    assert "8.884" in headline(at)
    assert not at.info and not at.error


def test_damaged_funnel_table_gives_a_message(tmp_path, monkeypatch):
    directory = tmp_path / "published"
    shutil.copytree(config.PUBLISHED_DIR, directory)
    path = directory / "d_dropoff.csv"
    path.write_text(path.read_text("utf-8").splitlines()[0] + "\n", encoding="utf-8")
    monkeypatch.setattr(config, "PUBLISHED_DIR", directory)
    assert "thiếu hoặc hỏng" in error_text(open_page("pheu"))


def test_method_page_describes_the_funnel_data():
    words = texts(open_page("phuong_phap"))
    assert "ga4_obfuscated_sample_ecommerce" in words and "chưa xác minh" in words
    assert "chưa có" not in words
