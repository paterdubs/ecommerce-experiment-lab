"""The few things the theme file cannot express: the verdict card."""

import streamlit as st

# kind -> (accent, background). Every card also carries a word and an icon.
VERDICT_COLORS = {
    "ship": ("#1B6B3A", "#EEF5EC"),
    "harm": ("#A8321F", "#FBEDE9"),
    "below": ("#4A5568", "#EFEFEC"),
    "unclear": ("#8A5A00", "#FBF3DF"),
    "invalid": ("#5B3A99", "#F2EDF8"),
    "plain": ("#0B5F85", "#EDF3F4"),
}


def apply_style() -> None:
    rules = "".join(
        f".st-key-verdict_{kind}{{border-left:8px solid {accent};background:{background};}}"
        for kind, (accent, background) in VERDICT_COLORS.items()
    )
    st.html(f"<style>{rules}</style>")


def small_print(text: str) -> None:
    """Small print. `st.caption` fades the text below a 4.5:1 contrast on this background."""
    st.markdown(f":small[:gray[{text}]]")
