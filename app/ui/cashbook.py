"""Cash Book — entry form (left) + day view (right) matching the uploaded
Cash Sheet layout: main items, bank sub-totals, EXPENSES, R.A, PARTY RTGS,
MWP, with running opening/closing balances."""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .common import fmt_amt
from . import party_combo


SECTIONS = ["MAIN CASH SHEET", "HDFC TPPL", "HDFC SPPL", "HDFC MPI",
            "MEMARI ACCOUNT", "PARTY RTGS", "EXPENSES", "R.A",
            "PARTY RTGS (NAVIN SINGHAL)", "Mahadeva Woven Polysack"]
MODES = ["CASH", "HDFC", "CHEQUE", "PARTY RTGS", "NEFT/UPI"]


class CashBookPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main

        root = QtWidgets.QHBoxLayout(self); root.setContentsMargins(12,12,12,12)

        # --- Entry form (left) ---
        form_box = QtWidgets.QGroupBox("New Cash Book Entry")
        f = QtWidgets.QFormLayout(form_box)
        self.e_date = QtWidgets.QDateEdit(QtCore.QDate(2026, 6, 5))
        self.e_date.setCalendarPopup(True); self.e_date.setDisplayFormat("dd-MMM-yy")
        self.e_flow = QtWidgets.QComboBox(); self.e_flow.addItems(["Inflow (Receipt)", "Outflow (Payment)"])
        self.e_company = QtWidgets.QComboBox()
        self.e_section = QtWidgets.QComboBox(); self.e_section.addItems(SECTIONS)
        self.e_mode    = QtWidgets.QComboBox(); self.e_mode.addItems(MODES)
        self.e_party   = party_combo.make_party_combo(include_direct_row=True)
        _party_add     = party_combo.add_party_button(self.e_party, default_type="DEBTOR", parent=self)
        _party_host    = QtWidgets.QWidget()
        _phl = QtWidgets.QHBoxLayout(_party_host); _phl.setContentsMargins(0,0,0,0); _phl.setSpacing(6)
        _phl.addWidget(self.e_party, 1); _phl.addWidget(_party_add, 0)
        self.e_sub     = QtWidgets.QLineEdit(); self.e_sub.setPlaceholderText("Remarks / sub-account")
        self.e_ref     = QtWidgets.QLineEdit(); self.e_ref.setPlaceholderText("Voucher / Cheque / RTGS ref.")
        self.e_amount  = QtWidgets.QDoubleSpinBox(); self.e_amount.setRange(0, 1e12); self.e_amount.setDecimals(2)
        self.e_amount.setGroupSeparatorShown(True)

        f.addRow("Date",          self.e_date)
        f.addRow("Flow",          self.e_flow)
        f.addRow("Company",       self.e_company)
        f.addRow("Section",       self.e_section)
        f.addRow("Payment mode",  self.e_mode)
        f.addRow("Party / head",  _party_host)
        f.addRow("Sub / remarks", self.e_sub)
        f.addRow("Ref. no.",      self.e_ref)
        f.addRow("Amount",        self.e_amount)

        self.btn_save = QtWidgets.QPushButton("Save Entry (Ctrl+S)")
        self.btn_save.setShortcut("Ctrl+S")
        self.btn_save.clicked.connect(self._save_entry)
        f.addRow(self.btn_save)
        self.btn_repeat = QtWidgets.QPushButton("Repeat last entry (Ctrl+R)")
        self.btn_repeat.setShortcut("Ctrl+R")
        self.btn_repeat.clicked.connect(self._repeat_last)
        f.addRow(self.btn_repeat)

        self._reload_combos()

        root.addWidget(form_box, 1)

        # --- Day view (right) ---
        right = QtWidgets.QVBoxLayout()
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("View date:"))
        self.v_date = QtWidgets.QDateEdit(QtCore.QDate(2026, 6, 5))
        self.v_date.setCalendarPopup(True); self.v_date.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.v_date)
        self.btn_reload = QtWidgets.QPushButton("Reload"); self.btn_reload.clicked.connect(self._reload_day)
        top.addWidget(self.btn_reload); top.addStretch(1)
        right.addLayout(top)

        self.summary_lbl = QtWidgets.QLabel("")
        self.summary_lbl.setStyleSheet("font-weight:600;padding:4px 0;")
        right.addWidget(self.summary_lbl)

        self.tbl = QtWidgets.QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["Sl", "Party / Head", "Section", "Mode", "Company", "Amount"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setSortingEnabled(True)
        self.tbl.setAlternatingRowColors(True)
        right.addWidget(self.tbl, 1)

        # Current global filters (set by refresh())
        self._filter_cid = None
        self._filter_fd = None
        self._filter_td = None

        root.addLayout(right, 2)
        QtCore.QTimer.singleShot(0, self._reload_day)

    def _reload_combos(self):
        db = database.current()
        self.e_company.clear()
        for r in db.fetchall("SELECT company_id, short_code FROM companies WHERE is_active=1"):
            self.e_company.addItem(r["short_code"], r["company_id"])
        party_combo.reload_parties(self.e_party, include_direct_row=True)

    def _save_entry(self):
        from .. import session
        db = database.current()
        amt = self.e_amount.value()
        if amt <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Enter an amount > 0"); return
        # Future-date guard
        if self.e_date.date() > QtCore.QDate.currentDate():
            ok = QtWidgets.QMessageBox.question(self, "Future date",
                "The voucher date is in the future. Save anyway?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
            if ok != QtWidgets.QMessageBox.Yes: return
        is_in = self.e_flow.currentIndex() == 0
        vtype = "CASH_IN" if is_in else "CASH_OUT"
        name = self.e_party.currentText().strip()
        if not name or name == "— Direct / No party —":
            party_id = None
        else:
            party_id = party_combo.resolve_or_prompt(
                self.e_party, default_type="RA_OTHER", parent=self, allow_empty=True)
            if party_id is None:
                return  # user cancelled add-new

        comp_id = self.e_company.currentData()
        iso = self.e_date.date().toString("yyyy-MM-dd")
        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at) "
                "VALUES(?,?,?,?,?,NULL,?,?,?,?,0,0,?,NULL,?,?,?)",
                (comp_id, iso, vtype, self.e_ref.text().strip(), party_id,
                 self.e_mode.currentText(), self.e_section.currentText(),
                 amt, "NONE", amt, self.e_sub.text().strip(), session.user(), int(time.time())))
            vid = cur.lastrowid
            # Post a party-ledger line so the voucher shows up in the party's
            # ledger as well as the Cash Sheet. Only emitted when a party is
            # attached; "— Direct / No party —" rows remain cash-only.
            if party_id is not None:
                particulars = self.e_sub.text().strip() or self.e_section.currentText()
                vch_label = "Cash In" if is_in else "Cash Out"
                if is_in:
                    debit, credit, to_by = amt, 0, "To"
                else:
                    debit, credit, to_by = 0, amt, "By"
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (vid, comp_id, iso, party_id, to_by, particulars, vch_label,
                     self.e_ref.text().strip(), debit, credit))
                # Auto-settle oldest open bills: CASH_IN -> Dr bills (debtor
                # paying us); CASH_OUT -> Cr bills (us paying creditor). If
                # the amount exceeds open bills, the leftover simply remains
                # as a cash movement with no allocation.
                from .. import allocations
                allocations.apply_auto_allocation(
                    vid, party_id, "Dr" if is_in else "Cr", amt, iso)
        db.log(session.user(), "CREATE", "voucher", "", {"type": vtype, "amount": amt})
        if hasattr(self.main, "toasts"):
            self.main.toasts.show(f"Cash entry saved ({vtype.replace('_',' ')}) · {amt:,.2f}", "success")
        self.e_amount.setValue(0); self.e_sub.clear(); self.e_ref.clear()
        self._reload_day()

    def _repeat_last(self):
        """Pre-fill the form with the fields of the most recent Cash Book
        voucher posted by the current session user (or any user if none)."""
        from .. import session
        db = database.current()
        r = db.fetchone(
            "SELECT v.voucher_type, v.payment_mode, v.sub_section, v.gross_amount, "
            "       v.company_id, v.party_id, v.narration "
            "FROM vouchers v WHERE v.voucher_type IN ('CASH_IN','CASH_OUT') "
            "AND v.created_by=? ORDER BY v.voucher_id DESC LIMIT 1", (session.user(),))
        if r is None:
            r = db.fetchone(
                "SELECT voucher_type, payment_mode, sub_section, gross_amount, "
                "       company_id, party_id, narration FROM vouchers "
                "WHERE voucher_type IN ('CASH_IN','CASH_OUT') "
                "ORDER BY voucher_id DESC LIMIT 1")
        if r is None:
            QtWidgets.QMessageBox.information(self, "Nothing to repeat",
                "No previous Cash Book entry found."); return
        self.e_flow.setCurrentIndex(0 if r["voucher_type"] == "CASH_IN" else 1)
        i = self.e_company.findData(r["company_id"])
        if i >= 0: self.e_company.setCurrentIndex(i)
        i = self.e_mode.findText(r["payment_mode"] or "")
        if i >= 0: self.e_mode.setCurrentIndex(i)
        i = self.e_section.findText(r["sub_section"] or "")
        if i >= 0: self.e_section.setCurrentIndex(i)
        i = self.e_party.findData(r["party_id"])
        if i >= 0: self.e_party.setCurrentIndex(i)
        self.e_amount.setValue(float(r["gross_amount"] or 0))
        self.e_sub.setText(r["narration"] or "")
        self.e_date.setDate(QtCore.QDate.currentDate())
        self.e_ref.clear()

    def _reload_day(self):
        db = database.current()
        d = self.v_date.date().toString("yyyy-MM-dd")
        cid = self._filter_cid
        # Build WHERE
        where = ["v.voucher_date = ?", "v.voucher_type IN ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT')"]
        params: list = [d]
        if cid is not None:
            where.append("v.company_id = ?"); params.append(cid)
        rows = db.fetchall(
            "SELECT v.voucher_id, v.voucher_type, v.sub_section, v.payment_mode, "
            "       v.gross_amount, c.short_code, p.party_name, v.narration "
            "FROM vouchers v "
            "LEFT JOIN companies c ON c.company_id=v.company_id "
            "LEFT JOIN parties p   ON p.party_id=v.party_id "
            "WHERE " + " AND ".join(where) + " ORDER BY v.voucher_id", tuple(params))
        # Disable sorting while populating so inserts don't reshuffle rows
        self.tbl.setSortingEnabled(False)
        self.tbl.setRowCount(0)
        inflow = outflow = 0.0
        for i, r in enumerate(rows, 1):
            idx = self.tbl.rowCount(); self.tbl.insertRow(idx)
            sl = QtWidgets.QTableWidgetItem(); sl.setData(QtCore.Qt.DisplayRole, i)
            self.tbl.setItem(idx, 0, sl)
            label = r["party_name"] or ""
            if r["narration"]:
                label += f"  — {r['narration']}"
            self.tbl.setItem(idx, 1, QtWidgets.QTableWidgetItem(label))
            self.tbl.setItem(idx, 2, QtWidgets.QTableWidgetItem(r["sub_section"] or ""))
            self.tbl.setItem(idx, 3, QtWidgets.QTableWidgetItem(r["payment_mode"] or ""))
            self.tbl.setItem(idx, 4, QtWidgets.QTableWidgetItem(r["short_code"] or ""))
            amt_item = QtWidgets.QTableWidgetItem()
            amt_item.setData(QtCore.Qt.DisplayRole, float(r["gross_amount"]))
            amt_item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(idx, 5, amt_item)
            if r["voucher_type"] in ("CASH_IN", "RECEIPT"):
                inflow += r["gross_amount"]
            else:
                outflow += r["gross_amount"]
        self.tbl.setSortingEnabled(True)

        # Opening = company openings (scoped) + carry-forward up to view date
        opening = db.fetchone(
            "SELECT COALESCE(SUM(opening_cash),0) AS o FROM companies"
            + (" WHERE company_id=?" if cid is not None else ""),
            (cid,) if cid is not None else ())["o"]
        prev_q = ("SELECT COALESCE(SUM(CASE WHEN voucher_type IN ('CASH_IN','RECEIPT') "
                  "THEN gross_amount ELSE -gross_amount END),0) AS n FROM vouchers "
                  "WHERE voucher_date < ? AND voucher_type IN "
                  "('CASH_IN','CASH_OUT','RECEIPT','PAYMENT')")
        prev_p: list = [d]
        if cid is not None:
            prev_q += " AND company_id=?"; prev_p.append(cid)
        prev = db.fetchone(prev_q, tuple(prev_p))
        running_open = opening + (prev["n"] if prev else 0)
        closing = running_open + inflow - outflow
        scope_txt = "all companies" if cid is None else "selected company"
        self.summary_lbl.setText(
            f"Scope: {scope_txt}   |   "
            f"Opening: {fmt_amt(running_open)}   |   "
            f"Received: {fmt_amt(inflow)}   |   "
            f"Released: {fmt_amt(outflow)}   |   "
            f"Closing: {fmt_amt(closing)}")

    def refresh(self, f: dict):
        """Honour the global toolbar: company + date-to becomes the view date."""
        self._filter_cid = f.get("company_id")
        self._filter_fd  = f.get("from_date")
        self._filter_td  = f.get("to_date")
        # Jump the view date to the filter's end date so users immediately see
        # the day they were looking at in the dashboard.
        if self._filter_td:
            self.v_date.setDate(QtCore.QDate.fromString(self._filter_td, "yyyy-MM-dd"))
        self._reload_combos()
        self._reload_day()
