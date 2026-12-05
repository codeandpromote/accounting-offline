"""Excel exports with openpyxl — headers, borders, totals, Indian formatting."""
from __future__ import annotations
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import database
from ..ui.common import iso_to_display, overdue_days


_NUM = '#,##0.00'
_BOLD = Font(bold=True)
_CTR = Alignment(horizontal="center", vertical="center")
_RGT = Alignment(horizontal="right")
_FILL_HDR = PatternFill("solid", fgColor="E6EEF7")
_THIN = Side(style="thin", color="999999")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _autofit(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ---------- Debtors / Creditors ----------

def export_pending_bills_xlsx(path: str, as_on_iso: str, view: str = "debtors") -> None:
    """Pending-bills export. `view` is one of:

      - "debtors"   — only Dr bills. Columns: Date, Ref, Party, Debit Opening,
                       Debit Pending, Due, Overdue.
      - "creditors" — only Cr bills. Columns: Date, Ref, Party, Credit Opening,
                       Credit Pending, Due, Overdue.
      - "both"      — all bills, with separate Debit and Credit columns so the
                       sides are never mixed.
    """
    db = database.current()
    view = view.lower()
    if view not in ("debtors", "creditors", "both"):
        view = "debtors"

    wb = Workbook(); ws = wb.active
    title = ("Sundry Debtors" if view == "debtors"
             else "Sundry Creditors" if view == "creditors"
             else "Debtors + Creditors")
    ws.title = title[:31]
    ws["A1"] = f"Group: {title}"; ws["A1"].font = _BOLD
    ws["A2"] = "Details of: Pending Bills"; ws["A2"].font = _BOLD
    ws["G1"] = f"As on {iso_to_display(as_on_iso)}"; ws["G1"].alignment = _RGT

    where = "b.status<>'SETTLED'"
    params: tuple = ()
    if view == "debtors":
        where += " AND b.dr_cr='Dr'"
    elif view == "creditors":
        where += " AND b.dr_cr='Cr'"
    rows = db.fetchall(
        "SELECT p.party_name, b.bill_date, b.ref_no, b.opening_amount, b.pending_amount, "
        "       b.dr_cr, b.due_date "
        "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
        f"WHERE {where} ORDER BY p.party_name, b.bill_date", params)

    if view == "both":
        headers = ["Date","Ref. No.","Party's Name",
                   "Debit Opening","Credit Opening","Debit Pending","Credit Pending",
                   "Due on","Overdue by days"]
        col_widths = [12, 22, 42, 18, 18, 18, 18, 12, 16]
    elif view == "debtors":
        headers = ["Date","Ref. No.","Party's Name",
                   "Debit Opening","Debit Pending","Due on","Overdue by days"]
        col_widths = [12, 22, 48, 20, 20, 12, 16]
    else:  # creditors
        headers = ["Date","Ref. No.","Party's Name",
                   "Credit Opening","Credit Pending","Due on","Overdue by days"]
        col_widths = [12, 22, 48, 20, 20, 12, 16]

    r = 4
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=r, column=i, value=h)
        c.font=_BOLD; c.fill=_FILL_HDR; c.border=_BOX; c.alignment=_CTR
    r += 1
    first_data_row = r

    last_party = None
    party_start = None
    subtotal_rows = []
    ncols = len(headers)
    def _col(col1: str, col2: str) -> tuple[str, str]:
        """Debit / Credit column letters by view."""
        if view == "both":
            return col1, col2
        # single-side views only have one money column pair
        return col1, col1

    def _flush_subtotal(end_row: int):
        nonlocal r
        if last_party is None or party_start is None: return
        ws.cell(row=r, column=3, value="Subtotal").font = _BOLD
        if view == "both":
            for col in (4, 5, 6, 7):
                letter = get_column_letter(col)
                ws.cell(row=r, column=col,
                        value=f"=SUM({letter}{party_start}:{letter}{end_row})").number_format = _NUM
        else:
            for col in (4, 5):
                letter = get_column_letter(col)
                ws.cell(row=r, column=col,
                        value=f"=SUM({letter}{party_start}:{letter}{end_row})").number_format = _NUM
        for col in range(1, ncols + 1):
            ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor="f4f8fb")
            ws.cell(row=r, column=col).border = _BOX
        subtotal_rows.append(r)
        r += 2

    for row in rows:
        if last_party and row["party_name"] != last_party:
            _flush_subtotal(r - 1)
        if row["party_name"] != last_party:
            ws.cell(row=r, column=3, value=row["party_name"]).font = _BOLD
            r += 1
            party_start = r
            last_party = row["party_name"]

        ws.cell(row=r, column=1, value=iso_to_display(row["bill_date"]))
        ws.cell(row=r, column=2, value=row["ref_no"] or "")
        od = overdue_days(row["due_date"], as_on_iso) if row["dr_cr"] == "Dr" else 0

        if view == "both":
            # Debit cells stay 0 for Cr bills and vice-versa so SUM() stays honest.
            ws.cell(row=r, column=4, value=row["opening_amount"] if row["dr_cr"]=="Dr" else 0).number_format = _NUM
            ws.cell(row=r, column=5, value=row["opening_amount"] if row["dr_cr"]=="Cr" else 0).number_format = _NUM
            ws.cell(row=r, column=6, value=row["pending_amount"] if row["dr_cr"]=="Dr" else 0).number_format = _NUM
            ws.cell(row=r, column=7, value=row["pending_amount"] if row["dr_cr"]=="Cr" else 0).number_format = _NUM
            ws.cell(row=r, column=8, value=iso_to_display(row["due_date"]))
            ws.cell(row=r, column=9, value=od if od > 0 else "")
        else:
            ws.cell(row=r, column=4, value=row["opening_amount"]).number_format = _NUM
            ws.cell(row=r, column=5, value=row["pending_amount"]).number_format = _NUM
            ws.cell(row=r, column=6, value=iso_to_display(row["due_date"]))
            ws.cell(row=r, column=7, value=od if od > 0 else "")
        r += 1
    _flush_subtotal(r - 1)

    last_data_row = r - 1
    ws.cell(row=r, column=3, value="Grand Total").font = _BOLD
    if view == "both":
        for col in (4, 5, 6, 7):
            letter = get_column_letter(col)
            ws.cell(row=r, column=col,
                    value=f"=SUM({letter}{first_data_row}:{letter}{last_data_row})").number_format = _NUM
    else:
        for col in (4, 5):
            letter = get_column_letter(col)
            ws.cell(row=r, column=col,
                    value=f"=SUM({letter}{first_data_row}:{letter}{last_data_row})").number_format = _NUM
    for col in range(1, ncols + 1):
        ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor="dde8f5")
        ws.cell(row=r, column=col).font = _BOLD
        ws.cell(row=r, column=col).border = _BOX

    _autofit(ws, col_widths)
    ws.freeze_panes = "A5"
    wb.save(path)


