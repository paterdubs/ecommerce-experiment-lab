"""The one list of pages: the menu and the links under each page are built from it."""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st


@dataclass(frozen=True)
class PageInfo:
    script: str  # relative to app/
    title: str
    url_path: str = ""  # empty for the default page


# No page icons: Streamlit would fetch them from a Google server.
PAGES = (
    PageInfo("app_pages/ket_luan.py", "Kết luận thí nghiệm"),
    PageInfo("app_pages/co_mau.py", "Cần bao nhiêu người", "co-mau"),
    PageInfo("app_pages/nhin_tron.py", "Nhìn trộm", "nhin-tron"),
    PageInfo("app_pages/thi_nghiem_that.py", "Thí nghiệm thật", "thi-nghiem-that"),
    PageInfo("app_pages/pheu.py", "Phễu mua hàng", "pheu"),
    PageInfo("app_pages/phuong_phap.py", "Phương pháp và giới hạn", "phuong-phap"),
)


def links_to_other_pages(current_title: str) -> None:
    """On a phone the menu hides behind a small button, so repeat the pages at the bottom."""
    st.divider()
    st.markdown("**Công cụ khác**")
    for info in PAGES:
        if info.title != current_title:
            st.page_link(info.script, label=info.title)
