"""Voucher Browser — list every voucher, filter by type/company/user, open a
detail view, and REVERSE an entry by auto-posting a flipped Journal voucher."""
from __future__ import annotations
import time
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database, session, ui_state
from .common import fmt_amt, iso_to_display
from .theme import TOKENS


VOUCHER_TYPES = ["(All)", "SALES", "PURCHASE", "RECEIPT", "PAYMENT",
                 "CASH_IN", "CASH_OUT", "JOURNAL", "CONTRA",
                 "CREDIT_NOTE", "DEBIT_NOTE", "DISCOUNT"]


class VouchersBrowserPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 22); v.setSpacing(10)

        v.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:20pt;font-weight:700;color:{TOKENS['text']}'>Vouchers</div>"
            f"<div style='color:{TOKENS['text_muted']}'>Browse every voucher, view details, or reverse</div>"))

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Type:"))
        self.cb_type = QtWidgets.QComboBox(); self.cb_type.addItems(VOUCHER_TYPES)
        top.addWidget(self.cb_type)
        top.addWidget(QtWidgets.QLabel("Company:"))
        self.cb_co = QtWidgets.QComboBox(); self.cb_co.addItem("(All)", None)
        top.addWidget(self.cb_co)
        top.addWidget(QtWidgets.QLabel("Posted by:"))
        self.cb_user = QtWidgets.QComboBox(); self.cb_user.addItem("(All)", None)
        top.addWidget(self.cb_user)
        top.addWidget(QtWidgets.QLabel("Search:"))
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText("Voucher #, party, narration…"); self.q.setClearButtonEnabled(True)
        self.q.setMinimumWidth(240)
        top.addWidget(self.q)
        b = QtWidgets.QPushButton("Refresh"); b.setProperty("primary", True); b.clicked.connect(self._reload); top.addWidget(b)
        top.addStretch(1)
        v.addLayout(top)

        self.tbl = QtWidgets.QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels(["ID", "Date", "Type", "Vch #", "Company",
                                            "Party", "Amount", "By"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setSortingEnabled(True); self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tbl.doubleClicked.connect(self._open_detail)
        ui_state.attach_column_persistence(self.tbl, "vouchers_browser")
        v.addWidget(self.tbl, 1)

        bottom = QtWidgets.QHBoxLayout()
        self.foot = QtWidgets.QLabel(""); self.foot.setStyleSheet("padding:4px 0;")
        bottom.addWidget(self.foot); bottom.addStretch(1)
        b_detail = QtWidgets.QPushButton("View details"); b_detail.clicked.connect(self._open_detail); bottom.addWidget(b_detail)
        b_rev = QtWidgets.QPushButton("Reverse selected"); b_rev.setStyleSheet("background:#b91c1c;color:white;")
        b_rev.clicked.connect(self._reverse_selected); bottom.addWidget(b_rev)
        v.addLayout(bottom)

        self.q.textChanged.connect(self._reload)
        self.cb_type.currentIndexChanged.connect(self._reload)
        self.cb_co.currentIndexChanged.connect(self._reload)
        self.cb_user.currentIndexChanged.connect(self._reload)

        self._load_combos()
        QtCore.QTimer.singleShot(0, self._reload)

    def _load_combos(self):
        db = database.current()
        for r in db.fetchall("SELECT company_id, short_code FROM companies ORDER BY short_code"):
            self.cb_co.addItem(r["short_code"], r["company_id"])
        for r in db.fetchall("SELECT DISTINCT created_by FROM vouchers WHERE created_by IS NOT NULL ORDER BY created_by"):
            if r["created_by"]: self.cb_user.addItem(r["created_by"], r["created_by"])

    def _reload(self):
        db = database.current()
        where = ["1=1"]; params: list = []
        t = self.cb_type.currentText()
        if t != "(All)":
            where.append("v.voucher_type=?"); params.append(t)
        cid = self.cb_co.currentData()
        if cid is not None:
            where.append("v.company_id=?"); params.append(cid)
        u = self.cb_user.currentData()
        if u is not None:
            where.append("v.created_by=?"); params.append(u)
        q = (self.q.text() or "").strip()
        if q:
            where.append("(v.voucher_no LIKE ? OR v.narration LIKE ? OR p.party_name LIKE ?)")
            like = f"%{q}%"; params += [like, like, like]
        rows = db.fetchall(
            "SELECT v.voucher_id, v.voucher_date, v.voucher_type, v.voucher_no, "
            "       v.gross_amount, v.created_by, v.is_reversed, v.reversed_by, "
            "       c.short_code, p.party_name "
            "FROM vouchers v "
            "LEFT JOIN companies c ON c.company_id=v.company_id "
            "LEFT JOIN parties p   ON p.party_id=v.party_id "
            "WHERE " + " AND ".join(where) +
            " ORDER BY v.voucher_id DESC LIMIT 1000", tuple(params))
        self.tbl.setSortingEnabled(False); self.tbl.setRowCount(0)
        total = 0.0
        for r in rows:
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            id_it = QtWidgets.QTableWidgetItem(); id_it.setData(QtCore.Qt.DisplayRole, int(r["voucher_id"]))
            id_it.setData(QtCore.Qt.UserRole, r["voucher_id"])
            self.tbl.setItem(i, 0, id_it)
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(iso_to_display(r["voucher_date"])))
            self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["voucher_type"]))
            self.tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(r["voucher_no"] or ""))
            self.tbl.setItem(i, 4, QtWidgets.QTableWidgetItem(r["short_code"] or ""))
            self.tbl.setItem(i, 5, QtWidgets.QTableWidgetItem(r["party_name"] or ""))
            amt = QtWidgets.QTableWidgetItem(); amt.setData(QtCore.Qt.DisplayRole, float(r["gross_amount"]))
            amt.setText(fmt_amt(r["gross_amount"])); amt.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, 6, amt)
            self.tbl.setItem(i, 7, QtWidgets.QTableWidgetItem(r["created_by"] or ""))
            if r["is_reversed"]:
                for c in range(self.tbl.columnCount()):
                    item = self.tbl.item(i, c)
                    if item:
                        f = item.font(); f.setStrikeOut(True); item.setFont(f)
                        item.setForeground(QtGui.QBrush(QtGui.QColor(TOKENS["text_muted"])))
            total += float(r["gross_amount"])
        self.tbl.setSortingEnabled(True)
        self.foot.setText(f"<b>{len(rows)}</b> vouchers · Σ {fmt_amt(total)}")

    def _current_voucher_id(self) -> int | None:
        r = self.tbl.currentRow()
        if r < 0: return None
        it = self.tbl.item(r, 0)
        return int(it.data(QtCore.Qt.UserRole)) if it else None

    def _open_detail(self, *_):
        vid = self._current_voucher_id()
        if vid is None:
            QtWidgets.QMessageBox.information(self, "No selection", "Select a voucher row first."); return
        db = database.current()
        v = db.fetchone("SELECT v.*, c.short_code, p.party_name FROM vouchers v "
                        "LEFT JOIN companies c ON c.company_id=v.company_id "
                        "LEFT JOIN parties p ON p.party_id=v.party_id "
                        "WHERE voucher_id=?", (vid,))
        if not v:
            QtWidgets.QMessageBox.warning(self, "Not found", "Voucher gone."); return
        lines = db.fetchall(
            "SELECT entry_date, to_by, particulars, debit, credit "
            "FROM voucher_ledger_lines WHERE voucher_id=? ORDER BY line_id", (vid,))
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle(f"Voucher {vid} — {v['voucher_type']}")
        dlg.resize(760, 520)
        lay = QtWidgets.QVBoxLayout(dlg)
        header = (f"<b>{v['voucher_type']}</b> · {iso_to_display(v['voucher_date'])} · "
                  f"Vch no. {v['voucher_no'] or '-'}<br>"
                  f"Company: {v['short_code'] or '-'} · Party: {v['party_name'] or '-'}<br>"
                  f"Gross: ₹{fmt_amt(v['gross_amount'])} · "
                  f"GST: CGST {fmt_amt(v['cgst'])} SGST {fmt_amt(v['sgst'])} IGST {fmt_amt(v['igst'])}<br>"
                  f"Narration: {v['narration'] or ''}<br>"
                  f"Posted by: {v['created_by'] or ''} on "
                  f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(v['created_at']))}")
        if v["is_reversed"]:
            header += f"<br><b style='color:#b91c1c'>REVERSED</b> by voucher #{v['reversed_by']}"
        lay.addWidget(QtWidgets.QLabel(header))
        tbl = QtWidgets.QTableWidget(len(lines), 5)
        tbl.setHorizontalHeaderLabels(["Date","To/By","Particulars","Debit","Credit"])
        tbl.horizontalHeader().setStretchLastSection(True)
        for i, l in enumerate(lines):
            tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(iso_to_display(l["entry_date"])))
            tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(l["to_by"]))
            tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(l["particulars"]))
            d = QtWidgets.QTableWidgetItem(fmt_amt(l["debit"]) if l["debit"] else ""); d.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            c = QtWidgets.QTableWidgetItem(fmt_amt(l["credit"]) if l["credit"] else ""); c.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            tbl.setItem(i, 3, d); tbl.setItem(i, 4, c)
        lay.addWidget(tbl, 1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject); lay.addWidget(bb)
        dlg.exec()

    def _reverse_selected(self):
        if not session.is_admin():
            QtWidgets.QMessageBox.warning(self, "Not allowed", "Only ADMIN can reverse vouchers."); return
        vid = self._current_voucher_id()
        if vid is None:
            QtWidgets.QMessageBox.information(self, "No selection", "Select a voucher first."); return
        db = database.current()
        v = db.fetchone("SELECT * FROM vouchers WHERE voucher_id=?", (vid,))
        if not v:
            QtWidgets.QMessageBox.warning(self, "Gone", "Voucher no longer exists."); return
        if v["is_reversed"]:
            QtWidgets.QMessageBox.information(self, "Already reversed",
                f"This voucher is already reversed by voucher #{v['reversed_by']}."); return
        reply = QtWidgets.QMessageBox.question(
            self, "Reverse voucher",
            f"Create a reversing entry for voucher #{vid} ({v['voucher_type']}, "
            f"₹{fmt_amt(v['gross_amount'])})?\n\n"
            "This posts a new JOURNAL voucher that flips every ledger line of the "
            "original, so the net effect on the books is zero. The original voucher "
            "is marked REVERSED but is NOT deleted (audit preserved).",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply != QtWidgets.QMessageBox.Yes: return
        lines = db.fetchall("SELECT * FROM voucher_ledger_lines WHERE voucher_id=? ORDER BY line_id", (vid,))
        today = time.strftime("%Y-%m-%d")
        try:
            with db.tx():
                cur = db.execute(
                    "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                    "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                    "discount_type,discount_value,discount_amount,net_amount,due_date,"
                    "narration,created_by,created_at) "
                    "VALUES(?,?,?,?,?,NULL,'',?,?,'NONE',0,0,?,NULL,?,?,?)",
                    (v["company_id"], today, "JOURNAL", f"REV-{vid}",
                     v["party_id"], "REVERSAL", v["gross_amount"], v["gross_amount"],
                     f"Reversal of voucher #{vid} ({v['voucher_type']})",
                     session.user(), int(time.time())))
                new_vid = cur.lastrowid
                for l in lines:
                    db.execute(
                        "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                        "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (new_vid, v["company_id"], today, l["party_id"],
                         "By" if l["to_by"] == "To" else "To",
                         f"(Reversal) {l['particulars']}",
                         "Reversal", f"REV-{vid}",
                         l["credit"], l["debit"]))  # flip debit/credit
                # Re-open any pending bills that THIS voucher created (sales/purchases)
                db.execute("UPDATE pending_bills SET status='OPEN', "
                           "pending_amount=opening_amount "
                           "WHERE bill_date=? AND party_id=? AND ref_no=?",
                           (v["voucher_date"], v["party_id"], v["voucher_no"] or ""))
                db.execute("UPDATE vouchers SET is_reversed=1, reversed_by=? WHERE voucher_id=?",
                           (new_vid, vid))
                db.log(session.user(), "REVERSE", "voucher", str(vid),
                       {"new_voucher": new_vid, "amount": v["gross_amount"]})
            QtWidgets.QMessageBox.information(self, "Reversed",
                f"Voucher #{vid} reversed. New JOURNAL voucher #{new_vid} posted today.")
            self._reload()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Reverse failed", str(e))

    def refresh(self, _f):
        # Honour the global toolbar search so a single query propagates.
        g = (_f or {}).get("search") or ""
        if g and not self.q.text().strip():
            self.q.setText(g)
        self._reload()
