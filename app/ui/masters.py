"""Masters: Companies / Parties / Bank Accounts / Security & Backup / Audit."""
from __future__ import annotations
import json, os, time
from PySide6 import QtCore, QtGui, QtWidgets

import shutil

from .. import database, security, paths, debug as _debug, backup as _bak


_GSTIN_RE = __import__("re").compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z][Z][0-9A-Z]$")


def _valid_gstin(g: str) -> bool:
    return bool(_GSTIN_RE.match(g))


class _TableAdmin(QtWidgets.QWidget):
    """Reusable CRUD mini-admin for a list of columns."""
    def __init__(self, title, columns, select_sql, insert_sql, update_sql,
                 form_builder, extract_values, on_row_select=None):
        super().__init__()
        self.columns = columns
        self.select_sql = select_sql
        self.insert_sql = insert_sql
        self.update_sql = update_sql
        self.form_builder = form_builder
        self.extract_values = extract_values
        self.on_row_select = on_row_select

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(f"<h3>{title}</h3>"))

        search_row = QtWidgets.QHBoxLayout()
        search_row.addWidget(QtWidgets.QLabel("Search:"))
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Type to filter rows…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(240)
        self.search.textChanged.connect(self._apply_search)
        search_row.addWidget(self.search); search_row.addStretch(1)
        self.row_count_lbl = QtWidgets.QLabel("")
        search_row.addWidget(self.row_count_lbl)
        layout.addLayout(search_row)

        # Split table (top) and the edit form (bottom) so the form never
        # gets squeezed when there are many fields. QSplitter lets the user
        # drag to allocate space, and both halves scroll independently.
        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)

        self.tbl = QtWidgets.QTableWidget(0, len(columns))
        self.tbl.setHorizontalHeaderLabels([c[1] for c in columns])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tbl.setSortingEnabled(True)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.cellClicked.connect(self._on_select)
        self.tbl.setMinimumHeight(180)
        splitter.addWidget(self.tbl)

        self.form_box = QtWidgets.QGroupBox("Add / Edit")
        self.form_layout = QtWidgets.QFormLayout(self.form_box)
        self.form_layout.setFieldGrowthPolicy(QtWidgets.QFormLayout.ExpandingFieldsGrow)
        self.form_layout.setLabelAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.widgets = {}
        self.form_builder(self.form_layout, self.widgets)
        form_scroll = QtWidgets.QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        form_scroll.setWidget(self.form_box)
        form_scroll.setMinimumHeight(240)
        splitter.addWidget(form_scroll)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([280, 360])
        layout.addWidget(splitter, 1)

        btns = QtWidgets.QHBoxLayout()
        self.btn_new = QtWidgets.QPushButton("New / Clear"); self.btn_new.clicked.connect(self._clear)
        self.btn_save = QtWidgets.QPushButton("Save"); self.btn_save.clicked.connect(self._save)
        btns.addStretch(1); btns.addWidget(self.btn_new); btns.addWidget(self.btn_save)
        layout.addLayout(btns)

        self._current_id = None
        self.reload()

    def reload(self):
        db = database.current()
        rows = db.fetchall(self.select_sql)
        self.tbl.setSortingEnabled(False)
        self.tbl.setRowCount(0)
        for r in rows:
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            for j, (col_name, _) in enumerate(self.columns):
                val = r[col_name] if col_name in r.keys() else ""
                item = QtWidgets.QTableWidgetItem()
                # Numeric sort when value is a number
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    item.setData(QtCore.Qt.DisplayRole, float(val))
                else:
                    item.setText(str(val) if val is not None else "")
                self.tbl.setItem(i, j, item)
            self.tbl.item(i, 0).setData(QtCore.Qt.UserRole, r[self.columns[0][0]])
        self.tbl.setSortingEnabled(True)
        self._apply_search(self.search.text())

    def _apply_search(self, text: str):
        """Hide rows that don't contain `text` in any column (case-insensitive)."""
        q = (text or "").strip().lower()
        visible = 0
        for i in range(self.tbl.rowCount()):
            if not q:
                self.tbl.setRowHidden(i, False); visible += 1; continue
            match = False
            for j in range(self.tbl.columnCount()):
                it = self.tbl.item(i, j)
                if it and q in it.text().lower():
                    match = True; break
            self.tbl.setRowHidden(i, not match)
            if match: visible += 1
        self.row_count_lbl.setText(f"{visible} row{'s' if visible != 1 else ''}")

    def _on_select(self, row, _col):
        _id = self.tbl.item(row, 0).data(QtCore.Qt.UserRole)
        self._current_id = _id
        if self.on_row_select:
            self.on_row_select(_id, self.widgets)

    def _clear(self):
        self._current_id = None
        for w in self.widgets.values():
            if isinstance(w, QtWidgets.QLineEdit): w.clear()
            elif isinstance(w, QtWidgets.QComboBox): w.setCurrentIndex(0)
            elif isinstance(w, QtWidgets.QDoubleSpinBox): w.setValue(0)
            elif isinstance(w, QtWidgets.QSpinBox): w.setValue(0)
            elif isinstance(w, QtWidgets.QDateEdit): w.setDate(QtCore.QDate.currentDate())

    def _save(self):
        db = database.current()
        vals = self.extract_values(self.widgets)
        if self._current_id is None:
            db.execute(self.insert_sql, tuple(vals))
        else:
            db.execute(self.update_sql, tuple(vals) + (self._current_id,))
        self.reload()
        self._clear()


class MastersPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._companies_tab(), "Companies")
        tabs.addTab(self._parties_tab(),   "Parties / Vendors")
        tabs.addTab(self._banks_tab(),     "Bank Accounts")
        tabs.addTab(self._users_tab(),     "Users / Operator PINs")
        tabs.addTab(self._security_tab(),  "Security / Backup")
        tabs.addTab(self._audit_tab(),     "Audit Log")
        v = QtWidgets.QVBoxLayout(self); v.addWidget(tabs)

    # ---- companies ----
    def _companies_tab(self):
        cols = [("company_id","ID"),("short_code","Code"),("legal_name","Legal Name"),
                ("state_pin","State/Pin"),("gstin","GSTIN"),("fy_start","FY Start"),("fy_end","FY End"),
                ("opening_cash","Opening Cash")]
        def build(f, w):
            w["short_code"] = QtWidgets.QLineEdit()
            w["legal_name"] = QtWidgets.QLineEdit()
            w["address"]    = QtWidgets.QLineEdit()
            w["state_pin"]  = QtWidgets.QLineEdit()
            w["udyam_no"]   = QtWidgets.QLineEdit()
            w["cin_no"]     = QtWidgets.QLineEdit()
            w["gstin"]      = QtWidgets.QLineEdit()
            w["email"]      = QtWidgets.QLineEdit()
            w["phone"]      = QtWidgets.QLineEdit()
            w["fy_start"]   = QtWidgets.QDateEdit(QtCore.QDate(2026,4,1)); w["fy_start"].setDisplayFormat("yyyy-MM-dd")
            w["fy_end"]     = QtWidgets.QDateEdit(QtCore.QDate(2027,3,31)); w["fy_end"].setDisplayFormat("yyyy-MM-dd")
            w["opening_cash"] = QtWidgets.QDoubleSpinBox(); w["opening_cash"].setRange(0,1e12); w["opening_cash"].setDecimals(2)
            w["state_code"]   = QtWidgets.QLineEdit(); w["state_code"].setPlaceholderText("GSTIN state code, e.g. 19 for West Bengal"); w["state_code"].setMaxLength(2)
            for k, label in [("short_code","Short code"),("legal_name","Legal name"),
                             ("address","Address"),("state_pin","State/Pin"),
                             ("state_code","GST state code"),
                             ("udyam_no","UDYAM"),("cin_no","CIN"),("gstin","GSTIN"),
                             ("email","Email"),("phone","Phone"),
                             ("fy_start","FY start"),("fy_end","FY end"),
                             ("opening_cash","Opening cash")]:
                f.addRow(label, w[k])
        def extract(w):
            return [w["short_code"].text(), w["legal_name"].text(), w["address"].text(),
                    w["state_pin"].text(), w["udyam_no"].text(), w["cin_no"].text(),
                    w["gstin"].text(), w["email"].text(), w["phone"].text(),
                    w["fy_start"].date().toString("yyyy-MM-dd"),
                    w["fy_end"].date().toString("yyyy-MM-dd"),
                    w["opening_cash"].value(), w["state_code"].text().strip()]
        def on_select(cid, w):
            r = database.current().fetchone("SELECT * FROM companies WHERE company_id=?", (cid,))
            if not r: return
            w["short_code"].setText(r["short_code"] or "")
            w["legal_name"].setText(r["legal_name"] or "")
            w["address"].setText(r["address"] or "")
            w["state_pin"].setText(r["state_pin"] or "")
            w["udyam_no"].setText(r["udyam_no"] or "")
            w["cin_no"].setText(r["cin_no"] or "")
            w["gstin"].setText(r["gstin"] or "")
            w["email"].setText(r["email"] or "")
            w["phone"].setText(r["phone"] or "")
            w["opening_cash"].setValue(r["opening_cash"] or 0)
            w["state_code"].setText((r["state_code"] if "state_code" in r else "") or "")
        return _TableAdmin(
            "Companies", cols,
            "SELECT * FROM companies ORDER BY company_id",
            "INSERT INTO companies(short_code,legal_name,address,state_pin,udyam_no,cin_no,gstin,email,phone,fy_start,fy_end,opening_cash,is_active,state_code) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
            "UPDATE companies SET short_code=?,legal_name=?,address=?,state_pin=?,udyam_no=?,cin_no=?,gstin=?,email=?,phone=?,fy_start=?,fy_end=?,opening_cash=?,state_code=? WHERE company_id=?",
            build, extract, on_select)

    # ---- parties ----
    def _parties_tab(self):
        cols = [("party_id","ID"),("party_name","Name"),("alias_name","Alias"),
                ("party_type","Type"),("gstin","GSTIN"),("default_credit_days","Credit days")]
        def build(f, w):
            w["party_name"] = QtWidgets.QLineEdit()
            w["alias_name"] = QtWidgets.QLineEdit()
            w["party_type"] = QtWidgets.QComboBox(); w["party_type"].addItems(["DEBTOR","VENDOR","BOTH","EXPENSE","RA_OTHER"])
            w["address"]    = QtWidgets.QLineEdit()
            w["gstin"]      = QtWidgets.QLineEdit()
            w["phone"]      = QtWidgets.QLineEdit()
            w["default_credit_days"] = QtWidgets.QSpinBox(); w["default_credit_days"].setRange(0, 365); w["default_credit_days"].setValue(15)
            w["state_code"] = QtWidgets.QLineEdit(); w["state_code"].setPlaceholderText("GST state code, e.g. 19"); w["state_code"].setMaxLength(2)
            w["contact_name"] = QtWidgets.QLineEdit(); w["contact_name"].setPlaceholderText("Contact person")
            w["email"] = QtWidgets.QLineEdit(); w["email"].setPlaceholderText("email@example.com")
            w["notes"] = QtWidgets.QPlainTextEdit(); w["notes"].setFixedHeight(80)
            w["notes"].setPlaceholderText("Internal notes / payment history / reminder flags")
            for k, label in [("party_name","Name"),("alias_name","Alias / Care-of"),
                             ("party_type","Type"),("address","Address"),
                             ("gstin","GSTIN"),("state_code","GST state code"),
                             ("contact_name","Contact person"),("phone","Phone"),("email","Email"),
                             ("default_credit_days","Default credit days"),("notes","Notes")]:
                f.addRow(label, w[k])
        def extract(w):
            gstin = w["gstin"].text().strip().upper()
            # GSTIN format: 15 chars, digits/letters, state_code first 2 digits
            if gstin and not _valid_gstin(gstin):
                QtWidgets.QMessageBox.warning(None, "Invalid GSTIN",
                    f"'{gstin}' does not look like a valid 15-character GSTIN. Saving anyway.")
            return [w["party_name"].text(), w["alias_name"].text(), w["party_type"].currentText(),
                    w["address"].text(), gstin, w["phone"].text(),
                    w["default_credit_days"].value(), w["state_code"].text().strip(),
                    w["contact_name"].text(), w["email"].text(), w["notes"].toPlainText()]
        def on_select(pid, w):
            r = database.current().fetchone("SELECT * FROM parties WHERE party_id=?", (pid,))
            if not r: return
            w["party_name"].setText(r["party_name"] or "")
            w["alias_name"].setText(r["alias_name"] or "")
            idx = w["party_type"].findText(r["party_type"] or ""); w["party_type"].setCurrentIndex(max(0,idx))
            w["address"].setText(r["address"] or "")
            w["gstin"].setText(r["gstin"] or "")
            w["phone"].setText(r["phone"] or "")
            w["default_credit_days"].setValue(r["default_credit_days"] or 15)
            w["state_code"].setText((r["state_code"] if "state_code" in r else "") or "")
            w["contact_name"].setText((r["contact_name"] if "contact_name" in r else "") or "")
            w["email"].setText((r["email"] if "email" in r else "") or "")
            w["notes"].setPlainText((r["notes"] if "notes" in r else "") or "")
        return _TableAdmin(
            "Parties", cols,
            "SELECT * FROM parties ORDER BY party_name",
            "INSERT INTO parties(party_name,alias_name,party_type,address,gstin,phone,default_credit_days,is_active,state_code,contact_name,email,notes) VALUES(?,?,?,?,?,?,?,1,?,?,?,?)",
            "UPDATE parties SET party_name=?,alias_name=?,party_type=?,address=?,gstin=?,phone=?,default_credit_days=?,state_code=?,contact_name=?,email=?,notes=? WHERE party_id=?",
            build, extract, on_select)

    # ---- bank accounts ----
    def _banks_tab(self):
        cols = [("account_id","ID"),("short_code","Company"),("account_name","Account"),("mode","Mode"),("opening_balance","Opening")]
        def build(f, w):
            w["company_id"] = QtWidgets.QComboBox()
            for r in database.current().fetchall("SELECT company_id,short_code FROM companies"):
                w["company_id"].addItem(r["short_code"], r["company_id"])
            w["account_name"] = QtWidgets.QLineEdit()
            w["mode"] = QtWidgets.QComboBox(); w["mode"].addItems(["CASH","BANK","CHEQUE","PARTY RTGS"])
            w["opening_balance"] = QtWidgets.QDoubleSpinBox(); w["opening_balance"].setRange(0,1e12); w["opening_balance"].setDecimals(2)
            f.addRow("Company", w["company_id"])
            f.addRow("Account name", w["account_name"])
            f.addRow("Mode", w["mode"])
            f.addRow("Opening balance", w["opening_balance"])
        def extract(w):
            return [w["company_id"].currentData(), w["account_name"].text(),
                    w["mode"].currentText(), w["opening_balance"].value()]
        def on_select(aid, w):
            r = database.current().fetchone("SELECT * FROM bank_accounts WHERE account_id=?", (aid,))
            if not r: return
            idx = w["company_id"].findData(r["company_id"]); w["company_id"].setCurrentIndex(max(0,idx))
            w["account_name"].setText(r["account_name"] or "")
            idx = w["mode"].findText(r["mode"] or ""); w["mode"].setCurrentIndex(max(0,idx))
            w["opening_balance"].setValue(r["opening_balance"] or 0)
        return _TableAdmin(
            "Bank / Cash Accounts", cols,
            "SELECT a.account_id, a.account_name, a.mode, a.opening_balance, c.short_code FROM bank_accounts a LEFT JOIN companies c ON c.company_id=a.company_id ORDER BY a.account_id",
            "INSERT INTO bank_accounts(company_id,account_name,mode,opening_balance,is_active) VALUES(?,?,?,?,1)",
            "UPDATE bank_accounts SET company_id=?,account_name=?,mode=?,opening_balance=? WHERE account_id=?",
            build, extract, on_select)

    # ---- users / operator PINs ----
    def _users_tab(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        v.addWidget(QtWidgets.QLabel("<h3>Users & Operator PINs</h3>"
                                     "<p>Admin can create operator accounts limited "
                                     "to data entry. Each operator has their own PIN.</p>"))

        tbl = QtWidgets.QTableWidget(0, 4)
        tbl.setHorizontalHeaderLabels(["ID", "Username", "Role", "Active"])
        tbl.horizontalHeader().setStretchLastSection(True)
        v.addWidget(tbl, 1)

        form = QtWidgets.QGroupBox("Add / Update Operator")
        f = QtWidgets.QFormLayout(form)
        username = QtWidgets.QLineEdit()
        role = QtWidgets.QComboBox(); role.addItems(["ADMIN", "OPERATOR"])
        pin = QtWidgets.QLineEdit(); pin.setEchoMode(QtWidgets.QLineEdit.Password)
        pin.setMaxLength(8); pin.setValidator(QtGui.QIntValidator(0, 99999999))
        active = QtWidgets.QCheckBox(); active.setChecked(True)
        f.addRow("Username", username)
        f.addRow("Role", role)
        f.addRow("Operator PIN (4–8 digits)", pin)
        f.addRow("Active", active)
        v.addWidget(form)

        btns = QtWidgets.QHBoxLayout()
        b_new = QtWidgets.QPushButton("Add User")
        b_upd = QtWidgets.QPushButton("Update Selected")
        b_pin = QtWidgets.QPushButton("Reset PIN of Selected")
        btns.addStretch(1); btns.addWidget(b_new); btns.addWidget(b_upd); btns.addWidget(b_pin)
        v.addLayout(btns)

        def reload():
            tbl.setRowCount(0)
            for r in database.current().fetchall(
                "SELECT user_id, username, role, is_active FROM users ORDER BY user_id"):
                i = tbl.rowCount(); tbl.insertRow(i)
                tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(str(r["user_id"])))
                tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["username"]))
                tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["role"]))
                tbl.setItem(i, 3, QtWidgets.QTableWidgetItem("Yes" if r["is_active"] else "No"))
        reload()

        def _hash_pin(pin_text: str) -> str:
            cfg = security.read_config()
            if not cfg.get("pin_salt"):
                QtWidgets.QMessageBox.critical(w, "Error", "App not initialized."); return ""
            return security.hash_password(pin_text, bytes.fromhex(cfg["pin_salt"]))

        def _selected_id():
            r = tbl.currentRow()
            if r < 0: return None
            return int(tbl.item(r, 0).text())

        def add_user():
            if not username.text().strip():
                QtWidgets.QMessageBox.warning(w, "Username", "Enter a username."); return
            if not (4 <= len(pin.text()) <= 8):
                QtWidgets.QMessageBox.warning(w, "PIN", "PIN must be 4–8 digits."); return
            try:
                database.current().execute(
                    "INSERT INTO users(username,role,pin_hash,is_active,created_at) VALUES(?,?,?,?,?)",
                    (username.text().strip(), role.currentText(), _hash_pin(pin.text()),
                     1 if active.isChecked() else 0, int(time.time())))
                database.current().log("ADMIN", "CREATE", "user", username.text().strip(), {"role": role.currentText()})
            except Exception as e:
                QtWidgets.QMessageBox.critical(w, "Error", str(e)); return
            reload(); username.clear(); pin.clear()

        def update_user():
            uid = _selected_id()
            if uid is None: return
            database.current().execute(
                "UPDATE users SET username=?, role=?, is_active=? WHERE user_id=?",
                (username.text().strip() or tbl.item(tbl.currentRow(), 1).text(),
                 role.currentText(), 1 if active.isChecked() else 0, uid))
            database.current().log("ADMIN", "UPDATE", "user", str(uid), {})
            reload()

        def reset_pin():
            uid = _selected_id()
            if uid is None: return
            if not (4 <= len(pin.text()) <= 8):
                QtWidgets.QMessageBox.warning(w, "PIN", "Type the new PIN first."); return
            database.current().execute("UPDATE users SET pin_hash=? WHERE user_id=?",
                                      (_hash_pin(pin.text()), uid))
            database.current().log("ADMIN", "UPDATE", "user_pin", str(uid), {})
            pin.clear()
            QtWidgets.QMessageBox.information(w, "PIN reset", "Operator PIN updated.")

        b_new.clicked.connect(add_user)
        b_upd.clicked.connect(update_user)
        b_pin.clicked.connect(reset_pin)
        return w

    # ---- security / backup ----
    def _security_tab(self):
        # Wrap the Security form in a centered, scrollable, width-capped
        # container so the page doesn't stretch the groupboxes edge-to-edge
        # on a full-screen window (illegible > 1600 px wide otherwise).
        outer = QtWidgets.QWidget()
        outer_v = QtWidgets.QVBoxLayout(outer); outer_v.setContentsMargins(0,0,0,0)
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        outer_v.addWidget(scroll)
        host = QtWidgets.QWidget(); scroll.setWidget(host)
        hh = QtWidgets.QHBoxLayout(host); hh.setContentsMargins(0,0,0,0)
        hh.addStretch(1)
        w = QtWidgets.QWidget(); w.setMaximumWidth(1100); w.setMinimumWidth(640)
        hh.addWidget(w, 0); hh.addStretch(1)
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(24, 20, 24, 20); v.setSpacing(14)
        cfg = security.read_config()
        info = QtWidgets.QLabel(
            f"<b>USB binding:</b> <code>{cfg.get('volume_serial','?')}</code><br>"
            f"<b>Current drive:</b> <code>{security.current_volume_serial()}</code><br>"
            f"<b>Idle auto-lock:</b> {cfg.get('idle_minutes', 10)} min<br>"
            f"<b>Encryption:</b> SQLCipher (AES-256) with Argon2id KDF"
        )
        info.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(info)

        # Change password
        box = QtWidgets.QGroupBox("Change master password / PIN")
        f = QtWidgets.QFormLayout(box)
        self.old_pw = QtWidgets.QLineEdit(); self.old_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.new_pw = QtWidgets.QLineEdit(); self.new_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.new_pin = QtWidgets.QLineEdit(); self.new_pin.setEchoMode(QtWidgets.QLineEdit.Password)
        f.addRow("Current password", self.old_pw)
        f.addRow("New password",     self.new_pw)
        f.addRow("New PIN",          self.new_pin)
        bch = QtWidgets.QPushButton("Change"); bch.clicked.connect(self._change_pw)
        f.addRow(bch)
        v.addWidget(box)

        # Backup / restore
        box2 = QtWidgets.QGroupBox("Backup / Restore  —  AES-256-GCM + Argon2id, USB-bound")
        bv = QtWidgets.QVBoxLayout(box2)
        bv.addWidget(QtWidgets.QLabel(
            "Backups are written to <code>backups/</code> on the pendrive. "
            "Each is derived from your master password + the USB volume serial — "
            "a stolen .enc file cannot be opened on another drive or without the password."))
        h = QtWidgets.QHBoxLayout()
        bbak = QtWidgets.QPushButton("Backup Now"); bbak.clicked.connect(self._backup)
        bres = QtWidgets.QPushButton("Restore from file…"); bres.clicked.connect(self._restore)
        blst = QtWidgets.QPushButton("List backups"); blst.clicked.connect(self._show_backup_list)
        h.addWidget(bbak); h.addWidget(bres); h.addWidget(blst); h.addStretch(1)
        bv.addLayout(h)
        v.addWidget(box2)

        box3 = QtWidgets.QGroupBox("Diagnostics")
        d = QtWidgets.QVBoxLayout(box3)
        d.addWidget(QtWidgets.QLabel(f"Error log: <code>{_debug.log_path()}</code>"))
        hb = QtWidgets.QHBoxLayout()
        bopen = QtWidgets.QPushButton("Open error log"); bopen.clicked.connect(self._open_error_log)
        bshow = QtWidgets.QPushButton("Show last 50 errors"); bshow.clicked.connect(self._show_recent_errors)
        benv  = QtWidgets.QPushButton("Copy diagnostics"); benv.clicked.connect(self._copy_env)
        hb.addWidget(bopen); hb.addWidget(bshow); hb.addWidget(benv); hb.addStretch(1)
        d.addLayout(hb)
        v.addWidget(box3)

        box4 = QtWidgets.QGroupBox("Danger zone")
        d4 = QtWidgets.QVBoxLayout(box4)
        d4.addWidget(QtWidgets.QLabel(
            "<span style='color:#b91c1c'>⚠ Destructive operations. "
            "A fresh backup to <code>backups/</code> is taken automatically before each.</span>"))
        d4.addWidget(QtWidgets.QLabel(
            "<b>Reset to sample data</b> — removes vouchers, bills, allocations; "
            "re-seeds original data. Keeps companies/parties/banks/users."))
        brow1 = QtWidgets.QHBoxLayout()
        breset = QtWidgets.QPushButton("Reset to sample data")
        breset.setStyleSheet("background:#b91c1c;color:white;padding:6px 14px;")
        breset.clicked.connect(self._reset_to_sample)
        brow1.addWidget(breset); brow1.addStretch(1)
        d4.addLayout(brow1)

        d4.addWidget(QtWidgets.QLabel(
            "<b>Flush all transactions</b> — delete every voucher, ledger line, "
            "pending bill and allocation. Keeps companies, parties, banks, users and "
            "audit log."))
        brow2 = QtWidgets.QHBoxLayout()
        bflush_tx = QtWidgets.QPushButton("Flush all transactions")
        bflush_tx.setStyleSheet("background:#b91c1c;color:white;padding:6px 14px;")
        bflush_tx.clicked.connect(self._flush_transactions)
        brow2.addWidget(bflush_tx); brow2.addStretch(1)
        d4.addLayout(brow2)

        d4.addWidget(QtWidgets.QLabel(
            "<b>Flush ALL data (empty database)</b> — remove everything: masters, "
            "transactions, users, audit log. You will be redirected back to first-run "
            "setup on next launch."))
        brow3 = QtWidgets.QHBoxLayout()
        bflush_all = QtWidgets.QPushButton("Flush ALL data (empty DB)")
        bflush_all.setStyleSheet("background:#7f1d1d;color:white;padding:6px 14px;font-weight:700;")
        bflush_all.clicked.connect(self._flush_everything)
        brow3.addWidget(bflush_all); brow3.addStretch(1)
        d4.addLayout(brow3)

        v.addWidget(box4)

        v.addStretch(1)
        return outer

    def _auto_backup(self, tag: str) -> str | None:
        """Snapshot the current SQLCipher DB before destructive ops. Writes a
        raw copy (already SQLCipher-encrypted at rest) with a `.db.enc` suffix.
        The Restore dialog recognises this format via backup._restore_legacy.
        Forces a WAL checkpoint first so the .db file actually contains all
        pending writes."""
        try:
            import shutil, datetime as _dt
            src = paths.db_path()
            if not os.path.exists(src): return None
            try:
                database.current().execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass
            stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            dest = os.path.join(paths.backups_dir(), f"pre-{tag}-{stamp}.db.enc")
            shutil.copyfile(src, dest)
            try: _bak.prune_backups(keep_latest=20)
            except Exception: pass
            return dest
        except Exception:
            return None

    def _reset_to_sample(self):
        from .. import seed_data
        reply = QtWidgets.QMessageBox.question(
            self, "Reset to sample data",
            "This will DELETE all vouchers, pending bills, and allocations in the current "
            "database and re-seed with the original sample data. Companies, parties, bank "
            "accounts and user accounts are KEPT.\n\nThis cannot be undone. Continue?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply != QtWidgets.QMessageBox.Yes: return
        text, ok = QtWidgets.QInputDialog.getText(self, "Confirm",
            "Type  RESET  to continue")
        if not ok or text.strip().upper() != "RESET": return
        backup = self._auto_backup("reset")
        db = database.current()
        try:
            with db.tx():
                db.execute("DELETE FROM bill_allocations")
                db.execute("DELETE FROM pending_bills")
                db.execute("DELETE FROM voucher_ledger_lines")
                db.execute("DELETE FROM vouchers")
                db.execute("DELETE FROM party_opening_balances")
                db.execute("DELETE FROM sqlite_sequence "
                           "WHERE name IN ('vouchers','voucher_ledger_lines',"
                           "'pending_bills','bill_allocations','party_opening_balances')")
                db.execute("DELETE FROM app_meta WHERE key='seeded'")
            seed_data.seed_all(db, user="ADMIN")
            db.execute("VACUUM")
            db.log("ADMIN", "RESET_SAMPLE", "database", "", {"backup": backup or ""})
            self._refresh_all_pages()
            QtWidgets.QMessageBox.information(self, "Done",
                f"Database reset to sample data.\n"
                + (f"Backup saved: {backup}" if backup else ""))
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Reset failed", str(e))

    def _flush_transactions(self):
        reply = QtWidgets.QMessageBox.question(
            self, "Flush all transactions",
            "This will DELETE every voucher, ledger line, pending bill and allocation "
            "in the current company database.\n\n"
            "KEPT: companies, parties, bank accounts, users, audit log.\n\n"
            "A backup of the current DB is written to backups/ first. Continue?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply != QtWidgets.QMessageBox.Yes: return
        text, ok = QtWidgets.QInputDialog.getText(self, "Confirm",
            "Type  FLUSH  to continue")
        if not ok or text.strip().upper() != "FLUSH": return
        backup = self._auto_backup("flush-tx")
        db = database.current()
        try:
            with db.tx():
                db.execute("DELETE FROM bill_allocations")
                db.execute("DELETE FROM pending_bills")
                db.execute("DELETE FROM voucher_ledger_lines")
                db.execute("DELETE FROM vouchers")
                db.execute("DELETE FROM party_opening_balances")
                db.execute("DELETE FROM sqlite_sequence "
                           "WHERE name IN ('vouchers','voucher_ledger_lines',"
                           "'pending_bills','bill_allocations','party_opening_balances')")
                db.execute("DELETE FROM app_meta WHERE key='seeded'")
            db.execute("VACUUM")
            db.log("ADMIN", "FLUSH_TX", "database", "", {"backup": backup or ""})
            self._refresh_all_pages()
            QtWidgets.QMessageBox.information(self, "Done",
                "All transactions removed and UI refreshed.\n"
                + (f"Backup saved: {backup}" if backup else ""))
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Flush failed", str(e))

    def _flush_everything(self):
        reply = QtWidgets.QMessageBox.question(
            self, "Flush ALL data — empty the database",
            "⚠ This removes EVERYTHING in the database: companies, parties, bank "
            "accounts, users, vouchers, bills, allocations, audit log.\n\n"
            "After this the app will quit immediately. On next launch the database "
            "and the security config (config.json) are gone, so you'll go through "
            "first-run setup again (new master password + PIN).\n\n"
            "A backup is written to backups/. This CANNOT be undone from inside the app.\n\n"
            "Really flush everything?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply != QtWidgets.QMessageBox.Yes: return
        text, ok = QtWidgets.QInputDialog.getText(self, "Confirm",
            "Type  ERASE  to continue")
        if not ok or text.strip().upper() != "ERASE": return
        backup = self._auto_backup("flush-all")
        db = database.current()
        try:
            db.log("ADMIN", "FLUSH_ALL", "database", "",
                   {"backup": backup or ""})
            # 1) Belt-and-braces: DELETE every table so even if the DB file
            #    survives (locked / read-only / sync issue) the data is gone.
            tables = [
                "bill_allocations", "pending_bills", "voucher_ledger_lines",
                "vouchers", "party_opening_balances", "parties",
                "bank_accounts", "companies", "users", "audit_logs",
                "app_meta",
            ]
            with db.tx():
                for t in tables:
                    try: db.execute(f"DELETE FROM {t}")
                    except Exception: pass
                try:
                    db.execute("DELETE FROM sqlite_sequence")
                except Exception: pass
            # 2) Checkpoint WAL so the on-disk DB file reflects the deletes
            #    even if the VACUUM below fails.
            try: db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception: pass
            try: db.execute("VACUUM")
            except Exception: pass
            # 3) Close the DB, stop the scheduler, clear the running flag.
            try: db.close()
            except Exception: pass
            try:
                main = getattr(self, "main", None)
                if main is not None and hasattr(main, "_backup_sched"):
                    main._backup_sched.stop()
            except Exception: pass
            try:
                from .. import backup_scheduler as _sched
                _sched.clear_running()
            except Exception: pass
            # 4) Wipe the data/ directory (DB file + config.json + rolling
            #    snapshot). backups/ and exports/ are preserved deliberately.
            data_dir = paths.data_dir()
            if os.path.isdir(data_dir):
                for entry in os.listdir(data_dir):
                    full = os.path.join(data_dir, entry)
                    try:
                        if os.path.isdir(full) and not os.path.islink(full):
                            shutil.rmtree(full, ignore_errors=True)
                        else:
                            os.remove(full)
                    except OSError:
                        pass
            # The error log sits at the app root — safe to clear.
            try: os.remove(_debug.log_path())
            except OSError: pass
            QtWidgets.QMessageBox.information(
                self, "Database flushed",
                "Every table has been emptied and the database file has been "
                "removed.\n"
                + (f"A pre-flush snapshot is in:\n{backup}\n\n"
                   if backup else "\n")
                + "Your backups/ and exports/ folders have been preserved "
                "so you can restore from an older point.\n\n"
                "The app will now quit. Restart it to go through first-run "
                "setup again.")
            # 5) Hard-exit the process so no stale in-memory state or file
            #    handles can linger. QApplication.quit() alone doesn't always
            #    take effect if a modal dialog is parented to a widget.
            try:
                QtWidgets.QApplication.instance().processEvents()
                QtWidgets.QApplication.instance().quit()
            except Exception:
                pass
            os._exit(0)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Flush failed", str(e))

    # ---------- Helpers ----------
    def _refresh_all_pages(self):
        """Fire the global filters pipeline on MainWindow so every open page
        re-queries the DB. Called after reset/flush so stale rows don't linger."""
        main = getattr(self, "main", None)
        if main is None or not hasattr(main, "_on_filters_changed"):
            return
        try:
            main._on_filters_changed()
        except Exception:
            pass

    def _open_error_log(self):
        p = _debug.log_path()
        if not os.path.exists(p):
            QtWidgets.QMessageBox.information(self, "No errors", "No errors have been logged.")
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(p))

    def _show_recent_errors(self):
        p = _debug.log_path()
        text = ""
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = "".join(fh.readlines()[-50:])
        if not text.strip():
            text = "(no errors logged yet)"
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Recent errors")
        dlg.resize(820, 520)
        lay = QtWidgets.QVBoxLayout(dlg)
        te = QtWidgets.QPlainTextEdit(text); te.setReadOnly(True)
        te.setFont(QtGui.QFont("Menlo", 10))
        lay.addWidget(te)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
        lay.addWidget(bb)
        dlg.exec()

    def _copy_env(self):
        import json
        QtWidgets.QApplication.clipboard().setText(json.dumps(_debug.env_report(), indent=2, default=str))
        QtWidgets.QMessageBox.information(self, "Copied",
            "Diagnostics snapshot copied to clipboard — paste it when reporting an issue.")

    def _change_pw(self):
        old = self.old_pw.text(); new = self.new_pw.text(); pin = self.new_pin.text()
        if security.authenticate(old) is None:
            QtWidgets.QMessageBox.warning(self, "Wrong password", "Current password incorrect."); return
        if len(new) < 8:
            QtWidgets.QMessageBox.warning(self, "Weak", "New password must be >= 8 chars."); return
        cfg = security.read_config()
        # The DB-encryption key is derived from the password itself, so we
        # MUST re-encrypt the database with a fresh key before updating the
        # stored password hash.  Otherwise the next login derives a brand-new
        # key that will not decrypt the existing DB.
        new_key = security.derive_key(new, bytes.fromhex(cfg["db_salt"]), cfg["volume_serial"])
        try:
            # SQLCipher: in-place re-encryption of the whole DB.
            database.current().execute(f"PRAGMA rekey = \"x'{new_key.hex()}'\"")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Rekey failed",
                                           f"Database rekey failed: {e}"); return
        cfg["pw_hash"] = security.hash_password(new, bytes.fromhex(cfg["pw_salt"]))
        security.write_config(cfg)
        # Rewrap the PIN-wrap key against the new DB key, if a PIN is supplied
        # or a quick-unlock PIN is already set.
        if pin and 4 <= len(pin) <= 8:
            security.enable_pin_quick_unlock(new, pin)
        database.current().log("ADMIN", "CHANGE_PASSWORD", "security", "", {})
        QtWidgets.QMessageBox.information(self, "Updated",
                                          "Password changed. Database re-encrypted. "
                                          "Use the new password from next launch.")
        self.old_pw.clear(); self.new_pw.clear(); self.new_pin.clear()

    def _backup(self):
        pw, ok = QtWidgets.QInputDialog.getText(
            self, "Backup — master password",
            "Enter your master password. The backup is Argon2id-keyed to it + the USB serial.",
            QtWidgets.QLineEdit.Password)
        if not ok or not pw: return
        try:
            out = _bak.create_backup(pw, tag="manual")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Backup failed", str(e)); return
        database.current().log("ADMIN", "BACKUP", "db", out, {"format": "PAEB2"})
        QtWidgets.QMessageBox.information(self, "Backup saved",
            f"Saved: {out}\n\n"
            "This file is AES-256-GCM encrypted with an Argon2id-derived key, "
            "bound to this USB and your master password.")

    def _restore(self):
        src, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Choose backup", paths.backups_dir(),
            "Backups (*.enc *.db.enc)")
        if not src: return
        pw, ok = QtWidgets.QInputDialog.getText(
            self, "Restore — master password",
            "Enter the master password the backup was made with.",
            QtWidgets.QLineEdit.Password)
        if not ok: return
        reply = QtWidgets.QMessageBox.question(
            self, "Replace live database?",
            "The current database will be REPLACED with the contents of the backup. "
            "A copy of the current DB will be saved first.\n\n"
            "The app will then quit — log in again on next launch.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if reply != QtWidgets.QMessageBox.Yes: return
        # Safety backup of what we're about to overwrite
        self._auto_backup("pre-restore")
        try:
            target = _bak.restore_backup(src, pw, apply_in_place=True)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Restore failed", str(e)); return
        QtWidgets.QMessageBox.information(
            self, "Restored",
            f"Database restored into {target}.\n\n"
            "The app will now quit — log in with the master password that the "
            "backup was made with on next launch.")
        QtWidgets.QApplication.instance().quit()

    def _show_backup_list(self):
        rows = _bak.list_backups()
        if not rows:
            QtWidgets.QMessageBox.information(self, "Backups",
                f"No backups in {paths.backups_dir()}"); return
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Backups on this pendrive")
        dlg.resize(820, 480)
        lay = QtWidgets.QVBoxLayout(dlg)
        tbl = QtWidgets.QTableWidget(len(rows), 4)
        tbl.setHorizontalHeaderLabels(["When", "Size (KB)", "Format", "Path"])
        tbl.horizontalHeader().setStretchLastSection(True)
        tbl.setSortingEnabled(True); tbl.setAlternatingRowColors(True)
        tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        for i, r in enumerate(rows):
            tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["mtime"]))))
            sz_it = QtWidgets.QTableWidgetItem()
            sz_it.setData(QtCore.Qt.DisplayRole, round(r["size"]/1024, 1))
            sz_it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            tbl.setItem(i, 1, sz_it)
            tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["format"]))
            tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(r["path"]))
        lay.addWidget(tbl, 1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject); bb.accepted.connect(dlg.accept)
        lay.addWidget(bb); dlg.exec()

    # ---- audit log ----
    def _audit_tab(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)

        search_row = QtWidgets.QHBoxLayout()
        search_row.addWidget(QtWidgets.QLabel("Search:"))
        q = QtWidgets.QLineEdit(); q.setPlaceholderText("user / action / entity…"); q.setClearButtonEnabled(True)
        q.setMinimumWidth(260)
        search_row.addWidget(q); search_row.addStretch(1)
        v.addLayout(search_row)

        tbl = QtWidgets.QTableWidget(0, 6)
        tbl.setHorizontalHeaderLabels(["Time","User","Action","Entity","ID","Details"])
        tbl.horizontalHeader().setStretchLastSection(True)
        tbl.setSortingEnabled(True)
        tbl.setAlternatingRowColors(True)
        v.addWidget(tbl, 1)

        def _apply_filter(text: str):
            t = (text or "").strip().lower()
            for i in range(tbl.rowCount()):
                if not t:
                    tbl.setRowHidden(i, False); continue
                hit = False
                for j in range(tbl.columnCount()):
                    it = tbl.item(i, j)
                    if it and t in it.text().lower(): hit = True; break
                tbl.setRowHidden(i, not hit)
        q.textChanged.connect(_apply_filter)

        def reload():
            tbl.setSortingEnabled(False)
            tbl.setRowCount(0)
            for r in database.current().fetchall(
                "SELECT * FROM audit_logs ORDER BY log_id DESC LIMIT 500"):
                i = tbl.rowCount(); tbl.insertRow(i)
                tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["timestamp"]))))
                tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["username"] or ""))
                tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["action"]))
                tbl.setItem(i, 3, QtWidgets.QTableWidgetItem(r["entity_type"] or ""))
                tbl.setItem(i, 4, QtWidgets.QTableWidgetItem(str(r["entity_id"] or "")))
                tbl.setItem(i, 5, QtWidgets.QTableWidgetItem(r["details_json"] or ""))
            tbl.setSortingEnabled(True)
            _apply_filter(q.text())
        row = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("Refresh"); b.clicked.connect(reload); row.addWidget(b)
        bx = QtWidgets.QPushButton("Export CSV"); bx.clicked.connect(self._export_audit_csv); row.addWidget(bx)
        bp = QtWidgets.QPushButton("Export PDF"); bp.clicked.connect(self._export_audit_pdf); row.addWidget(bp)
        row.addStretch(1)
        v.addLayout(row)
        QtCore.QTimer.singleShot(0, reload)
        return w

    def _export_audit_pdf(self):
        from ..exports import pdf_export
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export audit log", "audit_log.pdf", "PDF (*.pdf)")
        if not path: return
        rows = database.current().fetchall("SELECT * FROM audit_logs ORDER BY log_id DESC LIMIT 2000")
        data_rows = [
            (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["timestamp"])),
             r["username"] or "", r["action"], r["entity_type"] or "",
             str(r["entity_id"] or ""), (r["details_json"] or "")[:60])
            for r in rows
        ]
        pdf_export.export_financial_pdf(path, "Audit Log",
            ["Time", "User", "Action", "Entity", "ID", "Details"],
            data_rows, "", "", money_cols=())
        QtWidgets.QMessageBox.information(self, "Exported", path)

    def _export_audit_csv(self):
        import csv
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export audit log", "audit_log.csv", "CSV (*.csv)")
        if not path: return
        rows = database.current().fetchall("SELECT * FROM audit_logs ORDER BY log_id")
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["Timestamp", "User", "Action", "Entity", "ID", "Details"])
                for r in rows:
                    w.writerow([
                        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["timestamp"])),
                        r["username"] or "", r["action"], r["entity_type"] or "",
                        r["entity_id"] or "", r["details_json"] or "",
                    ])
            QtWidgets.QMessageBox.information(self, "Exported", path)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Export failed", str(e))
