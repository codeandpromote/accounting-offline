"""KPI cards + quick-action buttons + summary tables."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .common import fmt_amt, iso_to_display, overdue_days


class KpiCard(QtWidgets.QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.setStyleSheet(
            "QFrame { background: #1e2a38; color: white; border-radius: 8px; padding: 14px; }"
            "QLabel#title { font-size: 11pt; color: #9ec; }"
            "QLabel#value { font-size: 20pt; font-weight: 600; }"
        )
        self.setMinimumWidth(220)
        v = QtWidgets.QVBoxLayout(self)
        self.title = QtWidgets.QLabel(title); self.title.setObjectName("title")
        self.value = QtWidgets.QLabel("0.00"); self.value.setObjectName("value")
        v.addWidget(self.title); v.addWidget(self.value)

    def set(self, text: str):
        self.value.setText(text)


class DashboardPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)

        title = QtWidgets.QLabel("<h2>Executive Dashboard</h2>")
        title.setTextFormat(QtCore.Qt.RichText)
        root.addWidget(title)

        # KPI row
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(12)
        self.k_open = KpiCard("Opening Balance")
        self.k_in   = KpiCard("Payments Received")
        self.k_out  = KpiCard("Payments Released")
        self.k_close= KpiCard("Closing Balance")
        self.k_deb  = KpiCard("Net Sundry Debtors")
        self.k_over = KpiCard("Overdue Receivables")
        self.k_disc = KpiCard("Discounts Allowed")
        for i, w in enumerate([self.k_open, self.k_in, self.k_out, self.k_close,
                               self.k_deb, self.k_over, self.k_disc]):
            grid.addWidget(w, i // 4, i % 4)
        root.addLayout(grid)

        # Quick actions
        qa = QtWidgets.QHBoxLayout()
        for label, slot in [
            ("＋ Cash Inflow / Outflow", lambda: self.main.sidebar.setCurrentRow(1)),
            ("＋ Sales Entry",           lambda: self.main.sidebar.setCurrentRow(2)),
            ("＋ Money Received",        lambda: self.main.sidebar.setCurrentRow(2)),
            ("＋ Journal Entry",         lambda: self.main.sidebar.setCurrentRow(3)),
            ("Export Cash Sheet",       lambda: self.main.sidebar.setCurrentRow(5)),
            ("Export Debtors",          lambda: self.main.sidebar.setCurrentRow(5)),
        ]:
            b = QtWidgets.QPushButton(label); b.clicked.connect(slot); qa.addWidget(b)
        qa.addStretch(1)
        root.addLayout(qa)

        # Tables
        tbl_row = QtWidgets.QHBoxLayout()
        self.tbl_overdue = QtWidgets.QTableWidget(0, 4)
        self.tbl_overdue.setHorizontalHeaderLabels(["Party", "Ref", "Pending", "Overdue days"])
        self.tbl_overdue.horizontalHeader().setStretchLastSection(True)
        self.tbl_company = QtWidgets.QTableWidget(0, 3)
        self.tbl_company.setHorizontalHeaderLabels(["Company", "Pending Dr", "Pending Cr"])
        self.tbl_company.horizontalHeader().setStretchLastSection(True)
        gb1 = QtWidgets.QGroupBox("Top Overdue Debtors"); v1=QtWidgets.QVBoxLayout(gb1); v1.addWidget(self.tbl_overdue)
        gb2 = QtWidgets.QGroupBox("Company-Wise Position"); v2=QtWidgets.QVBoxLayout(gb2); v2.addWidget(self.tbl_company)
        tbl_row.addWidget(gb1, 2); tbl_row.addWidget(gb2, 1)
        root.addLayout(tbl_row, 1)

        QtCore.QTimer.singleShot(0, lambda: self.refresh(self.main.current_filters()))

    def refresh(self, f: dict):
        db = database.current()
        comp = f.get("company_id")
        fd, td = f.get("from_date"), f.get("to_date")

        comp_filter = "" if comp is None else "AND v.company_id = :cid "
        params = {"cid": comp, "fd": fd, "td": td}

        row = db.fetchone(
            "SELECT COALESCE(SUM(gross_amount),0) AS inflow FROM vouchers v "
            "WHERE v.voucher_type IN ('CASH_IN','RECEIPT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + comp_filter, params)
        inflow = row["inflow"] if row else 0

        row = db.fetchone(
            "SELECT COALESCE(SUM(gross_amount),0) AS outflow FROM vouchers v "
            "WHERE v.voucher_type IN ('CASH_OUT','PAYMENT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + comp_filter, params)
        outflow = row["outflow"] if row else 0

        row = db.fetchone(
            "SELECT COALESCE(SUM(opening_cash),0) AS o FROM companies "
            + ("WHERE company_id=:cid" if comp is not None else ""), {"cid": comp})
        opening = row["o"] if row else 0
        closing = opening + inflow - outflow

        self.k_open.set(fmt_amt(opening))
        self.k_in.set(fmt_amt(inflow))
        self.k_out.set(fmt_amt(outflow))
        self.k_close.set(fmt_amt(closing))

        # Debtors
        dr = db.fetchone(
            "SELECT COALESCE(SUM(CASE WHEN dr_cr='Dr' THEN pending_amount ELSE 0 END),0) AS dr, "
            "       COALESCE(SUM(CASE WHEN dr_cr='Cr' THEN pending_amount ELSE 0 END),0) AS cr "
            "FROM pending_bills WHERE status<>'SETTLED' "
            + ("AND company_id=:cid" if comp is not None else ""), {"cid": comp})
        net = (dr["dr"] - dr["cr"]) if dr else 0
        self.k_deb.set(f"{fmt_amt(net)} ({'Dr' if net>=0 else 'Cr'})")

        from datetime import date
        today = date.today().strftime("%Y-%m-%d")
        rows = db.fetchall(
            "SELECT p.party_name, b.ref_no, b.pending_amount, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' "
            "AND b.due_date < :today "
            + ("AND b.company_id=:cid" if comp is not None else "")
            + " ORDER BY b.due_date LIMIT 20",
            {"today": today, "cid": comp})
        over_total = 0.0
        self.tbl_overdue.setRowCount(0)
        for r in rows:
            od = overdue_days(r["due_date"], today)
            if od <= 0:
                continue
            over_total += r["pending_amount"]
            i = self.tbl_overdue.rowCount(); self.tbl_overdue.insertRow(i)
            self.tbl_overdue.setItem(i, 0, QtWidgets.QTableWidgetItem(r["party_name"]))
            self.tbl_overdue.setItem(i, 1, QtWidgets.QTableWidgetItem(r["ref_no"] or ""))
            self.tbl_overdue.setItem(i, 2, QtWidgets.QTableWidgetItem(fmt_amt(r["pending_amount"])))
            self.tbl_overdue.setItem(i, 3, QtWidgets.QTableWidgetItem(str(od)))
        self.k_over.set(fmt_amt(over_total))
        self.k_disc.set("0.00")

        # Company position
        rows = db.fetchall(
            "SELECT c.short_code, "
            "COALESCE(SUM(CASE WHEN b.dr_cr='Dr' THEN b.pending_amount END),0) AS dr, "
            "COALESCE(SUM(CASE WHEN b.dr_cr='Cr' THEN b.pending_amount END),0) AS cr "
            "FROM companies c LEFT JOIN pending_bills b "
            "ON b.company_id=c.company_id AND b.status<>'SETTLED' "
            "GROUP BY c.company_id ORDER BY c.company_id")
        self.tbl_company.setRowCount(0)
        for r in rows:
            i = self.tbl_company.rowCount(); self.tbl_company.insertRow(i)
            self.tbl_company.setItem(i, 0, QtWidgets.QTableWidgetItem(r["short_code"]))
            self.tbl_company.setItem(i, 1, QtWidgets.QTableWidgetItem(fmt_amt(r["dr"])))
            self.tbl_company.setItem(i, 2, QtWidgets.QTableWidgetItem(fmt_amt(r["cr"])))
