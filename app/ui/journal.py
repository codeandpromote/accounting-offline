"""Journal / Contra / Credit-Note / Debit-Note / Payment entry.

A single multi-line voucher screen that posts to `voucher_ledger_lines` and
(optionally) creates a `pending_bills` row for a credit-/debit-note that opens
a new party balance."""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .common import fmt_amt
from . import party_combo


VOUCHER_TYPES = [
    ("JOURNAL",     "Journal"),
    ("CONTRA",      "Contra (Cash ↔ Bank)"),
    ("CREDIT_NOTE", "Credit Note (reduce debtor)"),
    ("DEBIT_NOTE",  "Debit Note (increase debtor)"),
    ("PAYMENT",     "Payment"),
    ("DISCOUNT",    "Discount Allowed"),
]


class JournalPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(12,12,12,12)
        root.addWidget(QtWidgets.QLabel("<h2>Journal / Contra / Credit-Debit Note / Payment</h2>"))

        hdr = QtWidgets.QHBoxLayout()
        self.e_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.e_date.setCalendarPopup(True); self.e_date.setDisplayFormat("dd-MMM-yy")
        self.e_company = QtWidgets.QComboBox()
        self.e_type = QtWidgets.QComboBox()
        for code, label in VOUCHER_TYPES:
            self.e_type.addItem(label, code)
        self.e_vno = QtWidgets.QLineEdit(); self.e_vno.setPlaceholderText("Voucher number")
        self.e_narr = QtWidgets.QLineEdit(); self.e_narr.setPlaceholderText("Narration")
        for lbl, w in [("Date:", self.e_date), ("Company:", self.e_company),
                       ("Type:", self.e_type), ("Vch No.:", self.e_vno),
                       ("Narration:", self.e_narr)]:
            hdr.addWidget(QtWidgets.QLabel(lbl)); hdr.addWidget(w)
        hdr.addStretch(1)
        root.addLayout(hdr)

        self.tbl = QtWidgets.QTableWidget(0, 5)
        self.tbl.setHorizontalHeaderLabels(["Dr/Cr", "Party / Ledger", "Particulars", "Debit", "Credit"])
        hh = self.tbl.horizontalHeader()
        hh.setMinimumSectionSize(90)
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        self.tbl.setColumnWidth(0, 110)
        self.tbl.setColumnWidth(3, 140)
        self.tbl.setColumnWidth(4, 140)
        self.tbl.verticalHeader().setDefaultSectionSize(40)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setAlternatingRowColors(True)
        root.addWidget(self.tbl, 1)

        btns = QtWidgets.QHBoxLayout()
        b_add = QtWidgets.QPushButton("＋ Row"); b_add.clicked.connect(self._add_row)
        b_del = QtWidgets.QPushButton("Remove Selected"); b_del.clicked.connect(self._del_row)
        b_save = QtWidgets.QPushButton("Save Voucher (Ctrl+S)"); b_save.setShortcut("Ctrl+S"); b_save.clicked.connect(self._save)
        btns.addWidget(b_add); btns.addWidget(b_del); btns.addStretch(1)
        self.totals = QtWidgets.QLabel("Debit: 0.00   Credit: 0.00")
        btns.addWidget(self.totals); btns.addWidget(b_save)
        root.addLayout(btns)

        self.tbl.itemChanged.connect(self._recompute_totals)
        self._reload_combos()
        self._add_row(); self._add_row()

    # --------------------
    def _reload_combos(self):
        db = database.current()
        self.e_company.clear()
        for r in db.fetchall("SELECT company_id, short_code FROM companies WHERE is_active=1"):
            self.e_company.addItem(r["short_code"], r["company_id"])

    def _parties(self) -> list[tuple[int, str]]:
        return [(r["party_id"], r["party_name"])
                for r in database.current().fetchall(
                    "SELECT party_id, party_name FROM parties ORDER BY party_name")]

    def _add_row(self):
        i = self.tbl.rowCount(); self.tbl.insertRow(i)
        drcr = QtWidgets.QComboBox(); drcr.addItems(["To (Dr)", "By (Cr)"])
        drcr.setMinimumHeight(32)
        self.tbl.setCellWidget(i, 0, drcr)
        party = party_combo.make_party_combo(include_direct_row=False)
        _add_btn = party_combo.add_party_button(party, default_type="DEBTOR", parent=self)
        _add_btn.setText("＋")
        _add_btn.setMaximumWidth(34)
        _host = QtWidgets.QWidget()
        _hl = QtWidgets.QHBoxLayout(_host); _hl.setContentsMargins(0,0,0,0); _hl.setSpacing(2)
        _hl.addWidget(party, 1); _hl.addWidget(_add_btn, 0)
        _host.party = party  # keep handle for save-side lookup
        self.tbl.setCellWidget(i, 1, _host)
        self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(""))
        for col in (3, 4):
            it = QtWidgets.QTableWidgetItem("0")
            it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, col, it)

    def _del_row(self):
        r = self.tbl.currentRow()
        if r >= 0:
            self.tbl.removeRow(r)
            self._recompute_totals()

    def _row_amount(self, r: int, col: int) -> float:
        it = self.tbl.item(r, col)
        if not it: return 0.0
        try: return float(it.text().replace(",", "").strip() or 0)
        except ValueError: return 0.0

    def _recompute_totals(self, *_):
        d = sum(self._row_amount(r, 3) for r in range(self.tbl.rowCount()))
        c = sum(self._row_amount(r, 4) for r in range(self.tbl.rowCount()))
        self.totals.setText(f"Debit: {fmt_amt(d)}   Credit: {fmt_amt(c)}   "
                            f"Diff: {fmt_amt(d-c)}")

    def _save(self):
        db = database.current()
        rows = []
        total_d = total_c = 0.0
        for r in range(self.tbl.rowCount()):
            d = self._row_amount(r, 3); c = self._row_amount(r, 4)
            if d == 0 and c == 0: continue
            drcr_w: QtWidgets.QComboBox = self.tbl.cellWidget(r, 0)  # type: ignore
            host_w = self.tbl.cellWidget(r, 1)
            party_w: QtWidgets.QComboBox = getattr(host_w, "party", host_w)  # type: ignore
            party_id = party_combo.resolve_or_prompt(
                party_w, default_type="RA_OTHER", parent=self, allow_empty=True)
            rows.append({
                "to_by": "To" if drcr_w.currentIndex() == 0 else "By",
                "party_id": party_id,
                "particulars": self.tbl.item(r, 2).text(),
                "debit": d, "credit": c,
            })
            total_d += d; total_c += c
        if not rows:
            QtWidgets.QMessageBox.warning(self, "Empty", "Add at least one non-zero line."); return
        if abs(total_d - total_c) > 0.01:
            QtWidgets.QMessageBox.warning(self, "Unbalanced",
                                          f"Debit ({fmt_amt(total_d)}) ≠ Credit ({fmt_amt(total_c)})"); return
        comp_id = self.e_company.currentData()
        iso = self.e_date.date().toString("yyyy-MM-dd")
        vtype = self.e_type.currentData()
        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at) "
                "VALUES(?,?,?,?,?,NULL,'',?,?,?,0,0,?,NULL,?,?,?)",
                (comp_id, iso, vtype, self.e_vno.text().strip(),
                 rows[0]["party_id"], vtype, total_d, "NONE", total_d,
                 self.e_narr.text(), "ADMIN", int(time.time())))
            vid = cur.lastrowid
            for r in rows:
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (vid, comp_id, iso, r["party_id"], r["to_by"], r["particulars"],
                     vtype, self.e_vno.text().strip(), r["debit"], r["credit"]))
            db.log("ADMIN", "CREATE", "voucher", str(vid),
                   {"type": vtype, "debit": total_d, "credit": total_c})
        QtWidgets.QMessageBox.information(self, "Saved", "Voucher recorded.")
        self.e_vno.clear(); self.e_narr.clear()
        self.tbl.setRowCount(0); self._add_row(); self._add_row()

    def refresh(self, _f):
        self._reload_combos()
