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
        ws.cell(row=r, column=3, value=f"Subtotal: {last_party}").font = _BOLD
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
    ws.merge_cells("A1:G1"); ws["A1"].value = comp["legal_name"]; ws["A1"].font = Font(bold=True, size=14); ws["A1"].alignment = _CTR
    ws.merge_cells("A2:G2"); ws["A2"].value = comp["address"];     ws["A2"].alignment = _CTR
    ws.merge_cells("A3:G3"); ws["A3"].value = f"{comp['state_pin']} · UDYAM {comp['udyam_no']} · CIN {comp['cin_no']}"; ws["A3"].alignment = _CTR
    ws.merge_cells("A4:G4"); ws["A4"].value = f"E-Mail: {comp['email']}"; ws["A4"].alignment = _CTR
    ws.merge_cells("A6:G6"); ws["A6"].value = party["party_name"]; ws["A6"].font = Font(bold=True, size=12); ws["A6"].alignment = _CTR
    ws.merge_cells("A7:G7"); ws["A7"].value = f"Ledger Account · {party['address'] or ''}"; ws["A7"].alignment = _CTR
    ws.merge_cells("A8:G8"); ws["A8"].value = f"{iso_to_display(fd)} to {iso_to_display(td)}"; ws["A8"].alignment = _CTR

    r = 10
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

def export_cash_sheet_xlsx(path: str, iso_date: str) -> None:
    db = database.current()
    wb = Workbook(); ws = wb.active; ws.title = "Cash Sheet"
    ws["A1"] = "CASH SHEET"; ws["A1"].font = Font(bold=True, size=14)
    ws["C1"] = f"Date: {iso_to_display(iso_date)}"
    rows = db.fetchall(
        "SELECT v.voucher_type, v.sub_section, v.payment_mode, v.gross_amount, "
        "       c.short_code, p.party_name, v.narration "
        "FROM vouchers v LEFT JOIN companies c ON c.company_id=v.company_id "
        "LEFT JOIN parties p ON p.party_id=v.party_id "
        "WHERE v.voucher_date=? AND v.voucher_type IN "
        "      ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT') "
        "ORDER BY v.voucher_id", (iso_date,))
    r = 3
    for i, h in enumerate(["Sl.No.","Party / Head","Section","Mode","Company","Amount",
                            "Inflow","Outflow"], 1):
        c = ws.cell(row=r, column=i, value=h); c.font=_BOLD; c.fill=_FILL_HDR; c.border=_BOX
    ws.column_dimensions["G"].hidden = True
    ws.column_dimensions["H"].hidden = True
    r += 1
    first = r
    for i, row in enumerate(rows, 1):
        ws.cell(row=r, column=1, value=i)
        label = row["party_name"] or ""
        if row["narration"]: label += f" — {row['narration']}"
        ws.cell(row=r, column=2, value=label)
        ws.cell(row=r, column=3, value=row["sub_section"] or "")
        ws.cell(row=r, column=4, value=row["payment_mode"] or "")
        ws.cell(row=r, column=5, value=row["short_code"] or "")
        c = ws.cell(row=r, column=6, value=float(row["gross_amount"])); c.number_format = _NUM
        is_in = row["voucher_type"] in ("CASH_IN","RECEIPT")
        ws.cell(row=r, column=7, value=float(row["gross_amount"]) if is_in else 0).number_format = _NUM
        ws.cell(row=r, column=8, value=float(row["gross_amount"]) if not is_in else 0).number_format = _NUM
        for col in range(1, 7):
            ws.cell(row=r, column=col).border = _BOX
        r += 1
    last = r - 1
    r += 1
    ws.cell(row=r, column=2, value="Total Payments Received").font = _BOLD
    c = ws.cell(row=r, column=6, value=f"=SUM(G{first}:G{last})"); c.number_format = _NUM; c.font = _BOLD
    r += 1
    ws.cell(row=r, column=2, value="Total Payments Released").font = _BOLD
    c = ws.cell(row=r, column=6, value=f"=SUM(H{first}:H{last})"); c.number_format = _NUM; c.font = _BOLD
    r += 1
    ws.cell(row=r, column=2, value="Net Movement").font = _BOLD
    c = ws.cell(row=r, column=6, value=f"=F{r-2}-F{r-1}"); c.number_format = _NUM; c.font = _BOLD
    for rr in (r-2, r-1, r):
        for col in range(1, 7):
            ws.cell(row=rr, column=col).fill = _FILL_HDR
            ws.cell(row=rr, column=col).border = _BOX
    _autofit(ws, [8, 48, 22, 10, 10, 18, 0, 0])
    ws.freeze_panes = "A4"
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
