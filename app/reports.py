"""Financial-report builders: Trial Balance, P&L, Balance Sheet, Party Aging.

All return `list[tuple]` ready for table / PDF rendering. Columns match
the UI consumer in app/ui/reports.py.

Classification rules (pragmatic — no explicit chart of accounts):

Income       → SALES vouchers' taxable_amount (or net_amount if taxable=0).
Output GST   → CGST+SGST+IGST on SALES (liability).
Expenses     → voucher_type == 'CASH_OUT' or 'PAYMENT'  (cash outflow).
Cash         → companies.opening_cash + CASH_IN+RECEIPT - CASH_OUT-PAYMENT.
Bank         → bank_accounts.opening_balance (we don't track per-bank txn
                flow yet; the per-bank sum is still shown in TB).
Debtors      → pending_bills.pending_amount where dr_cr='Dr' and not SETTLED.
Creditors    → pending_bills.pending_amount where dr_cr='Cr' and not SETTLED.
Capital/Opening cash is the plug on the Balance Sheet.
"""
from __future__ import annotations
from typing import Optional

from . import database


def _co_filter(cid: Optional[int], alias: str = "") -> tuple[str, tuple]:
    if cid is None:
        return "", ()
    col = f"{alias}.company_id" if alias else "company_id"
    return f" AND {col}=?", (cid,)


# ---------------------------------------------------------------------------
# Trial Balance
# ---------------------------------------------------------------------------

def trial_balance(cid: Optional[int], fd: str, td: str) -> list[tuple]:
    db = database.current()
    rows: list[tuple] = []

    # Cash
    cash = _cash_balance(cid, td)
    if abs(cash) > 0.005:
        rows.append(("Cash in Hand", cash if cash > 0 else 0, 0 if cash > 0 else -cash))

    # Bank accounts (opening balances; book value)
    co_f, co_p = _co_filter(cid)
    for b in db.fetchall(
        f"SELECT account_name, opening_balance FROM bank_accounts WHERE is_active=1 {co_f}",
        co_p):
        amt = b["opening_balance"]
        if abs(amt) <= 0.005: continue
        rows.append((f"Bank — {b['account_name']}", amt if amt > 0 else 0, 0 if amt > 0 else -amt))

    # Debtors / Creditors from pending bills
    co_f2, co_p2 = _co_filter(cid)
    deb = db.fetchone(
        f"SELECT COALESCE(SUM(pending_amount),0) AS v FROM pending_bills "
        f"WHERE dr_cr='Dr' AND status<>'SETTLED' AND bill_date<=? {co_f2}",
        (td,) + co_p2)["v"]
    cre = db.fetchone(
        f"SELECT COALESCE(SUM(pending_amount),0) AS v FROM pending_bills "
        f"WHERE dr_cr='Cr' AND status<>'SETTLED' AND bill_date<=? {co_f2}",
        (td,) + co_p2)["v"]
    if deb: rows.append(("Sundry Debtors",   deb, 0))
    if cre: rows.append(("Sundry Creditors", 0,   cre))

    # Income (sales) — credit side
    sales, out_gst = _sales_totals(cid, fd, td)
    if sales:   rows.append(("Sales",          0, sales))
    if out_gst: rows.append(("GST Output",     0, out_gst))

    # Expenses — debit side
    exp = _expenses_total(cid, fd, td)
    if exp: rows.append(("Expenses (Cash)", exp, 0))

    # Real Opening Capital: book equity is whatever the firm put in to
    # start the year — opening cash + opening bank balances + opening Dr
    # party balances - opening Cr party balances.
    opening_cash = db.fetchone(
        f"SELECT COALESCE(SUM(opening_cash),0) AS v FROM companies WHERE 1=1 {co_f}",
        co_p)["v"]
    opening_bank = db.fetchone(
        f"SELECT COALESCE(SUM(opening_balance),0) AS v FROM bank_accounts "
        f"WHERE is_active=1 {co_f}", co_p)["v"]
    opening_dr = db.fetchone(
        f"SELECT COALESCE(SUM(amount),0) AS v FROM party_opening_balances "
        f"WHERE dr_cr='Dr' AND as_on_date<=? {co_f}",
        (td,) + co_p)["v"]
    opening_cr = db.fetchone(
        f"SELECT COALESCE(SUM(amount),0) AS v FROM party_opening_balances "
        f"WHERE dr_cr='Cr' AND as_on_date<=? {co_f}",
        (td,) + co_p)["v"]
    opening_capital = (opening_cash + opening_bank
                       + opening_dr - opening_cr)
    if abs(opening_capital) > 0.005:
        rows.append(("Opening Capital",
                     0 if opening_capital >= 0 else -opening_capital,
                     opening_capital if opening_capital >= 0 else 0))

    # Net profit flows into equity on the credit side.
    net = sales - exp - _discount_allowed(cid, fd, td)
    if abs(net) > 0.005:
        if net > 0:
            rows.append(("Net Profit (this period)", 0, net))
        else:
            rows.append(("Net Loss (this period)", -net, 0))

    # Totals — if TB still doesn't balance, surface the gap plainly so the
    # user knows something is off instead of hiding it behind a plug.
    t_d = sum(r[1] for r in rows)
    t_c = sum(r[2] for r in rows)
    diff = t_d - t_c
    if abs(diff) > 0.005:
        if diff > 0:
            rows.append(("⚠ Unexplained difference (check)", 0, diff))
        else:
            rows.append(("⚠ Unexplained difference (check)", -diff, 0))
    t_d = sum(r[1] for r in rows); t_c = sum(r[2] for r in rows)
    rows.append(("Grand Total", t_d, t_c))
    return rows


