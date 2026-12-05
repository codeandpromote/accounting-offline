"""Global '+ New Entry' modal — matches the Gemini mock-up reference.

Lets the user record a Money In / Out / Sale / Purchase from a single
dialog, with a Company dropdown AND a 'Choose Company' popup that shows the
full list and can add a new company inline, so the accountant never leaves
the entry flow."""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .theme import TOKENS, soft


# (code, label, voucher_type, default section, button accent)
TX_TYPES = [
    ("MONEY_IN",      "Money In (Receipt)",    "CASH_IN",  "MAIN CASH SHEET", TOKENS["success"]),
    ("MONEY_OUT",     "Money Out (Payment)",   "CASH_OUT", "EXPENSES",         TOKENS["danger"]),
    ("SALE",          "Record Sale",           "SALES",    "01.Sales",         TOKENS["primary"]),
    ("PURCHASE",      "Record Purchase",       "PAYMENT",  "PURCHASE",         TOKENS["warning"]),
]


class CompanyPickerDialog(QtWidgets.QDialog):
    """Popup list of companies with an inline '+ Add Company' row."""
    def __init__(self, parent=None, current_id=None):
        super().__init__(parent)
        self.setWindowTitle("Choose Company")
        self.setMinimumWidth(460)
        self.picked_company_id: int | None = current_id

        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(18, 16, 18, 16); root.setSpacing(10)
        root.addWidget(QtWidgets.QLabel("<b style='font-size:12pt'>Choose a company for this entry</b>"))
        root.addWidget(QtWidgets.QLabel(f"<span style='color:{TOKENS['text_muted']}'>"
                                        "Pick an existing company, or add a new one on the fly.</span>"))

        self.lst = QtWidgets.QListWidget()
        self.lst.setStyleSheet(
            f"QListWidget {{ background: {TOKENS['bg_elev']}; border: 1px solid {TOKENS['border']}; "
            f"  border-radius: 8px; padding: 4px; }} "
            f"QListWidget::item {{ padding: 10px 12px; border-radius: 6px; }} "
            f"QListWidget::item:selected {{ background: {TOKENS['primary_soft']}; color: {TOKENS['text']}; }}"
        )
        root.addWidget(self.lst, 1)
        self._reload()

        # Add-inline
        add_box = QtWidgets.QFrame(); add_box.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_subtle']}; border: 1px dashed {TOKENS['border_strong']}; "
            f"  border-radius: 8px; }}"
        )
        ah = QtWidgets.QHBoxLayout(add_box); ah.setContentsMargins(10, 8, 10, 8)
        self.new_code = QtWidgets.QLineEdit(); self.new_code.setPlaceholderText("Short code (e.g. TPPL)")
        self.new_code.setMaximumWidth(140)
        self.new_name = QtWidgets.QLineEdit(); self.new_name.setPlaceholderText("Legal name")
        add_btn = QtWidgets.QPushButton("＋ Add"); add_btn.setProperty("primary", True)
        add_btn.clicked.connect(self._add_company)
        ah.addWidget(self.new_code); ah.addWidget(self.new_name, 1); ah.addWidget(add_btn)
        root.addWidget(add_box)

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self._accept); btns.rejected.connect(self.reject)
        btns.button(QtWidgets.QDialogButtonBox.Ok).setText("Use Selected")
        btns.button(QtWidgets.QDialogButtonBox.Ok).setProperty("primary", True)
        root.addWidget(btns)
        self.lst.itemDoubleClicked.connect(lambda _: self._accept())

    def _reload(self):
        db = database.current()
        self.lst.clear()
        for r in db.fetchall("SELECT company_id, short_code, legal_name FROM companies "
                             "WHERE is_active=1 ORDER BY company_id"):
            it = QtWidgets.QListWidgetItem(f"  {r['short_code']}   ·   {r['legal_name']}")
            it.setData(QtCore.Qt.UserRole, r["company_id"])
            it.setSizeHint(QtCore.QSize(10, 34))
            self.lst.addItem(it)
            if r["company_id"] == self.picked_company_id:
                self.lst.setCurrentItem(it)

    def _add_company(self):
        code = self.new_code.text().strip()
        name = self.new_name.text().strip() or code
        if not code:
            QtWidgets.QMessageBox.warning(self, "Short code", "Enter a short code first."); return
        try:
            cur = database.current().execute(
                "INSERT INTO companies(short_code,legal_name,address,state_pin,udyam_no,"
                "cin_no,gstin,email,phone,fy_start,fy_end,opening_cash,is_active) "
                "VALUES(?,?,?,?,?,?,?,?,?, '2026-04-01','2027-03-31', 0, 1)",
                (code, name, "", "", "", "", "", "", ""))
            self.picked_company_id = cur.lastrowid
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e)); return
        self.new_code.clear(); self.new_name.clear()
        self._reload()

    def _accept(self):
        it = self.lst.currentItem()
        if it:
            self.picked_company_id = it.data(QtCore.Qt.UserRole)
        self.accept()


