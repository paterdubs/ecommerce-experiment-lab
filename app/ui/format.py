"""Numbers the Vietnamese way: dot between thousands, decimal comma."""


def num(value: float, decimals: int = 0, *, signed: bool = False) -> str:
    text = f"{value:{'+' if signed else ''},.{decimals}f}"
    if float(text.replace(",", "")) == 0:  # never "-0,00"
        text = text.lstrip("+-")
    return text.translate(str.maketrans(",.", ".,"))


def short(value: float, max_decimals: int = 3) -> str:
    """`num` without trailing zeros: 10, 2,236."""
    text = num(value, max_decimals)
    return text.rstrip("0").rstrip(",") if "," in text else text


def decimals_apart(first: float, second: float, start: int = 3) -> int:
    """Enough decimals for two unequal numbers to print differently."""
    decimals = start
    while decimals < 12 and num(first, decimals) == num(second, decimals):
        decimals += 1
    return decimals


def p_value(value: float) -> str:
    return "< 0,001" if value < 0.001 else num(value, 3)
