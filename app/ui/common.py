"""Shared UI helpers: Indian currency formatting, Dr/Cr labels, widgets."""
from __future__ import annotations
from datetime import datetime


def fmt_amt(v: float | int | None) -> str:
    if v is None:
        return ""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return str(v)
    neg = n < 0
    n = abs(n)
    s = f"{n:,.2f}"
    return ("-" + s) if neg else s


def fmt_drcr(amount: float, dc: str) -> str:
    if amount == 0:
        return ""
    return f"{fmt_amt(amount)} {dc}"


def parse_date(s: str) -> str:
    """Accept dd-mm-yyyy, dd-Mon-yy, yyyy-mm-dd, return ISO."""
    s = s.strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError(f"unparseable date: {s!r}")


def iso_to_display(iso: str) -> str:
    if not iso:
        return ""
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%b-%y")
    except ValueError:
        return iso


def overdue_days(due_iso: str, as_on_iso: str) -> int:
    try:
        due = datetime.strptime(due_iso, "%Y-%m-%d")
        aso = datetime.strptime(as_on_iso, "%Y-%m-%d")
        d = (aso - due).days
        return d if d > 0 else 0
    except Exception:
        return 0
