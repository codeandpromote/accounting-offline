"""'+ New Entry' modal — matches the Gemini reference layout:

    ┌─────────────────────────────  New Transaction  [x] ─┐
    │  Under Which Company                                 │
    │  [ Primary Trading Co. ▾ ]   [ Choose Company ]      │
    │                                                      │
    │  Transaction Type                                    │
    │  (Money In)  ( Money Out )  ( Sale )  ( Purchase )   │
    │                                                      │
    │  Date                      │  Amount (₹)             │
    │  Party (Customer/Supplier) │  Payment Mode           │
    │  Bill / Voucher No.        │  Description / Note     │
    │                                                      │
    │  <contextual help strip>                             │
    │                                 [ Cancel ] [ Save ]  │
    └──────────────────────────────────────────────────────┘
"""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .theme import TOKENS, soft
from . import party_combo


# (code, label, voucher_type, default section, accent, help text)
TX_TYPES = [
    ("MONEY_IN",  "Money In",   "CASH_IN",  "MAIN CASH SHEET", TOKENS["success"],
     "Money In adds to your Daily Cash Flow and reduces the selected party's Receivable balance."),
    ("MONEY_OUT", "Money Out",  "CASH_OUT", "EXPENSES",        TOKENS["danger"],
     "Money Out reduces your Daily Cash Flow and reduces the selected party's Payable balance."),
    ("SALE",      "Sale",       "SALES",    "SALES",           TOKENS["primary"],
     "Sale records a credit sale and increases the selected party's Receivable balance."),
    ("PURCHASE",  "Purchase",   "PURCHASE", "PURCHASE",        TOKENS["warning"],
     "Purchase records a credit purchase and increases the selected party's Payable balance."),
]


def _section_label(text: str) -> QtWidgets.QLabel:
    lbl = QtWidgets.QLabel(text)
    lbl.setStyleSheet(
        f"color: {TOKENS['text']}; font-weight: 700; font-size: 10.5pt; margin-top: 4px;")
    return lbl


def _field_label(text: str) -> QtWidgets.QLabel:
    lbl = QtWidgets.QLabel(text)
    lbl.setStyleSheet(f"color: {TOKENS['text_muted']}; font-size: 9pt; margin-bottom: 2px;")
    return lbl


