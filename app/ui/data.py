"""Published tables, read once. A missing or broken file becomes one readable message."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from explab import config, export


class DataUnavailable(Exception):
    """The table that could not be used."""


@st.cache_data(show_spinner=False)
def _read(name: str, directory: str) -> pd.DataFrame:
    return export.load_table(name, Path(directory))


def load(name: str) -> pd.DataFrame:
    try:
        table = _read(name, str(config.PUBLISHED_DIR))
    except (OSError, KeyError, ValueError) as error:
        raise DataUnavailable(name) from error
    if table.empty:
        raise DataUnavailable(name)
    return table


def one(table: pd.DataFrame, **where) -> pd.Series:
    """The first row matching every `column=value`; IndexError when there is none."""
    for column, value in where.items():
        table = table[table[column] == value]
    return table.iloc[0]


def show_missing(error: Exception) -> None:
    name = f" `{error}`" if isinstance(error, DataUnavailable) else ""
    st.error(
        f"Trang này đọc số đã công bố trong `data/published/`, nhưng bảng{name} đang thiếu hoặc "
        "hỏng. Chạy `uv run explab export` để tạo lại.",
        title="Chưa đọc được dữ liệu",
        icon=":material/error:",
    )
