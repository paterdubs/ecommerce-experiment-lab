"""Write the three self-made fixtures next to this file (standard library only).

Every value here is invented. The layouts copy the Criteo CSV, the ASOS CSV and the
GA4 BigQuery export so that the real code paths can read them. `expected.json` is
worked out by hand (see README.md) and is deliberately not produced by this script.

    uv run --no-sync python tests/fixtures/make_fixtures.py
"""

import gzip
import io
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------- Criteo

# Per feature: base value of an "unexposable" person in segments 1, 2, 3, then the
# shift for a person who sees the ad when targeted. All values are binary fractions,
# so every sum is exact in floating point.
FEATURES = [
    ((20, 12, 16), 4),
    ((10, 14, 12), 2),
    ((9, 8, 8.5), -0.5),
    ((4, 2, 3), -1),
    ((10, 11, 10.5), 0),
    ((4, 5, 4.5), 1),
    ((-4, -6, -5), -4),
    ((5, 5, 5), 0),
    ((4, 3.5, 3.75), -0.125),
    ((16, 24, 20), 8),
    ((5.5, 6, 5.75), 0.25),
    ((-0.25, -0.125, -0.1875), -0.0625),
]

# (segment, treatment, rows, rows of the "would see the ad" type) in file order.
# Runs 2 and 3 are both control rows, so one segment boundary falls inside a block.
RUNS = [
    (1, 1, 1050, 210),
    (1, 0, 185, 37),
    (2, 0, 120, 0),  # no such people: the broken control group
    (2, 1, 680, 170),
    (3, 0, 90, 9),
    (3, 1, 510, 51),
]

# (segment, treatment, would_see) -> (rows with visit = 1, rows with conversion = 1)
OUTCOMES = {
    (1, 1, 1): (126, 42),
    (1, 1, 0): (126, 21),
    (1, 0, 1): (15, 3),
    (1, 0, 0): (22, 2),
    (2, 1, 1): (102, 17),
    (2, 1, 0): (51, 5),
    (2, 0, 0): (12, 1),
    (3, 1, 1): (26, 9),
    (3, 1, 0): (42, 8),
    (3, 0, 1): (2, 1),
    (3, 0, 0): (7, 1),
}

# (segment, treatment, would_see) -> pair indices that repeat the first pair of the range.
DUPLICATED_PAIRS = {
    (1, 1, 0): range(200, 210),
    (2, 0, 0): range(30, 35),
}