# ---------------------------------------------------------------------------
# Profit & Loss
# ---------------------------------------------------------------------------

def profit_and_loss(cid: Optional[int], fd: str, td: str) -> list[tuple]:
    sales, _ = _sales_totals(cid, fd, td)
    exp = _expenses_total(cid, fd, td)
    discount_allowed = _discount_allowed(cid, fd, td)
    net = sales - exp - discount_allowed
    rows: list[tuple] = []
    rows.append(("Income", None))
    rows.append(("  Sales (net of GST)", sales))
    rows.append(("Total Income", sales))
    rows.append(("Expenses", None))
    rows.append(("  Cash expenses",      exp))
    rows.append(("  Discount Allowed",   discount_allowed))
    rows.append(("Total Expenses", exp + discount_allowed))
    rows.append(("Net Profit" if net >= 0 else "Net Loss", net))
    return rows


# ---------------------------------------------------------------------------
# Balance Sheet
# ---------------------------------------------------------------------------

def balance_sheet(cid: Optional[int], fd: str, td: str) -> list[tuple]:
    db = database.current()
    # Assets
    cash = _cash_balance(cid, td)
    co_f, co_p = _co_filter(cid)
    banks = db.fetchone(
        f"SELECT COALESCE(SUM(opening_balance),0) AS v FROM bank_accounts WHERE is_active=1 {co_f}",
        co_p)["v"]
    debtors = db.fetchone(
        f"SELECT COALESCE(SUM(pending_amount),0) AS v FROM pending_bills "
        f"WHERE dr_cr='Dr' AND status<>'SETTLED' AND bill_date<=? {co_f}",
        (td,) + co_p)["v"]
    creditors = db.fetchone(
        f"SELECT COALESCE(SUM(pending_amount),0) AS v FROM pending_bills "
        f"WHERE dr_cr='Cr' AND status<>'SETTLED' AND bill_date<=? {co_f}",
        (td,) + co_p)["v"]
    _, gst_out = _sales_totals(cid, fd, td)

    # Real Opening Capital + Net Profit (not a plug).
    opening_cash = db.fetchone(
        f"SELECT COALESCE(SUM(opening_cash),0) AS v FROM companies WHERE 1=1 {co_f}",
        co_p)["v"]
    opening_bank = db.fetchone(
        f"SELECT COALESCE(SUM(opening_balance),0) AS v FROM bank_accounts "
        f"WHERE is_active=1 {co_f}", co_p)["v"]
    opening_dr = db.fetchone(
        f"SELECT COALESCE(SUM(amount),0) AS v FROM party_opening_balances "
        f"WHERE dr_cr='Dr' AND as_on_date<=? {co_f}", (td,) + co_p)["v"]
    opening_cr = db.fetchone(
        f"SELECT COALESCE(SUM(amount),0) AS v FROM party_opening_balances "
        f"WHERE dr_cr='Cr' AND as_on_date<=? {co_f}", (td,) + co_p)["v"]
    opening_capital = opening_cash + opening_bank + opening_dr - opening_cr

    sales_total, _ = _sales_totals(cid, fd, td)
    exp = _expenses_total(cid, fd, td)
    discount_allowed = _discount_allowed(cid, fd, td)
    net_profit = sales_total - exp - discount_allowed

    total_assets = cash + banks + debtors
    total_ext_liab = creditors + gst_out
    total_equity = opening_capital + net_profit
    total_le = total_ext_liab + total_equity
    diff = total_assets - total_le

    rows: list[tuple] = []
    rows.append(("ASSETS", None))
    rows.append(("  Cash in Hand",   cash))
    rows.append(("  Bank balances",  banks))
    rows.append(("  Sundry Debtors", debtors))
    rows.append(("Total Assets",     total_assets))
    rows.append(("LIABILITIES & EQUITY", None))
    rows.append(("  Sundry Creditors", creditors))
    rows.append(("  GST Output payable", gst_out))
    rows.append(("  Opening Capital",   opening_capital))
    rows.append(("  Net Profit (this period)", net_profit))
    if abs(diff) > 0.005:
        rows.append(("  ⚠ Unexplained difference (check)", diff))
        total_le += diff
    rows.append(("Total Liabilities & Equity", total_le))
    return rows