def export_debtors_xlsx(path: str, as_on_iso: str) -> None:
    """Debtor-only pending bills (Dr column semantics)."""
    export_pending_bills_xlsx(path, as_on_iso, view="debtors")


def export_creditors_xlsx(path: str, as_on_iso: str) -> None:
    """Creditor-only pending bills (Cr column semantics)."""
    export_pending_bills_xlsx(path, as_on_iso, view="creditors")


# ---------- Ledger ----------

def export_ledger_xlsx(path: str, company_id: int, party_id: int, fd: str, td: str) -> None:
    db = database.current()
    comp  = db.fetchone("SELECT * FROM companies WHERE company_id=?", (company_id,))
    party = db.fetchone("SELECT * FROM parties   WHERE party_id=?",   (party_id,))
    rows  = db.fetchall(
        "SELECT entry_date, to_by, particulars, vch_type_label, vch_no, debit, credit "
        "FROM voucher_ledger_lines WHERE company_id=? AND party_id=? "
        "AND entry_date BETWEEN ? AND ? ORDER BY entry_date, line_id",
        (company_id, party_id, fd, td))

    wb = Workbook(); ws = wb.active; ws.title = "Ledger"
    # Reports identify companies by short code only. Legal name, address and
    # contact details are deliberately kept out of exported paperwork so that
    # files can be shared without leaking the firm's full identity.
    ws.merge_cells("A1:G1"); ws["A1"].value = comp["short_code"]
    ws["A1"].font = Font(bold=True, size=14); ws["A1"].alignment = _CTR
    ws.merge_cells("A3:G3"); ws["A3"].value = party["party_name"]
    ws["A3"].font = Font(bold=True, size=12); ws["A3"].alignment = _CTR
    ws.merge_cells("A4:G4"); ws["A4"].value = "Ledger Account"; ws["A4"].alignment = _CTR
    ws.merge_cells("A5:G5"); ws["A5"].value = f"{iso_to_display(fd)} to {iso_to_display(td)}"; ws["A5"].alignment = _CTR

    r = 7
    for i, h in enumerate(["Date","To/By","Particulars","Vch Type","Vch No.","Debit","Credit"], 1):
        c = ws.cell(row=r, column=i, value=h); c.font=_BOLD; c.fill=_FILL_HDR; c.border=_BOX; c.alignment=_CTR
    r += 1
    first = r
    tot_d = tot_c = 0.0
    for row in rows:
        ws.cell(row=r, column=1, value=iso_to_display(row["entry_date"]))
        ws.cell(row=r, column=2, value=row["to_by"])
        ws.cell(row=r, column=3, value=row["particulars"])
        ws.cell(row=r, column=4, value=row["vch_type_label"] or "")
        ws.cell(row=r, column=5, value=row["vch_no"] or "")
        if row["debit"]:
            c = ws.cell(row=r, column=6, value=float(row["debit"])); c.number_format = _NUM
        if row["credit"]:
            c = ws.cell(row=r, column=7, value=float(row["credit"])); c.number_format = _NUM
        for col in range(1, 8):
            ws.cell(row=r, column=col).border = _BOX
        tot_d += row["debit"]; tot_c += row["credit"]
        r += 1
    last = r - 1
    ws.cell(row=r, column=3, value="Totals").font = _BOLD
    c = ws.cell(row=r, column=6, value=f"=SUM(F{first}:F{last})"); c.number_format = _NUM; c.font = _BOLD
    c = ws.cell(row=r, column=7, value=f"=SUM(G{first}:G{last})"); c.number_format = _NUM; c.font = _BOLD
    for col in range(1, 8):
        ws.cell(row=r, column=col).fill = _FILL_HDR
        ws.cell(row=r, column=col).border = _BOX
    r += 1
    bal = tot_d - tot_c
    label = "By Closing Balance" if bal >= 0 else "To Closing Balance"
    ws.cell(row=r, column=3, value=label).font = _BOLD
    if bal >= 0:
        ws.cell(row=r, column=7, value=abs(bal)).number_format = _NUM
    else:
        ws.cell(row=r, column=6, value=abs(bal)).number_format = _NUM
    for col in range(1, 8):
        ws.cell(row=r, column=col).border = _BOX
    r += 1
    ws.cell(row=r, column=3, value="Grand Total").font = _BOLD
    c = ws.cell(row=r, column=6, value=f"=F{r-2}+F{r-1}"); c.number_format = _NUM; c.font = _BOLD
    c = ws.cell(row=r, column=7, value=f"=G{r-2}+G{r-1}"); c.number_format = _NUM; c.font = _BOLD
    for col in range(1, 8):
        ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor="dde8f5")
        ws.cell(row=r, column=col).border = _BOX
    _autofit(ws, [12, 7, 40, 14, 20, 16, 16])
    ws.freeze_panes = "A11"
    wb.save(path)