def criteo_cell_rows(key: tuple[int, int, int], count: int, rng: random.Random) -> list[list]:
    """Rows of one (segment, treatment, type) cell, whose noise sums to exactly zero.

    Rows come in pairs (+e, -e); an odd cell ends with one row without noise. f0 has
    no noise, f1 has +-1, f2 has a pair-specific step that keeps rows distinct.
    """
    segment, treatment, would_see = key
    visits, conversions = OUTCOMES[key]
    repeated = DUPLICATED_PAIRS.get(key, range(0))
    noises: list[list[float]] = []
    for pair in range(count // 2):
        fresh = [0.0, 1.0, (pair + 1) / 1024] + [rng.randint(1, 32) / 64 for _ in range(9)]
        noises.append(noises[repeated[0]] if pair in repeated[1:] else fresh)

    rows = []
    for index in range(count):
        pair, odd_one = index // 2, index == count - 1 and count % 2 == 1
        sign = 0 if odd_one else (1 if index % 2 == 0 else -1)
        noise = [0.0] * 12 if odd_one else noises[pair]
        features = [
            float(base[segment - 1] + shift * would_see + sign * noise[j])
            for j, (base, shift) in enumerate(FEATURES)
        ]
        visit = int(index < visits)
        conversion = int(index < conversions)
        exposure = int(treatment == 1 and would_see == 1)
        rows.append(features + [treatment, conversion, visit, exposure])
    return rows


def write_criteo(path: Path) -> None:
    rng = random.Random(20201101)
    lines = [
        ",".join([f"f{j}" for j in range(12)] + ["treatment", "conversion", "visit", "exposure"])
    ]
    for segment, treatment, size, seers in RUNS:
        cells = {
            flag: iter(criteo_cell_rows((segment, treatment, flag), count, rng))
            for flag, count in ((1, seers), (0, size - seers))
            if count
        }
        for i in range(size):
            # Spread the two types evenly through the run.
            flag = int((i + 1) * seers // size > i * seers // size)
            lines.append(",".join(repr(value) for value in next(cells[flag])))

    buffer = io.BytesIO()
    # No file name and no time stamp in the header: the bytes do not depend on the run.
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0) as stream:
        stream.write(("\n".join(lines) + "\n").encode("utf-8"))
    path.write_bytes(buffer.getvalue())


# ------------------------------------------------------------------------------- ASOS

ASOS_HEADER = (
    "experiment_id,variant_id,metric_id,time_since_start,count_c,count_t,"
    "mean_c,mean_t,variance_c,variance_t"
)


def binary(experiment, variant, time, count_c, count_t, mean_c, mean_t) -> tuple:
    """A row of metric 1, whose variance is p(1 - p)."""
    return (
        experiment,
        variant,
        1,
        time,
        count_c,
        count_t,
        mean_c,
        mean_t,
        mean_c * (1 - mean_c),
        mean_t * (1 - mean_t),
    )


def asos_rows() -> list[tuple]:
    rows = []
    # fix001: significant at the second and third look, not at the last one.
    for time, count, mean_t in (
        (1.0, 1000, 0.12),
        (2.0, 4000, 0.12),
        (3.0, 9000, 0.111),
        (4.0, 16000, 0.105),
    ):
        rows.append(binary("fix001", 1, time, count, count, 0.1, mean_t))
        for metric, mean, variance in ((2, 0.8, 2.5), (3, 2.1, 30.0), (4, 12.5, 2400.0)):
            rows.append(
                (
                    "fix001",
                    1,
                    metric,
                    time,
                    count,
                    count,
                    mean,
                    mean * 1.01,
                    variance,
                    variance * 1.02,
                )
            )
    # fix002: two variants sharing one control group.
    for variant, time, count_c, count_t, mean_t in (
        (1, 1.0, 2500, 2520, 0.202),
        (1, 2.0, 5000, 5040, 0.202),
        (2, 1.0, 2500, 2480, 0.21),
        (2, 2.0, 5000, 4960, 0.23),
    ):
        rows.append(binary("fix002", variant, time, count_c, count_t, 0.2, mean_t))
        rows.append(("fix002", variant, 2, time, count_c, count_t, 0.9, 0.92, 3.1, 3.2))
    # fix003: a split far from 50/50.
    for time, count_c, count_t in ((1.0, 5250, 4750), (2.0, 10500, 9500)):
        rows.append(binary("fix003", 1, time, count_c, count_t, 0.05, 0.0505))
    # fix004: empty first look, then blank and zero variances.
    for metric in (1, 2, 3, 4):
        rows.append(("fix004", 1, metric, 0.5, 0, 0, 0.0, 0.0, 0.0, 0.0))
    rows.append(binary("fix004", 1, 1.0, 400, 400, 0.1, 0.11))
    rows.append(("fix004", 1, 2, 1.0, 400, 400, 0.7, 0.75, "", ""))
    rows.append(("fix004", 1, 3, 1.0, 400, 400, 1.9, 2.0, 25.0, ""))
    rows.append(("fix004", 1, 4, 1.0, 400, 400, 0.0, 11.0, 0.0, 1900.0))
    rows.append(binary("fix004", 1, 2.0, 900, 880, 0.1, 0.1125))
    for metric, mean, variance in ((2, 0.8, 2.4), (3, 2.0, 28.0), (4, 11.5, 2100.0)):
        rows.append(
            ("fix004", 1, metric, 2.0, 900, 880, mean, mean * 1.01, variance, variance * 1.02)
        )
    return rows


def write_asos(path: Path) -> None:
    lines = [ASOS_HEADER]
    for experiment, variant, metric, time, count_c, count_t, *stats in asos_rows():
        fields = [experiment, variant, metric, float(time), float(count_c), float(count_t)]
        fields += [value if value == "" else float(value) for value in stats]
        lines.append(",".join(str(field) for field in fields))
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


# -------------------------------------------------------------------------------- GA4

# 2020-11-01 00:00 at the invented property time zone UTC-8, in seconds.
FIRST_LOCAL_MIDNIGHT = 1604217600

NAMES = {
    "S": "session_start",
    "V": "view_item",
    "A": "add_to_cart",
    "B": "begin_checkout",
    "P": "purchase",
}

ORGANIC, CPC = ("google", "organic", "(organic)"), ("google", "cpc", "brand_sale")
DIRECT, OTHER = ("(direct)", "(none)", "(direct)"), ("<Other>", "<Other>", "<Other>")
NULLS, BLANKS = (None, None, None), ("", "", "")

# First acquisition of each user: `traffic_source` repeats it on every event.
ACQUISITION = {
    1: ORGANIC,
    2: DIRECT,
    3: CPC,
    4: DIRECT,
    5: ORGANIC,
    6: OTHER,
    7: NULLS,
    8: BLANKS,
    9: ORGANIC,
    10: OTHER,
    11: ORGANIC,
    12: CPC,
    13: CPC,
    14: DIRECT,
    15: DIRECT,
}

# (user, ga_session_id, device.category, events). An event is (code or full name,
# day, "hh:mm") plus, for a purchase, (transaction_id, revenue). Lines are written in
# this order, which is not always time order.
SESSIONS = [
    (
        1,
        100,
        "mobile",
        [
            ("S", 1, "09:00"),
            ("V", 1, "09:01"),
            ("A", 1, "09:02"),
            ("B", 1, "09:03"),
            ("P", 1, "09:04", "T-001", 50.0),
        ],
    ),
    (1, None, "mobile", [("user_engagement", 1, "09:05")]),
    (1, 200, "mobile", [("S", 2, "09:00"), ("V", 2, "09:01")]),
    (
        1,
        300,
        "desktop",
        [
            ("S", 3, "09:00"),
            ("V", 3, "09:01"),
            ("A", 3, "09:02"),
            ("B", 3, "09:03"),
            ("P", 3, "09:04", "T-002", 30.0),
        ],
    ),
    (2, 100, "desktop", [("S", 1, "09:30"), ("V", 1, "09:31"), ("A", 1, "09:32")]),
    (
        2,
        202,
        "desktop",
        [
            ("S", 2, "09:30"),
            ("V", 2, "09:31"),
            ("A", 2, "09:32"),
            ("B", 2, "09:33"),
            ("P", 2, "09:34", "<Other>", 10.0),
        ],
    ),
    (
        3,
        101,
        "desktop",
        [("S", 1, "10:00"), ("V", 1, "10:01"), ("B", 1, "10:10"), ("P", 1, "10:12", "T-003", 20.0)],
    ),
    (4, 101, "mobile", [("S", 1, "10:03"), ("A", 1, "10:05"), ("V", 1, "10:07")]),
    (
        5,
        103,
        "mobile",
        [
            ("S", 2, "10:00"),
            ("A", 2, "10:01"),
            ("V", 2, "10:02"),
            ("A", 2, "10:03"),
            ("B", 2, "10:04"),
        ],
    ),
    (6, 104, "desktop", [("S", 2, "11:00"), ("V", 2, "11:01"), ("A", 2, "11:01")]),
    (
        7,
        105,
        "tablet",
        [
            ("S", 2, "12:00"),
            ("V", 2, "12:01"),
            ("A", 2, "12:02"),
            ("B", 2, "12:03"),
            ("P", 2, "12:04", "T-004", 40.0),
            ("P", 2, "12:04", "T-004", 40.0),
        ],
    ),
    (
        8,
        106,
        "",
        [
            ("S", 1, "13:00"),
            ("V", 1, "13:01"),
            ("A", 1, "13:02"),
            ("B", 1, "13:03"),
            ("P", 1, "13:04", "T-005", 25.0),
        ],
    ),
    (8, 206, "", [("S", 2, "13:00"), ("P", 2, "13:01", "T-005", 25.0)]),
    (
        9,
        107,
        "<Other>",
        [
            ("V", 3, "10:00"),
            ("A", 3, "10:01"),
            ("B", 3, "10:02"),
            ("P", 3, "10:03", "", 15.0),
            ("P", 3, "10:04", "(not set)", 5.0),
        ],
    ),
    (
        10,
        108,
        "mobile",
        [
            ("S", 3, "11:00"),
            ("V", 3, "11:01"),
            ("A", 3, "11:02"),
            ("B", 3, "11:03"),
            ("P", 3, "11:04", None, 35.0),
        ],
    ),
    (
        11,
        109,
        "desktop",
        [
            ("S", 1, "23:50"),
            ("V", 1, "23:55"),
            ("A", 2, "00:05"),
            ("B", 2, "00:07"),
            ("P", 2, "00:10", "T-006", 60.0),
        ],
    ),
    (12, 110, "mobile", [("S", 3, "12:00"), ("V", 3, "12:01")]),
    (12, None, "mobile", [("A", 3, "12:02")]),
    (13, 111, "mobile", [("S", 3, "13:01"), ("V", 3, "13:00"), ("A", 3, "13:02")]),
    (14, 112, None, [("S", 3, "14:00")]),
    (15, None, "mobile", [("first_visit", 2, "14:00"), ("page_view", 2, "14:01")]),
]

# Session-level source in event_params, different from the first acquisition.
SESSION_SOURCE = {(1, 200): ("newsletter", "email")}


def param(key: str, string_value=None, int_value=None) -> dict:
    value = {
        "string_value": string_value,
        "int_value": int_value,
        "float_value": None,
        "double_value": None,
    }
    return {"key": key, "value": value}


def ga4_event(user: int, session: int | None, device: str | None, spec: tuple) -> dict:
    code, day, clock, *order = spec
    hours, minutes = (int(part) for part in clock.split(":"))
    seconds = FIRST_LOCAL_MIDNIGHT + (day - 1) * 86400 + hours * 3600 + minutes * 60
    params = [param("page_location", string_value="https://shop.example/")]
    if session is not None:
        params.append(param("ga_session_id", int_value=session))
    elif code == "user_engagement":
        params.append(param("ga_session_id"))  # key present, every value NULL
    if (user, session) in SESSION_SOURCE:
        source, medium = SESSION_SOURCE[user, session]
        params += [param("source", string_value=source), param("medium", string_value=medium)]
    transaction_id, revenue = order if order else (None, None)
    source, medium, name = ACQUISITION[user]
    return {
        "event_date": f"202011{day:02d}",
        "event_timestamp": seconds * 1_000_000,
        "event_name": NAMES.get(code, code),
        "user_pseudo_id": f"user_{user:02d}",
        "event_params": params,
        "device": {"category": device},
        "traffic_source": {"source": source, "medium": medium, "name": name},
        "ecommerce": {"transaction_id": transaction_id, "purchase_revenue": revenue},
    }


def write_ga4(path: Path) -> None:
    lines = [
        json.dumps(ga4_event(user, session, device, spec))
        for user, session, device, events in SESSIONS
        for spec in events
    ]
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def main() -> None:
    write_criteo(HERE / "criteo_mini.csv.gz")
    write_asos(HERE / "asos_mini.csv")
    write_ga4(HERE / "ga4_events_mini.jsonl")


if __name__ == "__main__":
    main()