# ---------------------------------------------------------------------------
# Party Aging (5 buckets)
# ---------------------------------------------------------------------------

def aging(cid: Optional[int], as_on_iso: str) -> list[tuple]:
    db = database.current()
    co_f, co_p = _co_filter(cid, "b")
    rows_src = db.fetchall(
        f"SELECT p.party_name, b.bill_date, b.due_date, b.pending_amount "
        f"FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
        f"WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' AND b.bill_date<=? {co_f} "
        f"ORDER BY p.party_name, b.bill_date", (as_on_iso,) + co_p)
    buckets: dict[str, list[float]] = {}
    for r in rows_src:
        d = _overdue_days(r["due_date"], as_on_iso)
        bkt = buckets.setdefault(r["party_name"], [0,0,0,0,0])
        if   d <= 0:  bkt[0] += r["pending_amount"]
        elif d <= 30: bkt[1] += r["pending_amount"]
        elif d <= 60: bkt[2] += r["pending_amount"]
        elif d <= 90: bkt[3] += r["pending_amount"]
        else:         bkt[4] += r["pending_amount"]
    rows: list[tuple] = []
    totals = [0.0]*5
    for party, b in sorted(buckets.items()):
        rows.append((party, b[0], b[1], b[2], b[3], b[4], sum(b)))
        for i in range(5): totals[i] += b[i]
    rows.append(("Grand Total", *totals, sum(totals)))
    return rows


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cash_balance(cid: Optional[int], as_on: str) -> float:
    db = database.current()
    co_f, co_p = _co_filter(cid)
    opening = db.fetchone(
        f"SELECT COALESCE(SUM(opening_cash),0) AS v FROM companies WHERE 1=1 {co_f}", co_p)["v"]
    movement = db.fetchone(
        f"SELECT COALESCE(SUM(CASE WHEN voucher_type IN ('CASH_IN','RECEIPT') THEN gross_amount "
        f"                         WHEN voucher_type IN ('CASH_OUT','PAYMENT') THEN -gross_amount "
        f"                         ELSE 0 END),0) AS v "
        f"FROM vouchers WHERE voucher_date<=? {co_f}", (as_on,) + co_p)["v"]
    return float(opening) + float(movement)


def _sales_totals(cid: Optional[int], fd: str, td: str) -> tuple[float, float]:
    db = database.current()
    co_f, co_p = _co_filter(cid)
    r = db.fetchone(
        f"SELECT COALESCE(SUM(CASE WHEN taxable_amount>0 THEN taxable_amount ELSE net_amount END),0) AS sales, "
        f"       COALESCE(SUM(cgst+sgst+igst),0) AS gst "
        f"FROM vouchers WHERE voucher_type='SALES' AND voucher_date BETWEEN ? AND ? {co_f}",
        (fd, td) + co_p)
    return float(r["sales"]), float(r["gst"])


def _expenses_total(cid: Optional[int], fd: str, td: str) -> float:
    db = database.current()
    co_f, co_p = _co_filter(cid)
    return float(db.fetchone(
        f"SELECT COALESCE(SUM(gross_amount),0) AS v FROM vouchers "
        f"WHERE voucher_type IN ('CASH_OUT','PAYMENT') "
        f"AND voucher_date BETWEEN ? AND ? {co_f}", (fd, td) + co_p)["v"])


def _discount_allowed(cid: Optional[int], fd: str, td: str) -> float:
    db = database.current()
    co_f, co_p = _co_filter(cid)
    return float(db.fetchone(
        f"SELECT COALESCE(SUM(discount_amount),0) AS v FROM vouchers "
        f"WHERE voucher_type IN ('SALES','RECEIPT') "
        f"AND voucher_date BETWEEN ? AND ? {co_f}", (fd, td) + co_p)["v"])


def _overdue_days(due_iso: Optional[str], as_on_iso: str) -> int:
    if not due_iso: return 0
    from datetime import date
    y1,m1,d1 = [int(x) for x in due_iso.split("-")]
    y2,m2,d2 = [int(x) for x in as_on_iso.split("-")]
    return (date(y2,m2,d2) - date(y1,m1,d1)).days
