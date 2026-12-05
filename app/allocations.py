"""Shared bill-allocation helpers.

When a Receipt/Payment/Cash-In/Cash-Out voucher with a party is posted,
it should automatically settle the party's oldest open pending bills so
Sundry Debtors / Creditors stay accurate.

Call ``apply_auto_allocation`` from inside the same DB transaction that
inserted the voucher.
"""
from __future__ import annotations
from typing import Optional

from . import database


def allocatable_total(party_id: int, dr_cr: str, as_on_iso: str) -> float:
    """Return the total still-open pending amount on the party's bills of
    the given side (``'Dr'`` or ``'Cr'``), summed on or before ``as_on_iso``."""
    db = database.current()
    r = db.fetchone(
        "SELECT COALESCE(SUM(pending_amount),0) AS v FROM pending_bills "
        "WHERE party_id=? AND dr_cr=? AND status<>'SETTLED' "
        "AND bill_date<=?",
        (party_id, dr_cr, as_on_iso))
    return float(r["v"]) if r else 0.0


def apply_auto_allocation(voucher_id: int, party_id: Optional[int],
                          dr_cr: str, amount: float, as_on_iso: str) -> float:
    """Allocate ``amount`` against ``party_id``'s open bills of side
    ``dr_cr`` (FIFO by bill_date, then bill_id). Writes
    ``bill_allocations`` rows and decrements ``pending_bills.pending_amount``,
    flipping ``status`` to SETTLED when the bill hits zero.

    Returns the amount actually allocated (always ``<= amount``; leftover
    means the party has no more open bills on that side).
    """
    if party_id is None or amount <= 0 or dr_cr not in ("Dr", "Cr"):
        return 0.0
    db = database.current()
    remaining = float(amount)
    bills = db.fetchall(
        "SELECT bill_id, pending_amount FROM pending_bills "
        "WHERE party_id=? AND dr_cr=? AND status<>'SETTLED' "
        "AND bill_date<=? AND pending_amount>0 "
        "ORDER BY bill_date, bill_id",
        (party_id, dr_cr, as_on_iso))
    for b in bills:
        if remaining <= 0.005:
            break
        bid = b["bill_id"]
        pend = float(b["pending_amount"])
        take = min(remaining, pend)
        db.execute(
            "INSERT INTO bill_allocations(receipt_voucher_id, bill_id, "
            "cash_received, discount_allowed, total_settled) "
            "VALUES(?, ?, ?, 0, ?)",
            (voucher_id, bid, take, take))
        new_pending = pend - take
        new_status = "SETTLED" if new_pending <= 0.005 else "PARTIAL"
        db.execute(
            "UPDATE pending_bills SET pending_amount=?, status=? WHERE bill_id=?",
            (max(0.0, new_pending), new_status, bid))
        remaining -= take
    return float(amount) - remaining
