"""Reports hub: Trial Balance, P&L, Balance Sheet, Aging, and party/co. ledgers."""
from __future__ import annotations
from PySide6 import QtCore, QtWidgets

from .. import database, reports as rep
from ..exports import excel_export, pdf_export
from .common import fmt_amt, iso_to_display


class ReportsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(16,16,16,16)
        root.addWidget(QtWidgets.QLabel("<h2>Reports & Exports</h2>"))

        tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._financial_tab(), "Financial Statements")
        tabs.addTab(self._legacy_tab(),    "Operational Exports")
        root.addWidget(tabs, 1)

    # ----------------------------- Financial statements ----------------------------- #
    def _financial_tab(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Company:"))
        self.fs_company = QtWidgets.QComboBox(); self.fs_company.addItem("— All —", None)
        self._load_company_combo(self.fs_company)
        row.addWidget(self.fs_company)
        row.addWidget(QtWidgets.QLabel("From:"))
        self.fs_from = QtWidgets.QDateEdit(QtCore.QDate(2026,4,1)); self.fs_from.setCalendarPopup(True); self.fs_from.setDisplayFormat("dd-MMM-yy")
        row.addWidget(self.fs_from)
        row.addWidget(QtWidgets.QLabel("To:"))
        self.fs_to = QtWidgets.QDateEdit(QtCore.QDate(2027,3,31)); self.fs_to.setCalendarPopup(True); self.fs_to.setDisplayFormat("dd-MMM-yy")
        row.addWidget(self.fs_to)
        b_run = QtWidgets.QPushButton("Run"); b_run.clicked.connect(self._refresh_fs)
        row.addWidget(b_run); row.addStretch(1)
        v.addLayout(row)

        self.fs_tabs = QtWidgets.QTabWidget()
        self.tb_table = self._make_table(["Account / Head", "Debit", "Credit"])
        self.pl_table = self._make_table(["Head", "Amount"])
        self.bs_table = self._make_table(["Head", "Amount"])
        self.ag_table = self._make_table(["Party", "Current", "1-30", "31-60", "61-90", ">90", "Total"])
        self.fs_tabs.addTab(self._wrap_with_export(self.tb_table, "Trial Balance", "tb"), "Trial Balance")
        self.fs_tabs.addTab(self._wrap_with_export(self.pl_table, "Profit & Loss", "pl"), "P&L")
        self.fs_tabs.addTab(self._wrap_with_export(self.bs_table, "Balance Sheet", "bs"), "Balance Sheet")
        self.fs_tabs.addTab(self._wrap_with_export(self.ag_table, "Party Aging",   "ag"), "Party Aging")
        v.addWidget(self.fs_tabs, 1)

        self._refresh_fs()
        return w

    def _wrap_with_export(self, table, title, kind):
        wrap = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(wrap); lay.setContentsMargins(0,0,0,0)
        lay.addWidget(table, 1)
        btns = QtWidgets.QHBoxLayout()
        b_csv = QtWidgets.QPushButton(f"Export {title} as CSV")
        b_csv.clicked.connect(lambda: self._export_fs_csv(kind, title))
        b_pdf = QtWidgets.QPushButton(f"Export {title} as PDF")
        b_pdf.clicked.connect(lambda: self._export_fs_pdf(kind, title))
        btns.addStretch(1); btns.addWidget(b_csv); btns.addWidget(b_pdf)
        lay.addLayout(btns)
        return wrap

    def _fs_rows(self, kind):
        cid = self.fs_company.currentData()
        fd  = self.fs_from.date().toString("yyyy-MM-dd")
        td  = self.fs_to.date().toString("yyyy-MM-dd")
        if kind == "tb": return (["Head","Debit","Credit"], rep.trial_balance(cid, fd, td), (1,2), fd, td)
        if kind == "pl": return (["Head","Amount"],          rep.profit_and_loss(cid, fd, td), (1,), fd, td)
        if kind == "bs": return (["Head","Amount"],          rep.balance_sheet(cid, fd, td),   (1,), fd, td)
        return (["Party","Current","1-30","31-60","61-90",">90","Total"],
                rep.aging(cid, td), (1,2,3,4,5,6), fd, td)

    def _export_fs_csv(self, kind, title):
        import csv
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save CSV", f"{kind}.csv", "CSV (*.csv)")
        if not path: return
        headers, rows, _, _, _ = self._fs_rows(kind)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(headers)
            for r in rows:
                w.writerow(["" if v is None else v for v in r])
        QtWidgets.QMessageBox.information(self, "Saved", path)

    def _make_table(self, cols):
        t = QtWidgets.QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        hh = t.horizontalHeader()
        # First column (text) stretches, money cols size to content with a minimum.
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for c in range(1, len(cols)):
            hh.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeToContents)
        hh.setMinimumSectionSize(100)
        hh.setStretchLastSection(False)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setAlternatingRowColors(True)
        t.setSortingEnabled(True)
        return t

    def _load_company_combo(self, cb):
        for r in database.current().fetchall("SELECT company_id, short_code FROM companies ORDER BY short_code"):
            cb.addItem(r["short_code"], r["company_id"])

    def _refresh_fs(self):
        cid = self.fs_company.currentData()
        fd  = self.fs_from.date().toString("yyyy-MM-dd")
        td  = self.fs_to.date().toString("yyyy-MM-dd")
        self._fill_table(self.tb_table, rep.trial_balance(cid, fd, td), money_cols=(1,2))
        self._fill_table(self.pl_table, rep.profit_and_loss(cid, fd, td), money_cols=(1,))
        self._fill_table(self.bs_table, rep.balance_sheet(cid, fd, td),   money_cols=(1,))
        self._fill_table(self.ag_table, rep.aging(cid, td), money_cols=(1,2,3,4,5,6))

    def _fill_table(self, t, rows, money_cols=()):
        t.setSortingEnabled(False)
        t.setRowCount(0)
        for r in rows:
            i = t.rowCount(); t.insertRow(i)
            is_total = str(r[0]).lower().startswith(("total","grand","net profit","net loss"))
            for c, val in enumerate(r):
                if c in money_cols and isinstance(val, (int, float)):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.DisplayRole, float(val) if val else 0.0)
                    if not val:
                        it.setText("")
                    else:
                        it.setText(fmt_amt(val))
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                else:
                    it = QtWidgets.QTableWidgetItem(str(val) if val is not None else "")
                if is_total:
                    f = it.font(); f.setBold(True); it.setFont(f)
                t.setItem(i, c, it)
        t.setSortingEnabled(True)

    def _export_fs_pdf(self, kind, title):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save PDF", f"{kind}.pdf", "PDF (*.pdf)")
        if not path: return
        cid = self.fs_company.currentData()
        fd  = self.fs_from.date().toString("yyyy-MM-dd")
        td  = self.fs_to.date().toString("yyyy-MM-dd")
        if kind == "tb":
            pdf_export.export_financial_pdf(path, title, ["Account / Head","Debit","Credit"],
                                            rep.trial_balance(cid, fd, td), fd, td, money_cols=(1,2))
        elif kind == "pl":
            pdf_export.export_financial_pdf(path, title, ["Head","Amount"],
                                            rep.profit_and_loss(cid, fd, td), fd, td, money_cols=(1,))
        elif kind == "bs":
            pdf_export.export_financial_pdf(path, title, ["Head","Amount"],
                                            rep.balance_sheet(cid, fd, td), fd, td, money_cols=(1,))
        else:
            pdf_export.export_financial_pdf(
                path, title,
                ["Party","Current","1-30","31-60","61-90",">90","Total"],
                rep.aging(cid, td), fd, td, money_cols=(1,2,3,4,5,6))
        QtWidgets.QMessageBox.information(self, "Saved", path)

    # ----------------------------- Operational exports (legacy) ----------------------------- #
    def _legacy_tab(self):
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        f = QtWidgets.QFormLayout()
        self.cb_report = QtWidgets.QComboBox()
        self.cb_report.addItems([
            "Sundry Debtors — Pending Bills (Dr)",
            "Sundry Creditors — Pending Bills (Cr)",
            "Pending Bills — Both (Dr + Cr)",
            "Ledger Statement (Party)",
            "Cash Sheet (Daily)",
            "Discount Allowed — Party/Company/Combined",
        ])
        self.cb_scope = QtWidgets.QComboBox()
        self.cb_scope.addItems(["Party-wise", "Company-wise", "Combined"])
        self.d_from = QtWidgets.QDateEdit(QtCore.QDate(2026, 4, 1)); self.d_from.setDisplayFormat("dd-MMM-yy"); self.d_from.setCalendarPopup(True)
        self.d_to   = QtWidgets.QDateEdit(QtCore.QDate(2026,11,25)); self.d_to.setDisplayFormat("dd-MMM-yy");   self.d_to.setCalendarPopup(True)
        self.cb_party   = QtWidgets.QComboBox()
        self.cb_company = QtWidgets.QComboBox()
        self._load_combos()
        f.addRow("Report",       self.cb_report)
        f.addRow("Scope",        self.cb_scope)
        f.addRow("From",         self.d_from)
        f.addRow("To",           self.d_to)
        f.addRow("Company (opt)", self.cb_company)
        f.addRow("Party (opt)",   self.cb_party)
        hint = QtWidgets.QLabel("<small>Need a per-operator breakdown? Open <b>Vouchers</b> — it filters by Posted by.</small>")
        f.addRow("", hint)
        v.addLayout(f)
        btns = QtWidgets.QHBoxLayout()
        bv = QtWidgets.QPushButton("Preview"); bv.clicked.connect(self._preview_legacy); btns.addWidget(bv)
        bx = QtWidgets.QPushButton("Export Excel"); bx.clicked.connect(self._export_xlsx); btns.addWidget(bx)
        bp = QtWidgets.QPushButton("Export PDF");   bp.clicked.connect(self._export_pdf);  btns.addWidget(bp)
        btns.addStretch(1)
        v.addLayout(btns)
        self.lg_status = QtWidgets.QLabel("")
        v.addWidget(self.lg_status)
        self.lg_preview = QtWidgets.QTableWidget(0, 1)
        self.lg_preview.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.lg_preview.setAlternatingRowColors(True)
        self.lg_preview.verticalHeader().setVisible(False)
        v.addWidget(self.lg_preview, 1)
        self.cb_report.currentIndexChanged.connect(self._preview_legacy)
        self.d_from.dateChanged.connect(self._preview_legacy)
        self.d_to.dateChanged.connect(self._preview_legacy)
        self.cb_company.currentIndexChanged.connect(self._preview_legacy)
        self.cb_party.currentIndexChanged.connect(self._preview_legacy)
        self.cb_scope.currentIndexChanged.connect(self._preview_legacy)
        QtCore.QTimer.singleShot(0, self._preview_legacy)
        return w

    def _load_combos(self):
        db = database.current()
        self.cb_company.clear(); self.cb_company.addItem("— All —", None)
        for r in db.fetchall("SELECT company_id, short_code FROM companies"):
            self.cb_company.addItem(r["short_code"], r["company_id"])
        self.cb_party.clear(); self.cb_party.addItem("— All —", None)
        for r in db.fetchall("SELECT party_id, party_name FROM parties ORDER BY party_name"):
            self.cb_party.addItem(r["party_name"], r["party_id"])

    def _get_path(self, ext):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save report", f"report.{ext}", f"{ext.upper()} (*.{ext})")
        return path

    def _export_xlsx(self):
        rep_i = self.cb_report.currentIndex()
        fd = self.d_from.date().toString("yyyy-MM-dd"); td = self.d_to.date().toString("yyyy-MM-dd")
        path = self._get_path("xlsx")
        if not path: return
        if rep_i == 0:   excel_export.export_pending_bills_xlsx(path, td, view="debtors")
        elif rep_i == 1: excel_export.export_pending_bills_xlsx(path, td, view="creditors")
        elif rep_i == 2: excel_export.export_pending_bills_xlsx(path, td, view="both")
        elif rep_i == 3: excel_export.export_ledger_xlsx(path, self.cb_company.currentData() or 1,
                                                         self.cb_party.currentData() or 1, fd, td)
        elif rep_i == 4: excel_export.export_cash_sheet_xlsx(path, td)
        else:            excel_export.export_discounts_xlsx(path, fd, td, self.cb_scope.currentText())
        QtWidgets.QMessageBox.information(self, "Saved", path)

    def _export_pdf(self):
        rep_i = self.cb_report.currentIndex()
        fd = self.d_from.date().toString("yyyy-MM-dd"); td = self.d_to.date().toString("yyyy-MM-dd")
        path = self._get_path("pdf")
        if not path: return
        if rep_i == 0:   pdf_export.export_pending_bills_pdf(path, td, view="debtors")
        elif rep_i == 1: pdf_export.export_pending_bills_pdf(path, td, view="creditors")
        elif rep_i == 2: pdf_export.export_pending_bills_pdf(path, td, view="both")
        elif rep_i == 3: pdf_export.export_ledger_pdf(path, self.cb_company.currentData() or 1,
                                                      self.cb_party.currentData() or 1, fd, td)
        elif rep_i == 4: pdf_export.export_cash_sheet_pdf(path, td)
        else:            pdf_export.export_discounts_pdf(path, fd, td, self.cb_scope.currentText())
        QtWidgets.QMessageBox.information(self, "Saved", path)

    # -------- Inline preview for legacy exports -------- #
    def _preview_legacy(self):
        try:
            rep_i = self.cb_report.currentIndex()
            fd = self.d_from.date().toString("yyyy-MM-dd")
            td = self.d_to.date().toString("yyyy-MM-dd")
            cid = self.cb_company.currentData()
            pid = self.cb_party.currentData()
            if rep_i == 0:   headers, rows = self._prev_pending("debtors", td)
            elif rep_i == 1: headers, rows = self._prev_pending("creditors", td)
            elif rep_i == 2: headers, rows = self._prev_pending("both", td)
            elif rep_i == 3: headers, rows = self._prev_ledger(cid or 1, pid or 1, fd, td)
            elif rep_i == 4: headers, rows = self._prev_cash_sheet(td)
            else:            headers, rows = self._prev_discounts(fd, td, self.cb_scope.currentText())
        except Exception as e:
            self.lg_status.setText(f"Preview error: {e}")
            self.lg_preview.setRowCount(0); self.lg_preview.setColumnCount(0)
            return
        self._fill_preview(headers, rows)
        self.lg_status.setText(f"{len(rows)} row(s)")

    def _fill_preview(self, headers, rows):
        t = self.lg_preview
        t.clear()
        t.setColumnCount(len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setRowCount(len(rows))
        hh = t.horizontalHeader()
        for i in range(len(headers)):
            hh.setSectionResizeMode(i, QtWidgets.QHeaderView.ResizeToContents)
        if headers:
            hh.setSectionResizeMode(min(2, len(headers)-1), QtWidgets.QHeaderView.Stretch)
        for r, row in enumerate(rows):
            is_total = any(isinstance(v, str) and v.strip().lower().startswith(
                ("subtotal", "grand total", "total ", "total:")) for v in row)
            for c, val in enumerate(row):
                if isinstance(val, (int, float)):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.DisplayRole, float(val))
                    it.setText(fmt_amt(val) if val else "")
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                else:
                    it = QtWidgets.QTableWidgetItem("" if val is None else str(val))
                if is_total:
                    f = it.font(); f.setBold(True); it.setFont(f)
                t.setItem(r, c, it)

    def _prev_pending(self, view, as_on_iso):
        db = database.current()
        where = "b.status<>'SETTLED'"
        if view == "debtors":   where += " AND b.dr_cr='Dr'"
        elif view == "creditors": where += " AND b.dr_cr='Cr'"
        rows = db.fetchall(
            "SELECT p.party_name, b.bill_date, b.ref_no, b.opening_amount, "
            "       b.pending_amount, b.dr_cr, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            f"WHERE {where} ORDER BY p.party_name, b.bill_date")
        if view == "both":
            headers = ["Date","Ref","Party","Debit Opening","Credit Opening",
                       "Debit Pending","Credit Pending","Due"]
        else:
            headers = ["Date","Ref","Party","Opening","Pending","Due"]
        out = []
        last = None; dr=cr=op=pe=0.0
        grand = [0.0]*4
        for r in rows:
            party = r["party_name"]
            if last and party != last:
                if view == "both":
                    out.append(["", "", f"Subtotal: {last}", dr, cr, op, pe, ""])
                else:
                    out.append(["", "", f"Subtotal: {last}", dr, op, ""])
                dr=cr=op=pe=0.0
            if view == "both":
                d_op = r["opening_amount"] if r["dr_cr"]=="Dr" else 0
                c_op = r["opening_amount"] if r["dr_cr"]=="Cr" else 0
                d_pe = r["pending_amount"] if r["dr_cr"]=="Dr" else 0
                c_pe = r["pending_amount"] if r["dr_cr"]=="Cr" else 0
                out.append([iso_to_display(r["bill_date"]), r["ref_no"] or "", party,
                            d_op, c_op, d_pe, c_pe, iso_to_display(r["due_date"])])
                dr += d_op; cr += c_op; op += d_pe; pe += c_pe
                grand[0] += d_op; grand[1] += c_op; grand[2] += d_pe; grand[3] += c_pe
            else:
                out.append([iso_to_display(r["bill_date"]), r["ref_no"] or "", party,
                            float(r["opening_amount"]), float(r["pending_amount"]),
                            iso_to_display(r["due_date"])])
                dr += float(r["opening_amount"]); op += float(r["pending_amount"])
                grand[0] += float(r["opening_amount"]); grand[2] += float(r["pending_amount"])
            last = party
        if last:
            if view == "both":
                out.append(["", "", f"Subtotal: {last}", dr, cr, op, pe, ""])
                out.append(["", "", "Grand Total", grand[0], grand[1], grand[2], grand[3], ""])
            else:
                out.append(["", "", f"Subtotal: {last}", dr, op, ""])
                out.append(["", "", "Grand Total", grand[0], grand[2], ""])
        return headers, out

    def _prev_ledger(self, company_id, party_id, fd, td):
        db = database.current()
        rows = db.fetchall(
            "SELECT entry_date, to_by, particulars, vch_type_label, vch_no, debit, credit "
            "FROM voucher_ledger_lines WHERE company_id=? AND party_id=? "
            "AND entry_date BETWEEN ? AND ? ORDER BY entry_date, line_id",
            (company_id, party_id, fd, td))
        headers = ["Date","To/By","Particulars","Type","Vch #","Debit","Credit"]
        out = []
        tdr = tcr = 0.0
        for r in rows:
            out.append([iso_to_display(r["entry_date"]), r["to_by"] or "",
                        r["particulars"] or "", r["vch_type_label"] or "",
                        r["vch_no"] or "", float(r["debit"] or 0), float(r["credit"] or 0)])
            tdr += float(r["debit"] or 0); tcr += float(r["credit"] or 0)
        out.append(["", "", "Total", "", "", tdr, tcr])
        return headers, out

    def _prev_cash_sheet(self, iso_date):
        from ..exports.excel_export import _cash_sheet_data
        data = _cash_sheet_data(iso_date)
        headers = ["Sl.No.","Party Name","Amount","Bank","Company",
                   "", "Sl.No.","Party Name","Amount"]
        # Build both sides, then merge row-by-row (zip-longest style)
        left = [["", "Opening Balance", data["opening"], "", ""]]
        sl = 0
        receipts_total = 0.0
        for label, items in data["receipt_groups"]:
            gtot = 0.0
            for party, amt, bank, comp in items:
                sl += 1
                left.append([sl, party, amt, bank, comp])
                gtot += amt
            sl += 1
            left.append([sl, f"Subtotal: {label}", gtot, "", ""])
            receipts_total += gtot
        left.append(["", "Total Receipts", receipts_total, "", ""])
        payments_total = sum(amt for _, items in data["payment_sections"] for _, amt in items)
        left.append(["", "Total Payments Released", payments_total, "", ""])
        left.append(["", "Closing Balance",
                     data["opening"] + receipts_total - payments_total, "", ""])

        right = []
        for section, items in data["payment_sections"]:
            right.append([section, "", "", ""])
            right.append(["Sl.No.", "Party Name", "Amount", "section-head"])
            tot = 0.0
            for i, (party, amt) in enumerate(items, 1):
                right.append([i, party, amt, ""])
                tot += amt
            right.append(["", "Total", tot, "total"])
            right.append(["", "", "", "spacer"])

        n = max(len(left), len(right))
        out = []
        for i in range(n):
            lrow = left[i] if i < len(left) else ["", "", "", "", ""]
            rrow = right[i] if i < len(right) else ["", "", "", ""]
            out.append(lrow + [""] + rrow[:3])
        return headers, out

    def _prev_discounts(self, fd, td, scope):
        db = database.current()
        rows = db.fetchall(
            "SELECT p.party_name, c.short_code, v.voucher_date, v.voucher_type, "
            "       v.voucher_no, v.discount_type, v.discount_value, v.discount_amount "
            "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
            "LEFT JOIN companies c ON c.company_id=v.company_id "
            "WHERE v.discount_amount > 0 AND v.voucher_date BETWEEN ? AND ? "
            "ORDER BY p.party_name, v.voucher_date", (fd, td))
        headers = ["Party","Company","Date","Type","Vch #","Disc. type","Disc. value","Disc. amount"]
        out = []; total = 0.0
        for r in rows:
            amt = float(r["discount_amount"] or 0)
            out.append([r["party_name"] or "", r["short_code"] or "",
                        iso_to_display(r["voucher_date"]), r["voucher_type"],
                        r["voucher_no"] or "", r["discount_type"],
                        float(r["discount_value"] or 0), amt])
            total += amt
        out.append(["", "", "", "", "", "", "Total", total])
        return headers, out

    def refresh(self, f):
        self._load_combos()
        # Sync Financial Statements pickers to the global toolbar
        cid = f.get("company_id")
        if cid is None:
            self.fs_company.setCurrentIndex(0)  # — All —
        else:
            i = self.fs_company.findData(cid)
            if i >= 0: self.fs_company.setCurrentIndex(i)
        self.fs_from.setDate(QtCore.QDate.fromString(f["from_date"], "yyyy-MM-dd"))
        self.fs_to.setDate(QtCore.QDate.fromString(f["to_date"],   "yyyy-MM-dd"))
        # Sync legacy tab too
        if cid is None:
            self.cb_company.setCurrentIndex(0)
        else:
            i = self.cb_company.findData(cid)
            if i >= 0: self.cb_company.setCurrentIndex(i)
        self.d_from.setDate(QtCore.QDate.fromString(f["from_date"], "yyyy-MM-dd"))
        self.d_to.setDate(QtCore.QDate.fromString(f["to_date"],     "yyyy-MM-dd"))
        self._refresh_fs()
        self._preview_legacy()