class NewEntryDialog(QtWidgets.QDialog):
    """Single global modal used by the top-bar '+ New Entry' button and by
    the dashboard quick-action pills."""

    def __init__(self, parent=None, initial_type: str = "MONEY_IN", preselected_company: int | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Transaction")
        self.setMinimumWidth(720)
        self._company_id = preselected_company

        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(22, 20, 22, 20); root.setSpacing(14)

        # Header + type pills
        root.addWidget(QtWidgets.QLabel(f"<div style='font-size:16pt;font-weight:700;color:{TOKENS['text']}'>"
                                         "New Transaction</div>"
                                         f"<div style='color:{TOKENS['text_muted']}'>Pick a type, choose the "
                                         "company, fill in the details.</div>"))

        pills = QtWidgets.QHBoxLayout(); pills.setSpacing(8)
        self._pill_group = QtWidgets.QButtonGroup(self); self._pill_group.setExclusive(True)
        self._pills: dict[str, QtWidgets.QPushButton] = {}
        for code, label, _vt, _sec, accent in TX_TYPES:
            b = QtWidgets.QPushButton(label); b.setCheckable(True)
            b.setMinimumHeight(38)
            b.setStyleSheet(
                f"QPushButton {{ background: {TOKENS['bg_elev']}; color: {accent}; "
                f"  border: 1px solid {accent}; border-radius: 8px; padding: 6px 14px; font-weight: 600; }} "
                f"QPushButton:checked {{ background: {accent}; color: #ffffff; }}"
            )
            self._pill_group.addButton(b)
            self._pills[code] = b
            pills.addWidget(b)
        pills.addStretch(1)
        root.addLayout(pills)

        # Company selector row (the key Gemini feature)
        comp_box = QtWidgets.QFrame(); comp_box.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_subtle']}; border: 1px solid {TOKENS['border']}; "
            f"  border-radius: 10px; }}"
        )
        ch = QtWidgets.QHBoxLayout(comp_box); ch.setContentsMargins(12, 10, 12, 10)
        ch.addWidget(QtWidgets.QLabel("<b>COMPANY</b>"))
        self.company_combo = QtWidgets.QComboBox(); self.company_combo.setMinimumWidth(220)
        ch.addWidget(self.company_combo, 1)
        choose_btn = QtWidgets.QPushButton("⚙  Choose Company")
        choose_btn.setStyleSheet(
            f"QPushButton {{ background: {TOKENS['bg_elev']}; border: 1px solid {TOKENS['border_strong']}; "
            f"  border-radius: 8px; padding: 6px 12px; }}"
            f"QPushButton:hover {{ background: {TOKENS['primary_soft']}; border-color: {TOKENS['primary']}; "
            f"  color: {TOKENS['primary']}; }}"
        )
        choose_btn.clicked.connect(self._open_company_picker)
        ch.addWidget(choose_btn)
        root.addWidget(comp_box)

        # Form
        form = QtWidgets.QFormLayout(); form.setSpacing(10)
        self.date = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("dd-MMM-yy")
        self.party = QtWidgets.QComboBox(); self.party.setEditable(True)
        self.ref   = QtWidgets.QLineEdit(); self.ref.setPlaceholderText("Voucher / Invoice / Cheque no.")
        self.amount= QtWidgets.QDoubleSpinBox(); self.amount.setRange(0, 1e12); self.amount.setDecimals(2); self.amount.setGroupSeparatorShown(True)
        self.mode  = QtWidgets.QComboBox(); self.mode.addItems(["CASH", "HDFC", "CHEQUE", "PARTY RTGS", "NEFT/UPI"])
        self.narr  = QtWidgets.QLineEdit(); self.narr.setPlaceholderText("Narration / remarks")
        form.addRow("Date",            self.date)
        form.addRow("Party / head",    self.party)
        form.addRow("Ref. no.",        self.ref)
        form.addRow("Mode",            self.mode)
        form.addRow("Amount ₹",        self.amount)
        form.addRow("Narration",       self.narr)
        root.addLayout(form)

        # Buttons
        btns = QtWidgets.QHBoxLayout()
        cancel = QtWidgets.QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        save   = QtWidgets.QPushButton("Save Entry"); save.setProperty("primary", True); save.setShortcut("Ctrl+S")
        save.clicked.connect(self._save)
        btns.addStretch(1); btns.addWidget(cancel); btns.addWidget(save)
        root.addLayout(btns)

        self._reload_combos()
        if initial_type in self._pills:
            self._pills[initial_type].setChecked(True)
        else:
            next(iter(self._pills.values())).setChecked(True)

    # -------- data --------
    def _reload_combos(self):
        db = database.current()
        self.company_combo.clear()
        for r in db.fetchall("SELECT company_id, short_code, legal_name FROM companies "
                             "WHERE is_active=1 ORDER BY company_id"):
            self.company_combo.addItem(f"{r['short_code']}  ·  {r['legal_name']}", r["company_id"])
        if self._company_id is not None:
            idx = self.company_combo.findData(self._company_id)
            if idx >= 0: self.company_combo.setCurrentIndex(idx)
        self.party.clear()
        for r in db.fetchall("SELECT party_id, party_name FROM parties ORDER BY party_name"):
            self.party.addItem(r["party_name"], r["party_id"])

    def _open_company_picker(self):
        dlg = CompanyPickerDialog(self, current_id=self.company_combo.currentData())
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self._company_id = dlg.picked_company_id
            self._reload_combos()

    def _current_type(self) -> tuple[str, str, str]:
        for code, label, vtype, section, _ in TX_TYPES:
            if self._pills[code].isChecked():
                return code, vtype, section
        return TX_TYPES[0][0], TX_TYPES[0][2], TX_TYPES[0][3]

    def _save(self):
        amt = self.amount.value()
        if amt <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Enter amount > 0"); return
        code, vtype, section = self._current_type()
        comp_id = self.company_combo.currentData()
        if comp_id is None:
            QtWidgets.QMessageBox.warning(self, "Company", "Select a company first."); return

        db = database.current()
        party_id = self.party.currentData()
        name = self.party.currentText().strip()
        if party_id is None and name:
            cur = db.execute(
                "INSERT INTO parties(party_name,party_type,default_credit_days,is_active) "
                "VALUES(?, ?, 15, 1)",
                (name, "DEBTOR" if code == "SALE" else "VENDOR" if code == "PURCHASE" else "RA_OTHER"))
            party_id = cur.lastrowid

        iso = self.date.date().toString("yyyy-MM-dd")
        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at) "
                "VALUES(?,?,?,?,?,NULL,?,?,?,'NONE',0,0,?,NULL,?,?,?)",
                (comp_id, iso, vtype, self.ref.text().strip(), party_id,
                 self.mode.currentText(), section, amt, amt, self.narr.text(),
                 "ADMIN", int(time.time())))
            vid = cur.lastrowid
            # For SALE also create a pending bill so the debtors report sees it
            if code == "SALE" and party_id is not None:
                due = self.date.date().addDays(15).toString("yyyy-MM-dd")
                db.execute(
                    "INSERT INTO pending_bills(company_id,party_id,bill_date,ref_no,"
                    "opening_amount,pending_amount,dr_cr,due_date,status) "
                    "VALUES(?,?,?,?,?,?, 'Dr', ?, 'OPEN')",
                    (comp_id, party_id, iso, self.ref.text().strip(), amt, amt, due))
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,'To','IGST SALES','01.Sales',?,?,0)",
                    (vid, comp_id, iso, party_id, self.ref.text().strip(), amt))
            db.log("ADMIN", "CREATE", "voucher", str(vid),
                   {"type": vtype, "amount": amt, "via": "NewEntryDialog"})
        self.accept()
