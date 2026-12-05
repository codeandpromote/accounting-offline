"""Ledger statement view matching uploaded Tally-style layout."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from ..exports.excel_export import export_ledger_xlsx
from ..exports.pdf_export import export_ledger_pdf
from .common import fmt_amt, iso_to_display


class LedgerPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(12,12,12,12)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Company:"))
        self.cb_company = QtWidgets.QComboBox()
        top.addWidget(self.cb_company)
        top.addWidget(QtWidgets.QLabel("Party:"))
        self.cb_party = QtWidgets.QComboBox(); self.cb_party.setMinimumWidth(320)
        top.addWidget(self.cb_party)
        top.addWidget(QtWidgets.QLabel("From:"))
        self.d_from = QtWidgets.QDateEdit(QtCore.QDate(2026,4,1)); self.d_from.setCalendarPopup(True); self.d_from.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_from)
        top.addWidget(QtWidgets.QLabel("To:"))
        self.d_to = QtWidgets.QDateEdit(QtCore.QDate(2026,11,25)); self.d_to.setCalendarPopup(True); self.d_to.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_to)
        btn = QtWidgets.QPushButton("Show"); btn.clicked.connect(self._reload); top.addWidget(btn)
        btn_x = QtWidgets.QPushButton("Export Excel"); btn_x.clicked.connect(self._export_xlsx); top.addWidget(btn_x)
        btn_p = QtWidgets.QPushButton("Export PDF"); btn_p.clicked.connect(self._export_pdf); top.addWidget(btn_p)
        top.addStretch(1)
        v.addLayout(top)

        self.header = QtWidgets.QLabel(""); self.header.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(self.header)

        self.tbl = QtWidgets.QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Date","To/By","Particulars","Vch Type","Vch No.","Debit","Credit"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setSortingEnabled(True)
        self.tbl.setAlternatingRowColors(True)
        v.addWidget(self.tbl, 1)

        self.footer = QtWidgets.QLabel("")
        self.footer.setStyleSheet("font-weight:600; padding: 6px;")
        v.addWidget(self.footer)

        self._reload_combos()
        QtCore.QTimer.singleShot(0, self._reload)

    def _reload_combos(self):
        db = database.current()
        self.cb_company.clear()
        for r in db.fetchall("SELECT company_id,short_code,legal_name FROM companies WHERE is_active=1"):
            self.cb_company.addItem(f"{r['short_code']} — {r['legal_name']}", r["company_id"])
        self.cb_party.clear()
        for r in db.fetchall("SELECT party_id,party_name FROM parties ORDER BY party_name"):
            self.cb_party.addItem(r["party_name"], r["party_id"])
        # default to BABA AGRO FOOD LIMITED so uploaded ledger shows immediately
        idx = self.cb_party.findText("BABA AGRO FOOD LIMITED")
        if idx >= 0:
            self.cb_party.setCurrentIndex(idx)

    def _reload(self):
        db = database.current()
        cid = self.cb_company.currentData()
        pid = self.cb_party.currentData()
        fd = self.d_from.date().toString("yyyy-MM-dd")
        td = self.d_to.date().toString("yyyy-MM-dd")
        comp = db.fetchone("SELECT * FROM companies WHERE company_id=?", (cid,))
        party = db.fetchone("SELECT * FROM parties WHERE party_id=?", (pid,))
        self.header.setText(
            f"<div style='text-align:center'>"
            f"<b>{comp['legal_name']}</b><br>"
            f"{comp['address']}<br>{comp['state_pin']}<br>"
            f"UDYAM: {comp['udyam_no']} &nbsp;·&nbsp; CIN: {comp['cin_no']}<br>"
            f"E-Mail: {comp['email']}<br><br>"
            f"<b>{party['party_name']}</b> &nbsp; "
            f"Ledger Account &nbsp; "
            f"<small>{party['address'] or ''}</small><br>"
            f"{iso_to_display(fd)} to {iso_to_display(td)}"
            f"</div>"
        )
        rows = db.fetchall(
            "SELECT entry_date, to_by, particulars, vch_type_label, vch_no, debit, credit "
            "FROM voucher_ledger_lines WHERE party_id=? AND company_id=? "
            "AND entry_date BETWEEN ? AND ? ORDER BY entry_date, line_id",
            (pid, cid, fd, td))
        self.tbl.setSortingEnabled(False)
        self.tbl.setRowCount(0)
        tot_d = tot_c = 0.0
        for r in rows:
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            date_it = QtWidgets.QTableWidgetItem(iso_to_display(r["entry_date"]))
            date_it.setData(QtCore.Qt.UserRole, r["entry_date"])  # ISO for sort
            self.tbl.setItem(i, 0, date_it)
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["to_by"]))
            self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["particulars"]))
            self.tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(r["vch_type_label"] or ""))
            self.tbl.setItem(i, 4, QtWidgets.QTableWidgetItem(r["vch_no"] or ""))
            dit = QtWidgets.QTableWidgetItem()
            dit.setData(QtCore.Qt.DisplayRole, float(r["debit"]) if r["debit"] else 0.0)
            dit.setText(fmt_amt(r["debit"]) if r["debit"] else "")
            dit.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            cit = QtWidgets.QTableWidgetItem()
            cit.setData(QtCore.Qt.DisplayRole, float(r["credit"]) if r["credit"] else 0.0)
            cit.setText(fmt_amt(r["credit"]) if r["credit"] else "")
            cit.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, 5, dit); self.tbl.setItem(i, 6, cit)
            tot_d += r["debit"]; tot_c += r["credit"]
        self.tbl.setSortingEnabled(True)
        bal = tot_d - tot_c
        close_label = "By Closing Balance" if bal >= 0 else "To Closing Balance"
        close_amt = abs(bal)
        grand = max(tot_d, tot_c + close_amt) if bal >= 0 else max(tot_d + close_amt, tot_c)
        self.footer.setText(
            f"Total Debit: {fmt_amt(tot_d)}   |   Total Credit: {fmt_amt(tot_c)}   |   "
            f"{close_label}: {fmt_amt(close_amt)}   |   Grand Total: {fmt_amt(grand)}")

    def _export_xlsx(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Ledger as Excel", "ledger.xlsx", "Excel (*.xlsx)")
        if not path: return
        export_ledger_xlsx(path,
                          self.cb_company.currentData(),
                          self.cb_party.currentData(),
                          self.d_from.date().toString("yyyy-MM-dd"),
                          self.d_to.date().toString("yyyy-MM-dd"))
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def _export_pdf(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Ledger as PDF", "ledger.pdf", "PDF (*.pdf)")
        if not path: return
        export_ledger_pdf(path,
                         self.cb_company.currentData(),
                         self.cb_party.currentData(),
                         self.d_from.date().toString("yyyy-MM-dd"),
                         self.d_to.date().toString("yyyy-MM-dd"))
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def refresh(self, f: dict):
        cid = f.get("company_id")
        if cid is not None:
            idx = self.cb_company.findData(cid)
            if idx >= 0: self.cb_company.setCurrentIndex(idx)
        self.d_from.setDate(QtCore.QDate.fromString(f["from_date"], "yyyy-MM-dd"))
        self.d_to.setDate(QtCore.QDate.fromString(f["to_date"], "yyyy-MM-dd"))
        self._reload()
