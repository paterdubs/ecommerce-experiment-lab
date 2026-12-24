"""Entry point: `uv run streamlit run app/Home.py`.

To add a page: create a script in `app_pages/` and add one line to `ui.pages.PAGES`.
"""

import importlib.util
import sys
from pathlib import Path

import streamlit as st

# A host that installs only the dependencies, not this project, still finds the library.
if importlib.util.find_spec("explab") is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ui.pages import PAGES, links_to_other_pages  # noqa: E402
from ui.style import apply_style  # noqa: E402

st.set_page_config(page_title="Phòng thí nghiệm A/B")
page = st.navigation(
    [
        st.Page(
            info.script, title=info.title, url_path=info.url_path or None, default=not info.url_path
        )
        for info in PAGES
    ],
    position="top",
)
apply_style()
page.run()
links_to_other_pages(page.title)
