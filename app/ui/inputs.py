"""Text inputs that live in the URL, and strict parsing of what people type or paste.

Everything here may come from a shared link, so it is untrusted: the typed text is never
repeated back in a message.
"""

from __future__ import annotations

import re

import streamlit as st

MAX_CHARS = 24
MAX_COUNT = 10**10  # more people than exist; keeps the arithmetic meaningful
_PLAIN = re.compile(r"[0-9]+")
_GROUPED = re.compile(r"[1-9][0-9]{0,2}([.,])[0-9]{3}(\1[0-9]{3})*")
_DECIMAL = re.compile(r"[0-9]+([.,][0-9]+)?")


class InputError(ValueError):
    """A message in Vietnamese that can be shown as it is."""


def _clean(text: str, label: str) -> str:
    cleaned = re.sub(r"\s", "", text)
    if not cleaned:
        raise InputError(f"Hãy nhập {label}.")
    if cleaned.startswith(("-", "−")):
        raise InputError(f"{label[0].upper()}{label[1:]} không được âm.")
    return cleaned


def parse_count(text: str, label: str, minimum: int = 0) -> int:
    """A whole number; "80000", "80.000", "80,000" and "80 000" all mean the same."""
    cleaned = _clean(text, label)
    name = f"{label[0].upper()}{label[1:]}"
    if not (_PLAIN.fullmatch(cleaned) or _GROUPED.fullmatch(cleaned)):
        raise InputError(f"{name} phải là số nguyên, ví dụ 80000 hoặc 80.000.")
    value = int(re.sub(r"[.,]", "", cleaned))
    if value < minimum:
        raise InputError(f"{name} phải từ {minimum} trở lên.")
    if value > MAX_COUNT:
        raise InputError(f"{name} lớn quá mức hợp lý (hơn 10 tỷ).")
    return value


def parse_percent(text: str, label: str, low: float, high: float) -> float:
    """A percentage between `low` and `high` (both included), as typed: "2,236" is 2.236."""
    cleaned = _clean(text, label).removesuffix("%")
    name = f"{label[0].upper()}{label[1:]}"
    if not _DECIMAL.fullmatch(cleaned):
        raise InputError(f"{name} phải là một số, ví dụ 2,5 (không có dấu ngăn hàng nghìn).")
    value = float(cleaned.replace(",", "."))
    if not low <= value <= high:
        bounds = f"từ {low:g} đến {high:g}".replace(".", ",")
        raise InputError(f"{name} phải nằm trong khoảng {bounds} (%).")
    return value


class Form:
    """Draws inputs, parses each one and shows its error right under it."""

    def __init__(self) -> None:
        self.errors: list[str] = []

    def field(self, title: str, key: str, default: str, parse, **limits):
        """The parsed value, or None when the text is not usable."""
        text = st.text_input(title, default, key=key, max_chars=MAX_CHARS, bind="query-params")
        try:
            return parse(text, **limits)
        except InputError as error:
            self.errors.append(str(error))
            st.markdown(f":red[:material/error: {error}]")
            return None


def warn_bad_choices(allowed: dict[str, tuple[str, ...]]) -> None:
    """Say so when a link holds a value that a choice widget will silently drop.

    Must run before those widgets are drawn.
    """
    bad = [
        name
        for name, values in allowed.items()
        if (given := st.query_params.get_all(name)) and given[-1] not in values
    ]
    if bad:
        st.warning(
            "Đường dẫn có lựa chọn không hợp lệ "
            f"({', '.join(bad)}), nên trang đang dùng giá trị mặc định.",
            icon=":material/link_off:",
        )
