"""Indian numbering, currency, percentage, percentage-point, and directional delta formatters."""

from __future__ import annotations


def format_indian_digits(int_str: str) -> str:
    """Group non-negative integer digits using Indian 2,2,3 commas (e.g., 1234567 -> 12,34,567)."""
    if len(int_str) <= 3:
        return int_str
    last3 = int_str[-3:]
    rest = int_str[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last3


def count_ind(value: float | int) -> str:
    """Format integer counts with Indian comma grouping and leading minus."""
    num = int(round(float(value)))
    sign = "-" if num < 0 else ""
    return f"{sign}{format_indian_digits(str(abs(num)))}"


def inr(
    value: float,
    decimals: int = 0,
    signed: bool = False,
    compact: bool = False,
) -> str:
    """Format INR with leading minus (`-₹6,31,513`), Indian grouping, or KPI `Cr` / `L` suffix."""
    val = float(value)
    sign = "-" if val < 0 else ("+" if signed and val > 0 else "")
    abs_val = abs(val)

    if compact:
        if abs_val >= 1_00_00_000:
            return f"{sign}₹{abs_val / 1_00_00_000:.2f} Cr"
        if abs_val >= 1_00_000:
            return f"{sign}₹{abs_val / 1_00_000:.2f} L"

    rounded_str = f"{abs_val:.{decimals}f}"
    if "." in rounded_str:
        whole, frac = rounded_str.split(".", 1)
        return f"{sign}₹{format_indian_digits(whole)}.{frac}"
    return f"{sign}₹{format_indian_digits(rounded_str)}"


def pct(value: float, decimals: int = 1, signed: bool = False) -> str:
    """Format percentage cleanly (default 1 decimal per enterprise design standard)."""
    val = float(value)
    sign = "+" if signed and val > 0 else ("-" if val < 0 else "")
    return f"{sign}{abs(val):.{decimals}f}%"


def pp(value: float, decimals: int = 1, signed: bool = True) -> str:
    """Format percentage-point shifts explicitly as `pp`, never `%`."""
    val = float(value)
    sign = "+" if signed and val > 0 else ("-" if val < 0 else "")
    return f"{sign}{abs(val):.{decimals}f} pp"


def delta(
    value: float,
    kind: str = "inr",
    basis: str = "",
    decimals: int = 1,
    compact: bool = False,
) -> str:
    """Build directional delta string with triangle indicator (`▲`/`▼`) and comparison basis."""
    val = float(value)
    arrow = "▲" if val > 0 else ("▼" if val < 0 else "•")
    if kind == "inr":
        mag = inr(val, decimals=decimals, signed=False, compact=compact)
    elif kind == "pp":
        mag = pp(val, decimals=decimals, signed=False)
    elif kind == "pct":
        mag = pct(val, decimals=decimals, signed=False)
    elif kind == "count":
        mag = count_ind(val)
    else:
        mag = f"{val:,.{decimals}f}"
    suffix = f" {basis.strip()}" if basis.strip() else ""
    return f"{arrow} {mag}{suffix}"
