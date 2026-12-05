"""Sales entry + Money Received entry with dual-type discount support and
bill-by-bill allocation."""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .common import fmt_amt, iso_to_display
from . import party_combo


class DiscountWidget(QtWidgets.QWidget):
    """Flat ₹ / % toggle → emits discount_amount after computing against a base."""
    changed = QtCore.Signal(float)  # discount_amount

    def __init__(self):
        super().__init__()
        self.base = 0.0
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0,0,0,0)
        self.mode = QtWidgets.QComboBox(); self.mode.addItems(["None", "Flat ₹", "Percent %"])
        self.val = QtWidgets.QDoubleSpinBox(); self.val.setRange(0, 1e12); self.val.setDecimals(2)
        self.result = QtWidgets.QLabel("= 0.00")
        h.addWidget(self.mode); h.addWidget(self.val); h.addWidget(self.result)
        self.mode.currentIndexChanged.connect(self._recalc)
        self.val.valueChanged.connect(self._recalc)

    def set_base(self, base: float):
        self.base = float(base)
        self._recalc()

    def _recalc(self, *_):
        m = self.mode.currentIndex()
        v = self.val.value()
        if m == 0:
            amt = 0.0
        elif m == 1:
            amt = min(v, self.base)
        else:
            amt = round(self.base * v / 100.0, 2)
        self.result.setText(f"= {fmt_amt(amt)}")
        self.changed.emit(amt)

    def info(self) -> tuple[str, float, float]:
        m = ["NONE", "FLAT", "PERCENT"][self.mode.currentIndex()]
        return m, self.val.value(), self._current_amount()

    def _current_amount(self) -> float:
        m = self.mode.currentIndex()
        v = self.val.value()
        if m == 0:
            return 0.0
        if m == 1:
            return min(v, self.base)
        return round(self.base * v / 100.0, 2)


class SalesReceiptsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        # Pre-declare combo attributes so _reload_combos() can be called
        # before the receipt tab has been built without crashing.
        self.s_company = self.s_party = None
        self.r_company = self.r_party = None
        self.p_company = self.p_party = None
        self._cgst = self._sgst = self._igst = 0.0
        self._pcgst = self._psgst = self._pigst = 0.0
        tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._build_sales_tab(), "Sales Entry")
        tabs.addTab(self._build_receipt_tab(), "Money Received (Receipt)")
        tabs.addTab(self._build_purchase_tab(), "Purchase Entry")
        v = QtWidgets.QVBoxLayout(self); v.addWidget(tabs)
        # Populate all tabs' combos once, after all are constructed.
        self._reload_combos()

    # ---------- Sales ----------
    def _build_sales_tab(self):
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        self.s_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.s_date.setCalendarPopup(True); self.s_date.setDisplayFormat("dd-MMM-yy")
        self.s_company = QtWidgets.QComboBox()
        self.s_party = party_combo.make_party_combo(include_direct_row=False)
        _s_add = party_combo.add_party_button(self.s_party, default_type="DEBTOR", parent=self)
        _s_host = QtWidgets.QWidget()
        _sh = QtWidgets.QHBoxLayout(_s_host); _sh.setContentsMargins(0,0,0,0); _sh.setSpacing(6)
        _sh.addWidget(self.s_party, 1); _sh.addWidget(_s_add, 0)
        self.s_ref = QtWidgets.QLineEdit(); self.s_ref.setPlaceholderText("e.g. TPPL/1150/26-27")
        self.s_taxable = QtWidgets.QDoubleSpinBox(); self.s_taxable.setRange(0, 1e12); self.s_taxable.setDecimals(2); self.s_taxable.setGroupSeparatorShown(True)
        self.s_rate = QtWidgets.QDoubleSpinBox(); self.s_rate.setRange(0, 28); self.s_rate.setDecimals(2); self.s_rate.setSuffix(" %"); self.s_rate.setValue(18.0)
        self.s_gst_lbl = QtWidgets.QLabel("CGST 0.00  SGST 0.00  IGST 0.00  (intra-state)")
        self.s_gross = QtWidgets.QDoubleSpinBox(); self.s_gross.setRange(0, 1e12); self.s_gross.setDecimals(2); self.s_gross.setGroupSeparatorShown(True)
        self.s_gross.setReadOnly(True)
        self.s_disc = DiscountWidget()
        self.s_credit_days = QtWidgets.QSpinBox(); self.s_credit_days.setRange(0, 365); self.s_credit_days.setValue(15)
        self.s_narr = QtWidgets.QLineEdit()
        self.s_net = QtWidgets.QLabel("Net receivable: 0.00")

        f.addRow("Date",            self.s_date)
        f.addRow("Company",         self.s_company)
        f.addRow("Party",           _s_host)
        f.addRow("Ref / Inv. #",    self.s_ref)
        f.addRow("Taxable amount",  self.s_taxable)
        f.addRow("GST rate",        self.s_rate)
        f.addRow("GST breakup",     self.s_gst_lbl)
        f.addRow("Invoice total",   self.s_gross)
        f.addRow("Invoice discount",self.s_disc)
        f.addRow("Credit days",     self.s_credit_days)
        f.addRow("Narration",       self.s_narr)
        f.addRow("",                self.s_net)
        self.s_taxable.valueChanged.connect(self._recalc_gst)
        self.s_rate.valueChanged.connect(self._recalc_gst)
        self.s_company.currentIndexChanged.connect(self._recalc_gst)
        self.s_party.currentIndexChanged.connect(self._recalc_gst)
        self.s_gross.valueChanged.connect(lambda v: self.s_disc.set_base(v))
        self.s_disc.changed.connect(lambda d: self.s_net.setText(f"Net receivable: {fmt_amt(self.s_gross.value()-d)}"))

        save = QtWidgets.QPushButton("Save Sale (Ctrl+S)"); save.setShortcut("Ctrl+S"); save.clicked.connect(self._save_sale)
        f.addRow(save)
        return w

    def _recalc_gst(self, *_):
        taxable = self.s_taxable.value()
        rate    = self.s_rate.value()
        cid     = self.s_company.currentData()
        pid     = self.s_party.currentData()
        cstate = pstate = None
        if cid is not None:
            row = database.current().fetchone("SELECT state_code FROM companies WHERE company_id=?", (cid,))
            if row: cstate = (row["state_code"] or "").strip()
        if pid is not None:
            row = database.current().fetchone("SELECT state_code FROM parties WHERE party_id=?", (pid,))
            if row: pstate = (row["state_code"] or "").strip()
        inter_state = bool(cstate and pstate and cstate != pstate)
        gst_amt = round(taxable * rate / 100.0, 2)
        if inter_state:
            self._cgst = self._sgst = 0.0
            self._igst = gst_amt
            label_state = "inter-state"
        else:
            self._cgst = self._sgst = round(gst_amt / 2.0, 2)
            self._igst = 0.0
            label_state = "intra-state" if (cstate and pstate) else "state unknown — assumed intra"
        self.s_gst_lbl.setText(
            f"CGST {fmt_amt(self._cgst)}  SGST {fmt_amt(self._sgst)}  IGST {fmt_amt(self._igst)}  ({label_state})")
        total = taxable + self._cgst + self._sgst + self._igst
        self.s_gross.blockSignals(True)
        self.s_gross.setValue(total)
        self.s_gross.blockSignals(False)
        self.s_disc.set_base(total)

    def _reload_combos(self):
        """Idempotent: refresh company + party + bank combos for whichever tabs exist."""
        db = database.current()
        companies = db.fetchall("SELECT company_id, short_code FROM companies WHERE is_active=1")
        parties   = db.fetchall("SELECT party_id, party_name FROM parties ORDER BY party_name")
        banks     = db.fetchall("SELECT account_name FROM bank_accounts WHERE is_active=1 ORDER BY account_name")
        for attr in ("s_company", "r_company", "p_company"):
            cb = getattr(self, attr, None)
            if cb is None: continue
            cb.clear()
            for r in companies:
                cb.addItem(r["short_code"], r["company_id"])
        for attr in ("s_party", "r_party", "p_party"):
            cb = getattr(self, attr, None)
            if cb is None: continue
            party_combo.reload_parties(cb, include_direct_row=False)
        rb = getattr(self, "r_bank", None)
        if rb is not None:
            rb.clear()
            for r in banks:
                rb.addItem(r["account_name"])
            # Always allow these generic modes too
            for extra in ("CASH", "CHEQUE", "NEFT/UPI", "RTGS"):
                if rb.findText(extra) < 0:
                    rb.addItem(extra)

    def _save_sale(self):
        from .. import session
        db = database.current()
        taxable = self.s_taxable.value()
        gross = self.s_gross.value()
        if taxable <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Taxable amount must be > 0"); return
        dmode, dval, damt = self.s_disc.info()
        net = gross - damt
        party_id = party_combo.resolve_or_prompt(
            self.s_party, default_type="DEBTOR", parent=self)
        if party_id is None:
            QtWidgets.QMessageBox.warning(self, "Party", "Pick or add a party first."); return
        comp_id = self.s_company.currentData()
        iso = self.s_date.date().toString("yyyy-MM-dd")
        due = self.s_date.date().addDays(self.s_credit_days.value()).toString("yyyy-MM-dd")
        cgst, sgst, igst = self._cgst, self._sgst, self._igst
        rate = self.s_rate.value()
        sales_ledger = "IGST SALES" if igst > 0 else "CGST+SGST SALES"
        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at,taxable_amount,gst_rate,cgst,sgst,igst) "
                "VALUES(?,?,?,?,?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (comp_id, iso, "SALES", self.s_ref.text().strip(), party_id,
                 "", sales_ledger, gross, dmode, dval, damt, net, due,
                 self.s_narr.text(), session.user(), int(time.time()),
                 taxable, rate, cgst, sgst, igst))
            vid = cur.lastrowid
            # Debit party (receivable)
            db.execute(
                "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (vid, comp_id, iso, party_id, "To", sales_ledger,
                 "Sale", self.s_ref.text().strip(), net, 0))
            # GST breakup for the ledger
            for lbl, amt in (("CGST", cgst), ("SGST", sgst), ("IGST", igst)):
                if amt > 0:
                    db.execute(
                        "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                        "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (vid, comp_id, iso, party_id, "To", f"GST Output — {lbl}",
                         "Sale", self.s_ref.text().strip(), 0, amt))
            if damt > 0:
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (vid, comp_id, iso, party_id, "To", "Invoice Discount",
                     "Sale", self.s_ref.text().strip(), 0, damt))
            db.execute(
                "INSERT INTO pending_bills(company_id,party_id,bill_date,ref_no,"
                "opening_amount,pending_amount,dr_cr,due_date,status) "
                "VALUES(?,?,?,?,?,?, 'Dr', ?, 'OPEN')",
                (comp_id, party_id, iso, self.s_ref.text().strip(), net, net, due))
            db.log(session.user(), "CREATE", "sales", str(vid),
                   {"amount": net, "taxable": taxable, "gst": cgst+sgst+igst})
        QtWidgets.QMessageBox.information(self, "Saved", "Sale recorded.")
        self.s_taxable.setValue(0); self.s_ref.clear(); self.s_narr.clear()
        self._recalc_gst()

    # ---------- Receipt with bill allocation ----------
    def _build_receipt_tab(self):
        w = QtWidgets.QWidget(); layout = QtWidgets.QVBoxLayout(w)
        top = QtWidgets.QFormLayout()
        self.r_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.r_date.setCalendarPopup(True); self.r_date.setDisplayFormat("dd-MMM-yy")
        self.r_company = QtWidgets.QComboBox()
        self.r_vch_no = QtWidgets.QLineEdit()
        self.r_party = party_combo.make_party_combo(include_direct_row=False)
        _r_add = party_combo.add_party_button(self.r_party, default_type="DEBTOR", parent=self)
        _r_host = QtWidgets.QWidget()
        _rh = QtWidgets.QHBoxLayout(_r_host); _rh.setContentsMargins(0,0,0,0); _rh.setSpacing(6)
        _rh.addWidget(self.r_party, 1); _rh.addWidget(_r_add, 0)
        self.r_bank = QtWidgets.QComboBox(); self.r_bank.setEditable(True)
        self.r_amount = QtWidgets.QDoubleSpinBox(); self.r_amount.setRange(0, 1e12); self.r_amount.setDecimals(2); self.r_amount.setGroupSeparatorShown(True)
        self.r_disc = DiscountWidget()
        top.addRow("Date",     self.r_date)
        top.addRow("Company",  self.r_company)
        top.addRow("Vch no.",  self.r_vch_no)
        top.addRow("Party",    _r_host)
        top.addRow("Deposited into / Mode", self.r_bank)
        top.addRow("Amount received", self.r_amount)
        top.addRow("Settlement discount", self.r_disc)
        layout.addLayout(top)

        srch = QtWidgets.QHBoxLayout()
        srch.addWidget(QtWidgets.QLabel("Filter bills:"))
        self.alloc_q = QtWidgets.QLineEdit(); self.alloc_q.setPlaceholderText("by ref no. or date…"); self.alloc_q.setClearButtonEnabled(True)
        self.alloc_q.setMinimumWidth(240)
        self.alloc_q.textChanged.connect(self._filter_allocations)
        srch.addWidget(self.alloc_q); srch.addStretch(1)
        layout.addLayout(srch)

        self.alloc = QtWidgets.QTableWidget(0, 7)
        self.alloc.setHorizontalHeaderLabels(["Bill date","Ref","Opening","Pending","Due","Allocate Cash","Allocate Discount"])
        self.alloc.horizontalHeader().setStretchLastSection(True)
        self.alloc.setSortingEnabled(True); self.alloc.setAlternatingRowColors(True)
        layout.addWidget(self.alloc, 1)

        self.r_party.currentIndexChanged.connect(self._load_bills_for_party)
        self.r_amount.valueChanged.connect(lambda v: self.r_disc.set_base(v))

        btns = QtWidgets.QHBoxLayout()
        self.btn_autoalloc = QtWidgets.QPushButton("Auto-allocate FIFO"); self.btn_autoalloc.clicked.connect(self._auto_allocate)
        self.btn_save_r = QtWidgets.QPushButton("Save Receipt (Ctrl+S)"); self.btn_save_r.setShortcut("Ctrl+S"); self.btn_save_r.clicked.connect(self._save_receipt)
        btns.addStretch(1); btns.addWidget(self.btn_autoalloc); btns.addWidget(self.btn_save_r)
        layout.addLayout(btns)
        return w

    def _filter_allocations(self, text: str):
        q = (text or "").strip().lower()
        for i in range(self.alloc.rowCount()):
            if not q:
                self.alloc.setRowHidden(i, False); continue
            hit = False
            for c in (0, 1):  # date + ref
                it = self.alloc.item(i, c)
                if it and q in it.text().lower(): hit = True; break
            self.alloc.setRowHidden(i, not hit)

    def _load_bills_for_party(self, _idx=0):
        if not hasattr(self, "r_party"): return
        pid = self.r_party.currentData()
        self.alloc.setRowCount(0)
        if pid is None: return
        rows = database.current().fetchall(
            "SELECT bill_id, bill_date, ref_no, opening_amount, pending_amount, due_date "
            "FROM pending_bills WHERE party_id=? AND status<>'SETTLED' AND dr_cr='Dr' "
            "ORDER BY bill_date", (pid,))
        for r in rows:
            i = self.alloc.rowCount(); self.alloc.insertRow(i)
            def set(col, text):
                it = QtWidgets.QTableWidgetItem(text)
                it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
                self.alloc.setItem(i, col, it)
            set(0, iso_to_display(r["bill_date"]))
            set(1, r["ref_no"] or "")
            set(2, fmt_amt(r["opening_amount"]))
            set(3, fmt_amt(r["pending_amount"]))
            set(4, iso_to_display(r["due_date"]))
            for col in (5, 6):
                self.alloc.setItem(i, col, QtWidgets.QTableWidgetItem("0"))
            self.alloc.item(i, 0).setData(QtCore.Qt.UserRole, r["bill_id"])
            self.alloc.item(i, 0).setData(QtCore.Qt.UserRole+1, float(r["pending_amount"]))

    def _auto_allocate(self):
        cash_left = self.r_amount.value()
        disc_left = self.r_disc._current_amount()
        for i in range(self.alloc.rowCount()):
            pend = float(self.alloc.item(i, 0).data(QtCore.Qt.UserRole+1))
            a_cash = min(cash_left, pend); cash_left -= a_cash
            remaining = pend - a_cash
            a_disc = min(disc_left, remaining); disc_left -= a_disc
            self.alloc.item(i, 5).setText(fmt_amt(a_cash))
            self.alloc.item(i, 6).setText(fmt_amt(a_disc))
            if cash_left <= 0 and disc_left <= 0:
                break

    def _save_receipt(self):
        from .. import session
        db = database.current()
        amt = self.r_amount.value()
        if amt <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Enter amount > 0"); return
        dmode, dval, damt = self.r_disc.info()
        party_id = party_combo.resolve_or_prompt(
            self.r_party, default_type="DEBTOR", parent=self)
        if party_id is None:
            QtWidgets.QMessageBox.warning(self, "Party", "Pick or add a party first."); return
        comp_id = self.r_company.currentData()
        iso = self.r_date.date().toString("yyyy-MM-dd")

        # Over-allocation guard: sum of all allocations must not exceed
        # (cash received + discount allowed), and no single allocation can
        # exceed its bill's pending amount.
        total_cash = 0.0; total_disc = 0.0
        for i in range(self.alloc.rowCount()):
            try: ac = float(self.alloc.item(i, 5).text().replace(",", "") or 0)
            except ValueError: ac = 0.0
            try: ad = float(self.alloc.item(i, 6).text().replace(",", "") or 0)
            except ValueError: ad = 0.0
            pend = float(self.alloc.item(i, 0).data(QtCore.Qt.UserRole+1) or 0)
            if ac < 0 or ad < 0:
                QtWidgets.QMessageBox.warning(self, "Allocation",
                    f"Row {i+1}: allocations must be non-negative."); return
            if ac + ad > pend + 0.005:
                QtWidgets.QMessageBox.warning(self, "Allocation",
                    f"Row {i+1}: allocation ({fmt_amt(ac+ad)}) exceeds the bill's "
                    f"pending amount ({fmt_amt(pend)})."); return
            total_cash += ac; total_disc += ad
        if total_cash > amt + 0.005:
            QtWidgets.QMessageBox.warning(self, "Allocation",
                f"Total cash allocated ({fmt_amt(total_cash)}) exceeds the "
                f"receipt amount ({fmt_amt(amt)})."); return
        if total_disc > damt + 0.005:
            QtWidgets.QMessageBox.warning(self, "Allocation",
                f"Total discount allocated ({fmt_amt(total_disc)}) exceeds the "
                f"discount entered ({fmt_amt(damt)})."); return

        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at) VALUES(?,?,?,?,?,NULL,?,?,?,?,?,?,?,NULL,?,?,?)",
                (comp_id, iso, "RECEIPT", self.r_vch_no.text().strip(), party_id,
                 self.r_bank.currentText(), "RECEIPT", amt, dmode, dval, damt, amt,
                 "", session.user(), int(time.time())))
            vid = cur.lastrowid
            db.execute(
                "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (vid, comp_id, iso, party_id, "By", self.r_bank.currentText(),
                 "Receipt", self.r_vch_no.text().strip(), 0, amt))
            if damt > 0:
                db.execute(
                    "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                    "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (vid, comp_id, iso, party_id, "By", "Discount Allowed",
                     "Receipt", self.r_vch_no.text().strip(), 0, damt))

            # allocations
            for i in range(self.alloc.rowCount()):
                bid = self.alloc.item(i, 0).data(QtCore.Qt.UserRole)
                try: a_cash = float(self.alloc.item(i, 5).text().replace(",", ""))
                except: a_cash = 0.0
                try: a_disc = float(self.alloc.item(i, 6).text().replace(",", ""))
                except: a_disc = 0.0
                total = a_cash + a_disc
                if total <= 0: continue
                db.execute(
                    "INSERT INTO bill_allocations(receipt_voucher_id,bill_id,cash_received,discount_allowed,total_settled) "
                    "VALUES(?,?,?,?,?)", (vid, bid, a_cash, a_disc, total))
                db.execute("UPDATE pending_bills SET pending_amount=pending_amount-?, "
                           "status=CASE WHEN pending_amount-?<=0 THEN 'SETTLED' ELSE 'PARTIAL' END "
                           "WHERE bill_id=?", (total, total, bid))
            db.log(session.user(), "CREATE", "receipt", str(vid), {"amount": amt, "discount": damt})
        QtWidgets.QMessageBox.information(self, "Saved", "Receipt recorded and allocated.")
        self.r_amount.setValue(0); self.r_vch_no.clear()
        self._load_bills_for_party()

    def refresh(self, _f: dict):
        self._reload_combos()

    # ---------- Purchase ----------
    def _build_purchase_tab(self):
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        self.p_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.p_date.setCalendarPopup(True); self.p_date.setDisplayFormat("dd-MMM-yy")
        self.p_company = QtWidgets.QComboBox()
        self.p_party = party_combo.make_party_combo(include_direct_row=False)
        _p_add = party_combo.add_party_button(self.p_party, default_type="CREDITOR", parent=self)
        _p_host = QtWidgets.QWidget()
        _ph2 = QtWidgets.QHBoxLayout(_p_host); _ph2.setContentsMargins(0,0,0,0); _ph2.setSpacing(6)
        _ph2.addWidget(self.p_party, 1); _ph2.addWidget(_p_add, 0)
        self.p_ref = QtWidgets.QLineEdit(); self.p_ref.setPlaceholderText("Vendor's bill / invoice #")
        self.p_taxable = QtWidgets.QDoubleSpinBox(); self.p_taxable.setRange(0, 1e12); self.p_taxable.setDecimals(2); self.p_taxable.setGroupSeparatorShown(True)
        self.p_rate = QtWidgets.QDoubleSpinBox(); self.p_rate.setRange(0, 28); self.p_rate.setDecimals(2); self.p_rate.setSuffix(" %"); self.p_rate.setValue(18.0)
        self.p_gst_lbl = QtWidgets.QLabel("CGST 0.00  SGST 0.00  IGST 0.00  (intra-state)")
        self.p_gross = QtWidgets.QDoubleSpinBox(); self.p_gross.setRange(0, 1e12); self.p_gross.setDecimals(2); self.p_gross.setGroupSeparatorShown(True)
        self.p_gross.setReadOnly(True)
        self.p_credit_days = QtWidgets.QSpinBox(); self.p_credit_days.setRange(0, 365); self.p_credit_days.setValue(30)
        self.p_narr = QtWidgets.QLineEdit()

        f.addRow("Date",           self.p_date)
        f.addRow("Company",        self.p_company)
        f.addRow("Vendor / Party", _p_host)
        f.addRow("Bill / Inv. #",  self.p_ref)
        f.addRow("Taxable amount", self.p_taxable)
        f.addRow("GST rate",       self.p_rate)
        f.addRow("GST breakup (Input credit)", self.p_gst_lbl)
        f.addRow("Bill total",     self.p_gross)
        f.addRow("Credit days",    self.p_credit_days)
        f.addRow("Narration",      self.p_narr)
        self.p_taxable.valueChanged.connect(self._recalc_purchase_gst)
        self.p_rate.valueChanged.connect(self._recalc_purchase_gst)
        self.p_company.currentIndexChanged.connect(self._recalc_purchase_gst)
        self.p_party.currentIndexChanged.connect(self._recalc_purchase_gst)

        save = QtWidgets.QPushButton("Save Purchase (Ctrl+S)"); save.setShortcut("Ctrl+S"); save.clicked.connect(self._save_purchase)
        f.addRow(save)
        return w

    def _recalc_purchase_gst(self, *_):
        taxable = self.p_taxable.value()
        rate    = self.p_rate.value()
        cid     = self.p_company.currentData()
        pid     = self.p_party.currentData()
        cstate = pstate = None
        if cid is not None:
            row = database.current().fetchone("SELECT state_code FROM companies WHERE company_id=?", (cid,))
            if row: cstate = (row["state_code"] or "").strip()
        if pid is not None:
            row = database.current().fetchone("SELECT state_code FROM parties WHERE party_id=?", (pid,))
            if row: pstate = (row["state_code"] or "").strip()
        inter = bool(cstate and pstate and cstate != pstate)
        gst_amt = round(taxable * rate / 100.0, 2)
        if inter:
            self._pcgst = self._psgst = 0.0; self._pigst = gst_amt; label = "inter-state"
        else:
            self._pcgst = self._psgst = round(gst_amt / 2.0, 2); self._pigst = 0.0
            label = "intra-state" if (cstate and pstate) else "state unknown — assumed intra"
        self.p_gst_lbl.setText(
            f"CGST {fmt_amt(self._pcgst)}  SGST {fmt_amt(self._psgst)}  IGST {fmt_amt(self._pigst)}  ({label})")
        total = taxable + self._pcgst + self._psgst + self._pigst
        self.p_gross.blockSignals(True); self.p_gross.setValue(total); self.p_gross.blockSignals(False)

    def _save_purchase(self):
        from .. import session
        db = database.current()
        taxable = self.p_taxable.value()
        if taxable <= 0:
            QtWidgets.QMessageBox.warning(self, "Amount", "Taxable amount must be > 0"); return
        gross = self.p_gross.value()
        party_id = party_combo.resolve_or_prompt(
            self.p_party, default_type="VENDOR", parent=self)
        if party_id is None:
            QtWidgets.QMessageBox.warning(self, "Party", "Pick or add a party first."); return
        comp_id = self.p_company.currentData()
        iso = self.p_date.date().toString("yyyy-MM-dd")
        due = self.p_date.date().addDays(self.p_credit_days.value()).toString("yyyy-MM-dd")
        rate = self.p_rate.value()
        label = "IGST PURCHASES" if self._pigst > 0 else "CGST+SGST PURCHASES"
        with db.tx():
            cur = db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at,taxable_amount,gst_rate,cgst,sgst,igst) "
                "VALUES(?,?,?,?,?,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (comp_id, iso, "PURCHASE", self.p_ref.text().strip(), party_id,
                 "", label, gross, "NONE", 0, 0, gross, due,
                 self.p_narr.text(), session.user(), int(time.time()),
                 taxable, rate, self._pcgst, self._psgst, self._pigst))
            vid = cur.lastrowid
            # Credit party (payable)
            db.execute(
                "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (vid, comp_id, iso, party_id, "By", label,
                 "Purchase", self.p_ref.text().strip(), 0, gross))
            for lbl, amt in (("CGST", self._pcgst), ("SGST", self._psgst), ("IGST", self._pigst)):
                if amt > 0:
                    db.execute(
                        "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                        "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (vid, comp_id, iso, party_id, "To", f"GST Input — {lbl}",
                         "Purchase", self.p_ref.text().strip(), amt, 0))
            # Payable: open Cr bill
            db.execute(
                "INSERT INTO pending_bills(company_id,party_id,bill_date,ref_no,"
                "opening_amount,pending_amount,dr_cr,due_date,status) "
                "VALUES(?,?,?,?,?,?, 'Cr', ?, 'OPEN')",
                (comp_id, party_id, iso, self.p_ref.text().strip(), gross, gross, due))
            db.log(session.user(), "CREATE", "purchase", str(vid),
                   {"amount": gross, "taxable": taxable})
        QtWidgets.QMessageBox.information(self, "Saved", "Purchase recorded.")
        self.p_taxable.setValue(0); self.p_ref.clear(); self.p_narr.clear()
        self._recalc_purchase_gst()
