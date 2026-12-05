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
        bx = QtWidgets.QPushButton("Export Excel"); bx.clicked.connect(self._export_xlsx); btns.addWidget(bx)
        bp = QtWidgets.QPushButton("Export PDF");   bp.clicked.connect(self._export_pdf);  btns.addWidget(bp)
        btns.addStretch(1)
        v.addLayout(btns)
        v.addStretch(1)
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
