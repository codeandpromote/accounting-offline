"""Sundry Debtors — pending bills + aging, matching uploaded report layout."""
from __future__ import annotations
from datetime import date, datetime
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from ..exports.excel_export import export_debtors_xlsx
from ..exports.pdf_export import export_debtors_pdf
from .common import fmt_amt, iso_to_display, overdue_days


class DebtorsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(12,12,12,12)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("As on:"))
        self.d_as_on = QtWidgets.QDateEdit(QtCore.QDate(2026, 11, 25))
        self.d_as_on.setCalendarPopup(True); self.d_as_on.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_as_on)
        top.addWidget(QtWidgets.QLabel("Min overdue (days):"))
        self.min_over = QtWidgets.QSpinBox(); self.min_over.setRange(0, 9999); self.min_over.setValue(0)
        top.addWidget(self.min_over)
        top.addWidget(QtWidgets.QLabel("Type:"))
        self.cb_type = QtWidgets.QComboBox(); self.cb_type.addItems(["All", "Dr only", "Cr only"])
        top.addWidget(self.cb_type)
        btn = QtWidgets.QPushButton("Refresh"); btn.clicked.connect(self._reload); top.addWidget(btn)
        bx = QtWidgets.QPushButton("Export Excel"); bx.clicked.connect(self._export_x); top.addWidget(bx)
        bp = QtWidgets.QPushButton("Export PDF"); bp.clicked.connect(self._export_p); top.addWidget(bp)
        top.addStretch(1)
        v.addLayout(top)

        self.header = QtWidgets.QLabel("<b>Group : Sundry Debtors</b> &nbsp;&nbsp; <i>Details of: Pending Bills</i>")
        self.header.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(self.header)

        self.tbl = QtWidgets.QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Date","Ref No.","Party","Opening","Pending","Due on","Overdue days"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.tbl, 1)

        self.footer = QtWidgets.QLabel("")
        self.footer.setStyleSheet("font-weight:600; padding: 6px;")
        v.addWidget(self.footer)

        QtCore.QTimer.singleShot(0, self._reload)

    def _reload(self):
        db = database.current()
        as_on = self.d_as_on.date().toString("yyyy-MM-dd")
        min_over = self.min_over.value()
        type_sel = self.cb_type.currentIndex()

        where = ["b.status <> 'SETTLED'"]
        params: list = []
        if type_sel == 1: where.append("b.dr_cr = 'Dr'")
        elif type_sel == 2: where.append("b.dr_cr = 'Cr'")
        rows = db.fetchall(
            "SELECT p.party_name, p.address, b.bill_date, b.ref_no, b.opening_amount, "
            "       b.pending_amount, b.dr_cr, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE " + " AND ".join(where) +
            " ORDER BY p.party_name, b.bill_date", params)

        self.tbl.setRowCount(0)
        last_party = None
        pty_open_dr = pty_open_cr = pty_pend_dr = pty_pend_cr = 0.0
        g_open_dr = g_open_cr = g_pend_dr = g_pend_cr = 0.0

        def _add_party_subtotal(name):
            if name is None: return
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            it = QtWidgets.QTableWidgetItem(f"Subtotal: {name}")
            it.setBackground(QtGui.QColor("#eef3f8"))
            self.tbl.setItem(i, 2, it)
            op = (pty_open_dr - pty_open_cr); op_lbl = f"{fmt_amt(abs(op))} {'Dr' if op>=0 else 'Cr'}"
            pn = (pty_pend_dr - pty_pend_cr); pn_lbl = f"{fmt_amt(abs(pn))} {'Dr' if pn>=0 else 'Cr'}"
            self.tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(op_lbl))
            self.tbl.setItem(i, 4, QtWidgets.QTableWidgetItem(pn_lbl))

        for r in rows:
            od = overdue_days(r["due_date"], as_on) if r["dr_cr"] == "Dr" else 0
            if od < min_over and min_over > 0:
                continue
            if last_party and r["party_name"] != last_party:
                _add_party_subtotal(last_party)
                pty_open_dr = pty_open_cr = pty_pend_dr = pty_pend_cr = 0.0
            if r["party_name"] != last_party:
                i = self.tbl.rowCount(); self.tbl.insertRow(i)
                nm = QtWidgets.QTableWidgetItem(r["party_name"])
                nm.setFont(QtGui.QFont(self.font().family(), self.font().pointSize(), QtGui.QFont.Bold))
                self.tbl.setItem(i, 2, nm)
                last_party = r["party_name"]
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            self.tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(iso_to_display(r["bill_date"])))
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["ref_no"] or ""))
            self.tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(f"{fmt_amt(r['opening_amount'])} {r['dr_cr']}"))
            self.tbl.setItem(i, 4, QtWidgets.QTableWidgetItem(f"{fmt_amt(r['pending_amount'])} {r['dr_cr']}"))
            self.tbl.setItem(i, 5, QtWidgets.QTableWidgetItem(iso_to_display(r["due_date"])))
            self.tbl.setItem(i, 6, QtWidgets.QTableWidgetItem(str(od) if od > 0 else ""))
            if r["dr_cr"] == "Dr":
                pty_open_dr += r["opening_amount"]; pty_pend_dr += r["pending_amount"]
                g_open_dr += r["opening_amount"]; g_pend_dr += r["pending_amount"]
            else:
                pty_open_cr += r["opening_amount"]; pty_pend_cr += r["pending_amount"]
                g_open_cr += r["opening_amount"]; g_pend_cr += r["pending_amount"]
        _add_party_subtotal(last_party)

        op = g_open_dr - g_open_cr
        pn = g_pend_dr - g_pend_cr
        self.footer.setText(
            f"Grand Total — Opening: {fmt_amt(abs(op))} {'Dr' if op>=0 else 'Cr'}   |   "
            f"Pending: {fmt_amt(abs(pn))} {'Dr' if pn>=0 else 'Cr'}")

    def _export_x(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as Excel", "debtors.xlsx", "Excel (*.xlsx)")
        if not path: return
        export_debtors_xlsx(path, self.d_as_on.date().toString("yyyy-MM-dd"))
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def _export_p(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as PDF", "debtors.pdf", "PDF (*.pdf)")
        if not path: return
        export_debtors_pdf(path, self.d_as_on.date().toString("yyyy-MM-dd"))
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def refresh(self, f: dict):
        self.d_as_on.setDate(QtCore.QDate.fromString(f["to_date"], "yyyy-MM-dd"))
        self._reload()
