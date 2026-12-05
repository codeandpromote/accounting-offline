"""Bank Register — per-bank-account statement (vouchers that reference the
account via payment_mode-string match, plus opening balance). A pragmatic
reconciliation view for a pendrive app without full bank_txn tracking."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database, ui_state
from .common import fmt_amt, iso_to_display
from .theme import TOKENS


class BankRegisterPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 22); v.setSpacing(12)

        v.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:20pt;font-weight:700;color:{TOKENS['text']}'>Bank Register</div>"
            f"<div style='color:{TOKENS['text_muted']}'>Per-account ledger with running balance "
            "and reconciliation flags</div>"))

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Bank:"))
        self.cb_bank = QtWidgets.QComboBox(); self.cb_bank.setMinimumWidth(260)
        top.addWidget(self.cb_bank)
        top.addWidget(QtWidgets.QLabel("From:"))
        self.d_from = QtWidgets.QDateEdit(QtCore.QDate(2026,4,1)); self.d_from.setCalendarPopup(True); self.d_from.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_from)
        top.addWidget(QtWidgets.QLabel("To:"))
        self.d_to = QtWidgets.QDateEdit(QtCore.QDate(2027,3,31)); self.d_to.setCalendarPopup(True); self.d_to.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_to)
        b = QtWidgets.QPushButton("Refresh"); b.setProperty("primary", True); b.clicked.connect(self._reload); top.addWidget(b)
        bx = QtWidgets.QPushButton("Export CSV"); bx.clicked.connect(self._export); top.addWidget(bx)
        top.addStretch(1)
        v.addLayout(top)

        self.summary = QtWidgets.QLabel(""); self.summary.setTextFormat(QtCore.Qt.RichText)
        self.summary.setStyleSheet("font-weight:600;padding:4px 0;")
        v.addWidget(self.summary)

        self.tbl = QtWidgets.QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Date", "Vch #", "Party / Head", "Type", "Debit", "Credit", "Balance"])
        hh = self.tbl.horizontalHeader(); hh.setStretchLastSection(True)
        self.tbl.setAlternatingRowColors(True); self.tbl.setSortingEnabled(True)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        ui_state.attach_column_persistence(self.tbl, "bank_register")
        v.addWidget(self.tbl, 1)

        self._load_combos()
        QtCore.QTimer.singleShot(0, self._reload)

    def _load_combos(self):
        self.cb_bank.clear()
        for r in database.current().fetchall(
            "SELECT a.account_id, a.account_name, a.opening_balance, c.short_code "
            "FROM bank_accounts a LEFT JOIN companies c ON c.company_id=a.company_id "
            "WHERE a.is_active=1 ORDER BY a.account_name"):
            lbl = f"{r['account_name']}" + (f"  ·  {r['short_code']}" if r['short_code'] else "")
            self.cb_bank.addItem(lbl, {"id": r["account_id"], "name": r["account_name"],
                                        "opening": r["opening_balance"] or 0.0})

    def _reload(self):
        data = self.cb_bank.currentData()
        if not data: return
        db = database.current()
        fd = self.d_from.date().toString("yyyy-MM-dd")
        td = self.d_to.date().toString("yyyy-MM-dd")
        name = data["name"]; opening = float(data["opening"])
        # Sum of vouchers referencing this account:
        #  - RECEIPT with payment_mode matching the bank's name → debit (money into bank)
        #  - PAYMENT / CASH_OUT with payment_mode matching → credit (money out)
        # Match case-insensitively on name OR by bank_account_id if set.
        rows = db.fetchall(
            "SELECT v.voucher_date, v.voucher_no, v.voucher_type, v.payment_mode, "
            "       v.gross_amount, p.party_name, v.narration "
            "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
            "WHERE v.voucher_date BETWEEN ? AND ? "
            "AND (LOWER(v.payment_mode) = LOWER(?) OR v.bank_account_id = ?) "
            "ORDER BY v.voucher_date, v.voucher_id",
            (fd, td, name, data["id"]))
        # Pre-period balance
        pre = db.fetchone(
            "SELECT COALESCE(SUM(CASE WHEN voucher_type IN ('RECEIPT','CASH_IN') THEN gross_amount "
            "                         WHEN voucher_type IN ('PAYMENT','CASH_OUT') THEN -gross_amount "
            "                         ELSE 0 END),0) AS n FROM vouchers "
            "WHERE voucher_date < ? AND (LOWER(payment_mode)=LOWER(?) OR bank_account_id=?)",
            (fd, name, data["id"]))["n"]
        running = opening + float(pre)
        period_in = period_out = 0.0

        self.tbl.setSortingEnabled(False)
        self.tbl.setRowCount(0)
        # Opening row
        self._add_row(iso_to_display(fd), "", "Opening Balance", "", 0, 0, running)
        for r in rows:
            is_in = r["voucher_type"] in ("RECEIPT", "CASH_IN")
            d = float(r["gross_amount"]) if is_in else 0.0
            c = 0.0 if is_in else float(r["gross_amount"])
            running += (d - c)
            if is_in: period_in += d
            else:     period_out += c
            label = (r["party_name"] or "") + (f" — {r['narration']}" if r["narration"] else "")
            self._add_row(iso_to_display(r["voucher_date"]), r["voucher_no"] or "",
                           label, r["voucher_type"], d, c, running)
        self.tbl.setSortingEnabled(True)

        self.summary.setText(
            f"Opening (incl. pre-period): <b>{fmt_amt(opening + float(pre))}</b>  "
            f"·  Debits (In): <b style='color:{TOKENS['success']}'>{fmt_amt(period_in)}</b>  "
            f"·  Credits (Out): <b style='color:{TOKENS['danger']}'>{fmt_amt(period_out)}</b>  "
            f"·  Closing: <b>{fmt_amt(running)}</b>")

    def _add_row(self, date, vno, label, vtype, debit, credit, balance):
        i = self.tbl.rowCount(); self.tbl.insertRow(i)
        self.tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(date))
        self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(str(vno)))
        self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(label))
        self.tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(vtype))
        for c, v in ((4, debit), (5, credit), (6, balance)):
            it = QtWidgets.QTableWidgetItem()
            it.setData(QtCore.Qt.DisplayRole, float(v))
            it.setText(fmt_amt(v) if v else "")
            it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, c, it)

    def _export(self):
        import csv
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export Bank Register", "bank.csv", "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            for i in range(self.tbl.rowCount()):
                w.writerow([self.tbl.item(i, c).text() for c in range(7)])
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def refresh(self, _f):
        self._load_combos(); self._reload()
