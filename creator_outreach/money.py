"""Money helpers. All money is stored as integer cents — never floats —
so budget, fee and ROAS maths is exact and reproducible."""
import re

_MONEY_RE = re.compile(r"^\s*\$?\s*(-?[\d,]+(?:\.\d{1,2})?)\s*$")


def parse_money(value):
    """Parse '$1,234.56', '250', '250.5' or an int (already cents? no:
    ints are treated as whole dollars only via str) into integer cents.
    Raises ValueError on anything unparseable or negative."""
    if isinstance(value, bool):
        raise ValueError(f"invalid money value: {value!r}")
    if isinstance(value, int):
        cents = value * 100
    elif isinstance(value, float):
        cents = round(value * 100)
    else:
        m = _MONEY_RE.match(str(value))
        if not m:
            raise ValueError(f"invalid money value: {value!r} (expected e.g. 250 or $250.00)")
        text = m.group(1).replace(",", "")
        neg = text.startswith("-")
        text = text.lstrip("-")
        dollars, _, frac = text.partition(".")
        cents = int(dollars or 0) * 100 + int((frac + "00")[:2] or 0)
        if neg:
            cents = -cents
    if cents < 0:
        raise ValueError(f"money value must not be negative: {value!r}")
    return cents


def format_money(cents):
    """123456 -> '$1,234.56'; None -> 'n/a'; negative keeps its sign."""
    if cents is None:
        return "n/a"
    sign = "-" if cents < 0 else ""
    cents = abs(int(round(cents)))
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"


def format_ratio(value, suffix="x"):
    return "n/a" if value is None else f"{value:.2f}{suffix}"


def format_percent(value):
    return "n/a" if value is None else f"{value:.2f}%"