class CompanyPickerDialog(QtWidgets.QDialog):
    """Popup list of companies with an inline '+ Add Company' row."""
    def __init__(self, parent=None, current_id=None):
        super().__init__(parent)
        self.setWindowTitle("Choose Company")
        self.setMinimumWidth(480)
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

        add_box = QtWidgets.QFrame(); add_box.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_subtle']}; border: 1px dashed {TOKENS['border_strong']}; "
            f"  border-radius: 8px; }}")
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
    def __init__(self, parent=None, initial_type: str = "MONEY_IN",
                 preselected_company: int | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Transaction")
        self.setMinimumWidth(760)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowCloseButtonHint)
        self._company_id = preselected_company

        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(24, 20, 24, 20); root.setSpacing(14)

        # ----- Header with title + X -----
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(
            f"<div style='font-size:16pt;font-weight:700;color:{TOKENS['text']}'>New Transaction</div>")
        title.setTextFormat(QtCore.Qt.RichText)
        header.addWidget(title); header.addStretch(1)
        close = QtWidgets.QPushButton("✕"); close.setFlat(True); close.setFixedSize(30, 30)
        close.setStyleSheet(f"QPushButton {{ color: {TOKENS['text_muted']}; font-size: 14pt; border: none; }}"
                            f"QPushButton:hover {{ color: {TOKENS['text']}; }}")
        close.clicked.connect(self.reject)
        header.addWidget(close)
        root.addLayout(header)

        # ----- Section 1: Under Which Company -----
        root.addWidget(_section_label("Under Which Company"))
        comp_row = QtWidgets.QHBoxLayout(); comp_row.setSpacing(10)
        self.company_combo = QtWidgets.QComboBox(); self.company_combo.setMinimumHeight(36)
        comp_row.addWidget(self.company_combo, 1)
        choose_btn = QtWidgets.QPushButton("Choose Company"); choose_btn.setMinimumHeight(36)
        choose_btn.clicked.connect(self._open_company_picker)
        comp_row.addWidget(choose_btn)
        root.addLayout(comp_row)

        # ----- Section 2: Transaction Type pills -----
        root.addWidget(_section_label("Transaction Type"))
        pills = QtWidgets.QHBoxLayout(); pills.setSpacing(10)
        self._pill_group = QtWidgets.QButtonGroup(self); self._pill_group.setExclusive(True)
        self._pills: dict[str, QtWidgets.QPushButton] = {}
        for code, label, _vt, _sec, accent, _help in TX_TYPES:
            b = QtWidgets.QPushButton(label); b.setCheckable(True); b.setMinimumHeight(40)
            b.setStyleSheet(
                f"QPushButton {{ background: {TOKENS['bg_elev']}; color: {TOKENS['text_muted']}; "
                f"  border: 1px solid {TOKENS['border']}; border-radius: 8px; "
                f"  padding: 8px 20px; font-weight: 600; }} "
                f"QPushButton:hover  {{ border: 1px solid {accent}; color: {accent}; }} "
                f"QPushButton:checked{{ background: {soft(accent, 0.14)}; color: {accent}; "
                f"  border: 1px solid {accent}; }}")
            self._pill_group.addButton(b)
            self._pills[code] = b
            b.toggled.connect(self._refresh_help)
            pills.addWidget(b, 1)
        root.addLayout(pills)

        # ----- Section 3: 2-column form grid -----
        form_frame = QtWidgets.QFrame()
        grid = QtWidgets.QGridLayout(form_frame); grid.setHorizontalSpacing(16); grid.setVerticalSpacing(8)
        grid.setContentsMargins(0, 8, 0, 0)

        def _add_row(r: int, l1: str, w1: QtWidgets.QWidget, l2: str, w2: QtWidgets.QWidget):
            grid.addWidget(_field_label(l1), 2*r,     0)
            grid.addWidget(w1,               2*r + 1, 0)
            grid.addWidget(_field_label(l2), 2*r,     1)
            grid.addWidget(w2,               2*r + 1, 1)

        self.date   = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.date.setCalendarPopup(True); self.date.setDisplayFormat("dd-MMM-yy"); self.date.setMinimumHeight(34)
        self.amount = QtWidgets.QDoubleSpinBox()
        self.amount.setRange(0, 1e12); self.amount.setDecimals(2); self.amount.setGroupSeparatorShown(True)
        self.amount.setMinimumHeight(34); self.amount.setPrefix("₹ ")
        _add_row(0, "Date", self.date, "Amount (₹)", self.amount)

        self.party = party_combo.make_party_combo(include_direct_row=True)
        self.party.setMinimumHeight(34)
        party_add = party_combo.add_party_button(self.party, default_type="DEBTOR", parent=self)
        party_add.setMinimumHeight(34)
        party_host = QtWidgets.QWidget()
        _ph = QtWidgets.QHBoxLayout(party_host); _ph.setContentsMargins(0,0,0,0); _ph.setSpacing(6)
        _ph.addWidget(self.party, 1); _ph.addWidget(party_add, 0)
        self.mode  = QtWidgets.QComboBox()
        self.mode.addItems(["Cash", "HDFC", "Cheque", "Party RTGS", "NEFT/UPI"])
        self.mode.setMinimumHeight(34)
        _add_row(1, "Party (Customer / Supplier)", party_host, "Payment Mode", self.mode)

        self.ref   = QtWidgets.QLineEdit(); self.ref.setPlaceholderText("e.g. INV-104"); self.ref.setMinimumHeight(34)
        self.narr  = QtWidgets.QLineEdit(); self.narr.setPlaceholderText("Details of entry…"); self.narr.setMinimumHeight(34)
        _add_row(2, "Bill / Voucher No.", self.ref, "Description / Note", self.narr)

        grid.setColumnStretch(0, 1); grid.setColumnStretch(1, 1)
        root.addWidget(form_frame)

        # ----- Contextual help strip -----
        self.help_strip = QtWidgets.QLabel("")
        self.help_strip.setWordWrap(True)
        self.help_strip.setStyleSheet(
            f"QLabel {{ background: {TOKENS['bg_subtle']}; color: {TOKENS['text_muted']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 8px; padding: 10px 12px; "
            f"  font-size: 9.5pt; }}")
        root.addWidget(self.help_strip)

        # ----- Buttons -----
        bar = QtWidgets.QHBoxLayout(); bar.addStretch(1)
        cancel = QtWidgets.QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        save   = QtWidgets.QPushButton("Save Entry"); save.setProperty("primary", True); save.setShortcut("Ctrl+S")
        save.setMinimumHeight(38)
        save.clicked.connect(self._save)
        bar.addWidget(cancel); bar.addWidget(save)
        root.addLayout(bar)

        self._reload_combos()
        if initial_type in self._pills:
            self._pills[initial_type].setChecked(True)
        else:
            next(iter(self._pills.values())).setChecked(True)
        self._refresh_help()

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

        party_combo.reload_parties(self.party, include_direct_row=True)

    def _open_company_picker(self):
        dlg = CompanyPickerDialog(self, current_id=self.company_combo.currentData())
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self._company_id = dlg.picked_company_id
            self._reload_combos()

    def _current_type(self) -> tuple[str, str, str, str]:
        for code, _label, vtype, section, _accent, help_text in TX_TYPES:
            if self._pills[code].isChecked():
                return code, vtype, section, help_text
        return TX_TYPES[0][0], TX_TYPES[0][2], TX_TYPES[0][3], TX_TYPES[0][5]

    def _refresh_help(self):
        _, _, _, help_text = self._current_type()
        self.help_strip.setText(help_text)

    def _save(self):
        amt = self.amount.value()
        if amt <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Enter amount > 0"); return
        code, vtype, section, _ = self._current_type()
        comp_id = self.company_combo.currentData()
        if comp_id is None:
            QtWidgets.QMessageBox.warning(self, "Company", "Select a company first."); return

        db = database.current()
        default_type = ("DEBTOR" if code == "SALE"
                        else "VENDOR" if code == "PURCHASE" else "RA_OTHER")
        name = self.party.currentText().strip()
        if not name or name == "— Direct / No party —":
            party_id = None
        else:
            party_id = party_combo.resolve_or_prompt(
                self.party, default_type=default_type, parent=self, allow_empty=True)
            if party_id is None:
                return  # user cancelled add-new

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
                    "VALUES(?,?,?,?,'To','IGST SALES','Sales',?,?,0)",
                    (vid, comp_id, iso, party_id, self.ref.text().strip(), amt))
            elif code == "PURCHASE" and party_id is not None:
                due = self.date.date().addDays(30).toString("yyyy-MM-dd")
                db.execute(
                    "INSERT INTO pending_bills(company_id,party_id,bill_date,ref_no,"
                    "opening_amount,pending_amount,dr_cr,due_date,status) "
                    "VALUES(?,?,?,?,?,?, 'Cr', ?, 'OPEN')",
                    (comp_id, party_id, iso, self.ref.text().strip(), amt, amt, due))
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,'By','Purchase','Purchase',?,0,?)",
                    (vid, comp_id, iso, party_id, self.ref.text().strip(), amt))
            elif code in ("MONEY_IN", "MONEY_OUT") and party_id is not None:
                is_in = code == "MONEY_IN"
                to_by, debit, credit = ("To", amt, 0) if is_in else ("By", 0, amt)
                label = "Money In" if is_in else "Money Out"
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (vid, comp_id, iso, party_id, to_by, section, label,
                     self.ref.text().strip(), debit, credit))
                from .. import allocations
                allocations.apply_auto_allocation(
                    vid, party_id, "Dr" if is_in else "Cr", amt, iso)
            db.log("ADMIN", "CREATE", "voucher", str(vid),
                   {"type": vtype, "amount": amt, "via": "NewEntryDialog"})
        self.accept()