# ---------- Cash sheet ----------

def _cash_sheet_data(iso_date: str) -> dict:
    """Prepare receipts (grouped by bank + company) and payments (by sub-section).

    Returns:
        {"opening": float,
         "receipt_groups": [(label, [(party, amount, bank, company)])],
         "payment_sections": [(section_title, [(party, amount)])]}
    """
    db = database.current()
    # Opening = companies.opening_cash + all prior-date cash movement.
    # Same formula as reports._cash_balance() so Cash Sheet, Dashboard and
    # the Cash Book "balance brought forward" all agree.
    opening = 0.0
    try:
        base = db.fetchone(
            "SELECT COALESCE(SUM(opening_cash),0) AS v FROM companies")["v"]
        prior = db.fetchone(
            "SELECT COALESCE(SUM(CASE "
            "  WHEN voucher_type IN ('CASH_IN','RECEIPT') THEN gross_amount "
            "  WHEN voucher_type IN ('CASH_OUT','PAYMENT') THEN -gross_amount "
            "  ELSE 0 END),0) AS v "
            "FROM vouchers WHERE voucher_date < ?", (iso_date,))["v"]
        opening = float(base) + float(prior)
    except Exception:
        opening = 0.0
    rows = db.fetchall(
        "SELECT v.voucher_type, v.sub_section, v.payment_mode, v.gross_amount, "
        "       c.short_code, p.party_name, v.narration, "
        "       ba.account_name AS bank_name "
        "FROM vouchers v "
        "LEFT JOIN companies c ON c.company_id=v.company_id "
        "LEFT JOIN parties p ON p.party_id=v.party_id "
        "LEFT JOIN bank_accounts ba ON ba.account_id=v.bank_account_id "
        "WHERE v.voucher_date=? AND v.voucher_type IN "
        "      ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT') "
        "ORDER BY v.voucher_id", (iso_date,))

    receipt_groups: dict[tuple[str, str], list] = {}
    payment_sections: dict[str, list] = {}
    for r in rows:
        # Reference cash sheet shows just the party / head name — no narration
        # suffix. Fall back to narration only when the party isn't set (cash
        # expense headers like "Petrol" are stored without a party row).
        party = r["party_name"] or r["narration"] or ""
        amt = float(r["gross_amount"] or 0)
        is_in = r["voucher_type"] in ("CASH_IN", "RECEIPT")
        if is_in:
            bank = (r["bank_name"] or r["payment_mode"] or "CASH").upper()
            comp = (r["short_code"] or "").upper()
            key = (bank, comp)
            receipt_groups.setdefault(key, []).append((party, amt, bank, comp))
        else:
            section = (r["sub_section"] or "OTHER").upper()
            payment_sections.setdefault(section, []).append((party, amt))

    rg_sorted = sorted(receipt_groups.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    rg_list = [(f"{b} {c}".strip(), items) for (b, c), items in rg_sorted]
    ps_list = sorted(payment_sections.items(), key=lambda kv: kv[0])
    return {"opening": opening, "receipt_groups": rg_list, "payment_sections": ps_list}


def export_cash_sheet_xlsx(path: str, iso_date: str) -> None:
    """Write the firm's Cash Sheet in the exact layout of the reference file
    at ``/Users/sayakbiswas/Downloads/Cash Sheet as on 05.06.2026.xlsx``.

    Layout mirrored cell-for-cell:

      - A1:B1 merged = "CASH SHEET",  C1 = "Date: dd-mm-yyyy"
      - A2:B2 merged = "Opening Balance", C2 = opening balance
      - H2:J2 merged = first payment section header (next to the opening)
      - A3..E3 = Sl.No. / Party Name / Amount / Bank / Company
        H3..J3 = Sl.No. / Party Name / Amount
      - Rows 4+: left side = receipts followed by in-line subtotal rows
        (Sl.No. keeps incrementing, Party Name holds the group label,
         Amount holds =SUM(...) of the group's data rows).
        Right side = each payment section as a merged banner row, then a
        column-header row, then data rows, then a Total row with =SUM(...).
      - After the last receipt row, B/C columns carry:
            Total                         =SUM(C2:C{lastReceiptRow})
            Total Payments Received       {receipts_total}
            Total Payments Released       {payments_total}
            Closing Balance               =C{PR}-C{PL}

    Column widths mirror the reference exactly.
    """
    data = _cash_sheet_data(iso_date)
    wb = Workbook(); ws = wb.active; ws.title = "Sheet1"

    # --- Row 1 — CASH SHEET title + date on C1 ---
    ws["A1"] = "CASH SHEET"; ws["A1"].font = Font(bold=True, size=14)
    ws.merge_cells("A1:B1")
    # Reference stores date as "dd-mm-yyyy", not display locale.
    dd = iso_date[8:10]; mm = iso_date[5:7]; yyyy = iso_date[0:4]
    ws["C1"] = f"Date: {dd}-{mm}-{yyyy}"
    ws["C1"].font = _BOLD

    # --- Row 2 — Opening Balance (A2:B2 merged) + opening amount in C2 ---
    ws["A2"] = "Opening Balance"
    ws.merge_cells("A2:B2")
    ws["A2"].font = _BOLD
    c = ws.cell(row=2, column=3, value=float(data["opening"])); c.number_format = _NUM

    # --- Row 3 — column headers (left + right) ---
    left_headers = ["Sl.No.", "Party Name ", "Amount", "Bank ", "Company"]
    for i, h in enumerate(left_headers, 1):
        c = ws.cell(row=3, column=i, value=h); c.font = _BOLD

    right_headers = ["Sl.No.", "Party Name ", "Amount"]
    for i, h in enumerate(right_headers, 8):
        c = ws.cell(row=3, column=i, value=h); c.font = _BOLD

    # --- Rows 4+ — receipts, with subtotal rows embedded ---
    r = 4
    sl = 0
    for label, items in data["receipt_groups"]:
        group_data_start = r
        for party, amt, bank, comp in items:
            sl += 1
            ws.cell(row=r, column=1, value=sl)
            ws.cell(row=r, column=2, value=party)
            c = ws.cell(row=r, column=3, value=float(amt)); c.number_format = _NUM
            ws.cell(row=r, column=4, value=bank)
            ws.cell(row=r, column=5, value=comp)
            r += 1
        sl += 1
        ws.cell(row=r, column=1, value=sl)
        ws.cell(row=r, column=2, value=label).font = _BOLD
        c = ws.cell(row=r, column=3,
                    value=f"=SUM(C{group_data_start}:C{r-1})")
        c.number_format = _NUM; c.font = _BOLD
        r += 1
    last_receipt_row = r - 1

    # --- Grand Total row (B=Total, C=SUM(C2:C{last})) matching the reference ---
    r += 1  # skip a row like the reference does
    total_row = r
    ws.cell(row=r, column=2, value="Total").font = _BOLD
    c = ws.cell(row=r, column=3, value=f"=SUM(C2:C{last_receipt_row})")
    c.number_format = _NUM; c.font = _BOLD
    r += 2  # blank row before the summary block

    receipts_total = sum(amt for _, items in data["receipt_groups"]
                         for _, amt, *_ in items)
    payments_total = sum(amt for _, items in data["payment_sections"]
                         for _, amt in items)

    ws.cell(row=r, column=2, value="Total Payments Received").font = _BOLD
    c = ws.cell(row=r, column=3, value=float(receipts_total)); c.number_format = _NUM; c.font = _BOLD
    pay_recv_row = r; r += 1
    ws.cell(row=r, column=2, value="Total Payments Released").font = _BOLD
    c = ws.cell(row=r, column=3, value=float(payments_total)); c.number_format = _NUM; c.font = _BOLD
    pay_rel_row = r; r += 1
    ws.cell(row=r, column=2, value="Closing Balance").font = _BOLD
    c = ws.cell(row=r, column=3, value=f"=C{pay_recv_row}-C{pay_rel_row}")
    c.number_format = _NUM; c.font = _BOLD

    # --- Right side payment sections (H:J) ---
    # First section banner sits on row 2 (next to Opening Balance),
    # subsequent sections flow downward with a blank-row gap.
    rr = 2
    sections = list(data["payment_sections"])
    for idx, (section, items) in enumerate(sections):
        # Merged banner row
        ws.cell(row=rr, column=8, value=section).font = _BOLD
        ws.merge_cells(start_row=rr, start_column=8, end_row=rr, end_column=10)
        if idx == 0:
            rr += 1  # no column headers for first section when adjacent to row 3
        else:
            rr += 1
            # Column header row for later sections (reference does this)
            for i, h in enumerate(right_headers, 8):
                c = ws.cell(row=rr, column=i, value=h); c.font = _BOLD
            rr += 1

        if idx == 0:
            # The reference's first section writes its own Sl.No/Party/Amount
            # header row on the global row 3 (shared with the left side), so
            # section-1 data starts straight away at row 4.
            if rr < 4:
                rr = 4
        sec_data_start = rr
        for i, (party, amt) in enumerate(items, 1):
            ws.cell(row=rr, column=8, value=i)
            ws.cell(row=rr, column=9, value=party)
            c = ws.cell(row=rr, column=10, value=float(amt)); c.number_format = _NUM
            rr += 1
        # Total line
        ws.cell(row=rr, column=9, value="Total").font = _BOLD
        c = ws.cell(row=rr, column=10,
                    value=f"=SUM(J{sec_data_start}:J{rr-1})")
        c.number_format = _NUM; c.font = _BOLD
        rr += 2  # blank row between sections

    # --- Column widths — mirror the reference exactly ---
    widths = {
        "A": 6.32, "B": 45.87, "C": 16.14, "D": 8.20, "E": 9.14,
        "F": 2.82, "G": 6.32, "H": 6.19, "I": 41.16, "J": 12.11,
    }
    for L, w in widths.items():
        ws.column_dimensions[L].width = w

    wb.save(path)


# ---------- Discounts ----------

def export_discounts_xlsx(path: str, fd: str, td: str, scope: str) -> None:
    db = database.current()
    wb = Workbook(); ws = wb.active; ws.title = "Discounts Allowed"
    ws["A1"] = f"Discounts Allowed — {scope}"; ws["A1"].font = _BOLD
    ws["A2"] = f"{iso_to_display(fd)} to {iso_to_display(td)}"
    headers = ["Party","Company","Voucher date","Voucher type","Vch No.","Discount type","Discount value","Discount amount"]
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=4, column=i, value=h); c.font=_BOLD; c.fill=_FILL_HDR
    rows = db.fetchall(
        "SELECT p.party_name, c.short_code, v.voucher_date, v.voucher_type, v.voucher_no, "
        "       v.discount_type, v.discount_value, v.discount_amount "
        "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
        "LEFT JOIN companies c ON c.company_id=v.company_id "
        "WHERE v.discount_amount > 0 AND v.voucher_date BETWEEN ? AND ? "
        "ORDER BY p.party_name, v.voucher_date", (fd, td))
    r = 5; first = r
    for row in rows:
        ws.cell(row=r, column=1, value=row["party_name"] or "")
        ws.cell(row=r, column=2, value=row["short_code"] or "")
        ws.cell(row=r, column=3, value=iso_to_display(row["voucher_date"]))
        ws.cell(row=r, column=4, value=row["voucher_type"])
        ws.cell(row=r, column=5, value=row["voucher_no"] or "")
        ws.cell(row=r, column=6, value=row["discount_type"])
        c = ws.cell(row=r, column=7, value=float(row["discount_value"])); c.number_format = _NUM
        c = ws.cell(row=r, column=8, value=float(row["discount_amount"])); c.number_format = _NUM
        r += 1
    last = r - 1
    ws.cell(row=r+1, column=7, value="Total").font = _BOLD
    c = ws.cell(row=r+1, column=8, value=f"=SUM(H{first}:H{last})"); c.number_format = _NUM; c.font = _BOLD
    _autofit(ws, [36, 10, 14, 14, 20, 14, 16, 18])
    ws.freeze_panes = "A5"
    wb.save(path)
