"""Main window: branded dark sidebar with sectioned nav, top toolbar with
scope/date filters and a global search, toast stack, idle auto-lock."""
from __future__ import annotations
import os
from datetime import date, datetime
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database, security, session, usb_watch, backup_scheduler, backup as _backup
from .dashboard import DashboardPage
from .at_a_glance import AtAGlancePage
from .cashbook import CashBookPage
from .sales_receipts import SalesReceiptsPage
from .journal import JournalPage
from .ledger import LedgerPage
from .debtors import DebtorsPage
from .reports import ReportsPage
from .masters import MastersPage
from .vouchers_browser import VouchersBrowserPage
from .theme import TOKENS, BUS as THEME_BUS, soft
from .toast import ToastStack


# Sidebar nav structure: (section-caption, [(icon, label, page_index)])
NAV_SECTIONS = [
    ("MAIN", [
        ("⚡", "At a Glance",    8),
        ("📊", "Dashboard",      0),
    ]),
    ("DAY-TO-DAY ENTRIES", [
        ("💰", "Cash Book",       1),
        ("🧾", "Sales / Receipts",2),
        ("📝", "Journal / CN·DN", 3),
    ]),
    ("REPORTS & VIEWS", [
        ("📘", "Ledger",          4),
        ("📑", "Sundry Debtors",  5),
        ("🧾", "Vouchers",        9),
        ("📤", "Reports & Exports",6),
    ]),
    ("ADMIN", [
        ("⚙",  "Masters & Settings", 7),
    ]),
]


class IdleFilter(QtCore.QObject):
    def __init__(self, on_activity):
        super().__init__(); self.on_activity = on_activity
    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.MouseMove, QtCore.QEvent.KeyPress,
                         QtCore.QEvent.MouseButtonPress, QtCore.QEvent.Wheel):
            self.on_activity()
        return False


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Portable Accounting")
        self.resize(1480, 900)

        self._build_top_bar()
        self._build_sidebar()
        self._build_pages()
        self.toasts = ToastStack(self)
        self._wire_idle_lock()
        self._wire_usb_watchdog()
        # Dirty-shutdown check MUST happen BEFORE the scheduler writes the
        # new "running" flag — otherwise every launch sees its own flag and
        # falsely reports a crashed previous session.
        self._check_dirty_shutdown()
        self._wire_backup_scheduler()

        self.statusBar().showMessage("Secure session · AES-256 encrypted database")

    # ---------- Top toolbar ----------
    def _build_top_bar(self):
        bar = QtWidgets.QToolBar("Filters", self)
        bar.setMovable(False)
        self.addToolBar(bar)

        # Global search (party / voucher)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("🔍  Search party or voucher no.…")
        self.search.setMinimumWidth(280)
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search)
        bar.addSeparator()

        bar.addWidget(QtWidgets.QLabel(" Scope "))
        self.company_combo = QtWidgets.QComboBox(); self.company_combo.setMinimumWidth(200)
        self._load_companies()
        bar.addWidget(self.company_combo)

        bar.addWidget(QtWidgets.QLabel("  Period "))
        self.period_combo = QtWidgets.QComboBox()
        self.period_combo.addItems([
            "Today", "This Week", "This Month",
            "Current FY (01-Apr-26 → 31-Mar-27)", "Custom",
        ])
        self.period_combo.setCurrentIndex(3)
        self.period_combo.currentIndexChanged.connect(self._period_changed)
        bar.addWidget(self.period_combo)

        self.date_from = QtWidgets.QDateEdit(QtCore.QDate(2026, 4, 1))
        self.date_from.setCalendarPopup(True); self.date_from.setDisplayFormat("dd-MMM-yy")
        self.date_to = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.date_to.setCalendarPopup(True); self.date_to.setDisplayFormat("dd-MMM-yy")
        bar.addWidget(QtWidgets.QLabel("  From ")); bar.addWidget(self.date_from)
        bar.addWidget(QtWidgets.QLabel(" To "));    bar.addWidget(self.date_to)

        apply_btn = QtWidgets.QPushButton("Apply"); apply_btn.setProperty("primary", True)
        apply_btn.clicked.connect(self._on_filters_changed)
        bar.addWidget(apply_btn)

        # Live filter triggers: changes propagate without pressing Apply.
        self.search.returnPressed.connect(self._on_filters_changed)
        self.search.textChanged.connect(self._schedule_filter_apply)
        self.company_combo.currentIndexChanged.connect(self._on_filters_changed)
        self.date_from.dateChanged.connect(self._schedule_filter_apply)
        self.date_to.dateChanged.connect(self._schedule_filter_apply)

        spacer = QtWidgets.QWidget(); spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        bar.addWidget(spacer)

        # Prominent red Lock Now button — the very first item on the right of
        # the top bar so it's always within reach. (Theme-agnostic red; the
        # border uses the active theme's danger token so it reads well on both
        # backdrops.)
        lock_btn = QtWidgets.QPushButton("🔒  LOCK NOW")
        lock_btn.setToolTip("Lock the session immediately (Ctrl+L)")
        lock_btn.setShortcut("Ctrl+L")
        lock_btn.setMinimumHeight(38)
        def _apply_lock():
            lock_btn.setStyleSheet(
                f"QPushButton {{ background: {TOKENS['danger']}; color: #ffffff; font-weight: 800; "
                f"               font-size: 11pt; padding: 6px 20px; border: 1px solid {TOKENS['danger']}; "
                f"               border-radius: 8px; }}"
                f"QPushButton:hover {{ background: {soft(TOKENS['danger'], 0.85)}; }}")
        _apply_lock()
        THEME_BUS.changed.connect(_apply_lock)
        lock_btn.clicked.connect(self._lock_now)
        bar.addWidget(lock_btn)

        bar.addSeparator()

        new_btn = QtWidgets.QPushButton("＋  New Entry"); new_btn.setProperty("primary", True)
        new_btn.setShortcut("Ctrl+N")
        new_btn.clicked.connect(self._open_new_entry)
        bar.addWidget(new_btn)

        # Theme toggle (sun / moon) — persists to ui_state and swaps on the fly.
        from .. import ui_state
        self._theme_btn = QtWidgets.QPushButton()
        self._theme_btn.setToolTip("Toggle light / dark theme")
        self._refresh_theme_btn()
        self._theme_btn.clicked.connect(self._toggle_theme)
        bar.addWidget(self._theme_btn)

        self.user_btn = QtWidgets.QPushButton(f"👤  {session.user()}")
        self.user_btn.setToolTip("Switch user (operators sign in with their PIN)")
        self.user_btn.clicked.connect(self._switch_user)
        bar.addWidget(self.user_btn)

        # Debounce timer for text/date changes so each keystroke doesn't
        # re-run every page refresh.
        self._filter_debounce = QtCore.QTimer(self)
        self._filter_debounce.setSingleShot(True)
        self._filter_debounce.setInterval(400)
        self._filter_debounce.timeout.connect(self._on_filters_changed)

    def _schedule_filter_apply(self, *_):
        if hasattr(self, "_filter_debounce"):
            self._filter_debounce.start()

    def _refresh_theme_btn(self):
        from . import theme
        self._theme_btn.setText("🌙  Dark" if theme.current_mode() == "light" else "☀  Light")

    def _toggle_theme(self):
        from . import theme
        from .. import ui_state
        new_mode = "dark" if theme.current_mode() == "light" else "light"
        theme.set_mode(new_mode)
        ui_state.set_theme(new_mode)
        self._refresh_theme_btn()
        self.toasts.show(f"{new_mode.title()} theme applied", "success", ms=1600)

    def _open_new_entry(self):
        from .new_entry_dialog import NewEntryDialog
        dlg = NewEntryDialog(self, initial_type="MONEY_IN",
                             preselected_company=self.company_combo.currentData())
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self.toasts.show("Entry saved", "success")
            self._on_filters_changed()

    def _period_changed(self, idx):
        today = QtCore.QDate.currentDate()
        if idx == 0:
            self.date_from.setDate(today); self.date_to.setDate(today)
        elif idx == 1:
            start = today.addDays(-today.dayOfWeek() + 1)
            self.date_from.setDate(start); self.date_to.setDate(today)
        elif idx == 2:
            self.date_from.setDate(QtCore.QDate(today.year(), today.month(), 1))
            self.date_to.setDate(today)
        elif idx == 3:
            self.date_from.setDate(QtCore.QDate(2026, 4, 1))
            self.date_to.setDate(QtCore.QDate(2027, 3, 31))

    def _load_companies(self):
        self.company_combo.clear()
        self.company_combo.addItem("— All companies —", None)
        try:
            for r in database.current().fetchall(
                "SELECT company_id, short_code, legal_name FROM companies "
                "WHERE is_active=1 ORDER BY company_id"):
                self.company_combo.addItem(f"{r['short_code']}  ·  {r['legal_name']}", r["company_id"])
        except Exception:
            pass

    # ---------- Sidebar ----------
    def _build_sidebar(self):
        self.sidebar_host = QtWidgets.QFrame()
        self.sidebar_host.setFixedWidth(240)
        def _apply_sb():
            self.sidebar_host.setStyleSheet(f"QFrame {{ background: {TOKENS['sidebar_bg']}; }}")
        _apply_sb(); THEME_BUS.changed.connect(_apply_sb)
        v = QtWidgets.QVBoxLayout(self.sidebar_host); v.setContentsMargins(0, 8, 0, 8); v.setSpacing(0)

        brand = QtWidgets.QLabel("  📒  Portable Accounts"); brand.setObjectName("sidebarBrand")
        v.addWidget(brand)

        self.sidebar = QtWidgets.QListWidget(); self.sidebar.setObjectName("sidebar")
        self.sidebar.setFrameShape(QtWidgets.QFrame.NoFrame)
        v.addWidget(self.sidebar, 1)

        page_idx_map = []
        is_admin = session.is_admin()
        for section, items in NAV_SECTIONS:
            # Skip ADMIN section entirely for non-admins
            if section == "ADMIN" and not is_admin:
                continue
            cap = QtWidgets.QListWidgetItem(section); cap.setFlags(QtCore.Qt.NoItemFlags)
            cap.setSizeHint(QtCore.QSize(220, 26))
            font = QtGui.QFont(); font.setPointSize(7); font.setBold(True); font.setLetterSpacing(QtGui.QFont.PercentageSpacing, 140)
            cap.setFont(font)
            cap.setForeground(QtGui.QBrush(QtGui.QColor(TOKENS["sidebar_label"])))
            cap.setText("  " + section)
            self.sidebar.addItem(cap)
            for icon, label, idx in items:
                it = QtWidgets.QListWidgetItem(f"  {icon}   {label}")
                it.setSizeHint(QtCore.QSize(220, 42))
                it.setData(QtCore.Qt.UserRole, idx)
                self.sidebar.addItem(it)
                page_idx_map.append((self.sidebar.count() - 1, idx))

        self._nav_map = dict(page_idx_map)
        self.sidebar.currentRowChanged.connect(self._on_nav)

        foot = QtWidgets.QLabel("  v1.0  ·  AES-256 encrypted")
        def _apply_foot():
            foot.setStyleSheet(f"color: {TOKENS['sidebar_label']}; "
                               f"background: {TOKENS['sidebar_bg']}; padding: 10px 20px; font-size: 8pt;")
        _apply_foot(); THEME_BUS.changed.connect(_apply_foot)
        v.addWidget(foot)
        # Note: default row is selected in _build_pages(), AFTER self.stack
        # exists — otherwise the sidebar's selection signal fires before the
        # QStackedWidget is created.

    def _on_nav(self, row):
        if not hasattr(self, "stack"):
            return
        if row in self._nav_map:
            self.stack.setCurrentIndex(self._nav_map[row])

    # ---------- Pages ----------
    def _build_pages(self):
        self.stack = QtWidgets.QStackedWidget()
        self.dashboard = DashboardPage(self)
        self.cashbook  = CashBookPage(self)
        self.sales     = SalesReceiptsPage(self)
        self.journal   = JournalPage(self)
        self.ledger    = LedgerPage(self)
        self.debtors   = DebtorsPage(self)
        self.reports   = ReportsPage(self)
        self.masters   = MastersPage(self)
        self.vouchers  = VouchersBrowserPage(self)
        self.at_a_glance = AtAGlancePage(self)
        # Order must match NAV_SECTIONS page-index values:
        # 0=Dashboard 1=Cash 2=Sales 3=Journal 4=Ledger 5=Debtors
        # 6=Reports 7=Masters 8=AtAGlance 9=Vouchers
        for p in (self.dashboard, self.cashbook, self.sales, self.journal,
                  self.ledger, self.debtors, self.reports, self.masters,
                  self.at_a_glance, self.vouchers):
            self.stack.addWidget(p)

        central = QtWidgets.QWidget(); central.setObjectName("centralHost")
        h = QtWidgets.QHBoxLayout(central); h.setContentsMargins(0,0,0,0); h.setSpacing(0)
        h.addWidget(self.sidebar_host); h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        # Open on At a Glance so the user lands on the daily Cash Sheet.
        for row, idx in self._nav_map.items():
            if idx == 8:
                self.sidebar.setCurrentRow(row); break

    # ---------- Filter plumbing ----------
    def current_filters(self) -> dict:
        from_q = self.date_from.date().toPython()
        to_q = self.date_to.date().toPython()
        cid = self.company_combo.currentData()
        return {
            "company_id": cid,
            "from_date": from_q.strftime("%Y-%m-%d"),
            "to_date":   to_q.strftime("%Y-%m-%d"),
            "search":    self.search.text().strip(),
        }

    def _on_filters_changed(self):
        f = self.current_filters()
        for p in (self.dashboard, self.cashbook, self.sales, self.journal,
                  self.ledger, self.debtors, self.reports, self.vouchers):
            if hasattr(p, "refresh"):
                try:
                    p.refresh(f)
                except Exception as e:
                    self.toasts.show(f"{p.__class__.__name__} refresh failed: {e}", "error")
                    continue
        self.toasts.show("Filters applied", "success", ms=1600)

    # ---------- Idle lock ----------
    def _wire_idle_lock(self):
        cfg = security.read_config()
        mins = int(cfg.get("idle_minutes") or 10)
        self._idle_ms = mins * 60 * 1000
        self._idle_timer = QtCore.QTimer(self); self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._lock_now)
        self._idle_timer.start(self._idle_ms)
        f = IdleFilter(self._reset_idle)
        QtWidgets.QApplication.instance().installEventFilter(f)
        self._idle_filter = f

    def _reset_idle(self):
        if hasattr(self, "_idle_timer"):
            self._idle_timer.start(self._idle_ms)

    # ---------- Auto-backup scheduler ----------
    def _wire_backup_scheduler(self):
        self._backup_sched = backup_scheduler.BackupScheduler(self)
        self._backup_sched.snapshot_written.connect(
            lambda p: self.toasts.show(
                f"Snapshot saved: {os.path.basename(p)}", "info", ms=1500))
        self._backup_sched.snapshot_failed.connect(
            lambda e: self.toasts.show(f"Snapshot failed: {e}", "error", ms=3000))
        self._backup_sched.start()
        backup_scheduler.mark_running()

    def _check_dirty_shutdown(self):
        """If the previous session didn't shut down cleanly, offer to roll back
        to the most recent rolling snapshot. Called BEFORE mark_running() so
        the flag reflects the previous session only. Explicitly clears the
        flag either way so the prompt can't repeat."""
        if not backup_scheduler.was_dirty():
            return
        latest = backup_scheduler.latest_rolling_snapshot()
        hint = (f"\n\nThe most recent 5-minute snapshot is:\n{latest}\n"
                "Restore it from Masters → Backups if you want to roll back.") if latest else ""
        QtWidgets.QMessageBox.warning(
            self, "Previous session ended unexpectedly",
            "Looks like the last session didn't shut down cleanly "
            "(the drive may have been pulled, or the PC crashed)." + hint)
        backup_scheduler.clear_running()

    def closeEvent(self, event):
        """Alt+F4 / window-close exits unconditionally. Offers a quick
        backup first (Yes / No — no Cancel) so the user can't accidentally
        get stuck in the dialog; either way the app exits and the
        dirty-shutdown flag is cleared."""
        reply = QtWidgets.QMessageBox.question(
            self, "Back up before closing?",
            "Save a snapshot of today's data before you close?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.Yes)
        if reply == QtWidgets.QMessageBox.Yes:
            try:
                path = _backup.logout_snapshot()
                self.toasts.show(f"Saved {os.path.basename(path)}", "success", ms=1200)
            except Exception as e:
                # Never block the exit on a snapshot failure.
                print(f"[closeEvent] snapshot failed: {e}")
        try: self._backup_sched.stop()
        except Exception: pass
        try: backup_scheduler.clear_running()
        except Exception: pass
        super().closeEvent(event)
        QtWidgets.QApplication.quit()

    # ---------- USB-unplug watchdog ----------
    def _wire_usb_watchdog(self):
        self._usb = usb_watch.USBWatcher(interval_ms=2000, parent=self)
        self._usb.drive_lost.connect(self._on_drive_lost)
        self._usb.start()

    def _on_drive_lost(self, reason: str):
        # Stop idle timer so it can't fire mid-shutdown
        if hasattr(self, "_idle_timer"):
            self._idle_timer.stop()
        try:
            db = database.current()
            if db is not None:
                db.close()
        except Exception:
            pass
        QtWidgets.QMessageBox.critical(
            self, "Drive removed",
            "The pendrive appears to have been removed.\n\n"
            f"{reason}\n\nThe application will close to protect your data.\n"
            "Please reconnect the drive and relaunch.")
        QtWidgets.QApplication.instance().quit()

    def _lock_now(self):
        from .login import LoginDialog
        if hasattr(self, "_idle_timer"):
            self._idle_timer.stop()
        self.hide()
        dlg = LoginDialog(self)
        if dlg.exec() == QtWidgets.QDialog.Accepted and dlg.result_key:
            db = database.current(); db.close()
            new_db = database.DB(dlg.result_key.hex()); new_db.open()
            database.set_current(new_db)
            # Re-apply whichever identity the user signed in as this time
            session.set_user(getattr(dlg, "login_username", "ADMIN"),
                             getattr(dlg, "login_role", "ADMIN"),
                             getattr(dlg, "login_user_id", None))
            self.user_btn.setText(f"👤  {session.user()}")
            self._rebuild_sidebar_for_role()
            self.show(); self._reset_idle()
            self.toasts.show(f"Unlocked as {session.user()}", "success", ms=1500)
        else:
            QtWidgets.QApplication.instance().quit()

    # ---------- Switch user (operator sign-in) ----------
    def _switch_user(self):
        db = database.current()
        users = db.fetchall("SELECT user_id, username, role, pin_hash FROM users WHERE is_active=1 ORDER BY username")
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Switch user")
        f = QtWidgets.QFormLayout(dlg)
        cb = QtWidgets.QComboBox()
        for u in users:
            cb.addItem(f"{u['username']}  ({u['role']})", u["user_id"])
        pin = QtWidgets.QLineEdit(); pin.setEchoMode(QtWidgets.QLineEdit.Password)
        pin.setMaxLength(8); pin.setPlaceholderText("User's PIN (ADMIN can use empty to re-select self)")
        f.addRow("User", cb)
        f.addRow("PIN",  pin)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
        if dlg.exec() != QtWidgets.QDialog.Accepted: return
        uid = cb.currentData()
        chosen = next((u for u in users if u["user_id"] == uid), None)
        if not chosen: return
        entered_pin = pin.text()
        if chosen["pin_hash"]:
            ok = security.verify_user_pin(entered_pin, chosen["pin_hash"])
            if not ok:
                QtWidgets.QMessageBox.warning(self, "Wrong PIN", "The PIN did not match."); return
        elif chosen["username"] != "ADMIN":
            QtWidgets.QMessageBox.warning(self, "No PIN set",
                "This user has no PIN set yet — ask an admin to set one in Masters → Users."); return
        session.set_user(chosen["username"], chosen["role"], chosen["user_id"])
        db.log(session.user(), "SWITCH_USER", "session", str(uid), {})
        self.user_btn.setText(f"👤  {session.user()}")
        self._rebuild_sidebar_for_role()
        self.toasts.show(f"Signed in as {session.user()}", "success", ms=1600)

    def _rebuild_sidebar_for_role(self):
        self.sidebar.clear()
        self._build_sidebar_items()
        for row, idx in self._nav_map.items():
            if idx == 0:
                self.sidebar.setCurrentRow(row); break

    def _build_sidebar_items(self):
        page_idx_map = []
        is_admin = session.is_admin()
        for section, items in NAV_SECTIONS:
            if section == "ADMIN" and not is_admin:
                continue
            cap = QtWidgets.QListWidgetItem(section); cap.setFlags(QtCore.Qt.NoItemFlags)
            cap.setSizeHint(QtCore.QSize(220, 26))
            font = QtGui.QFont(); font.setPointSize(7); font.setBold(True); font.setLetterSpacing(QtGui.QFont.PercentageSpacing, 140)
            cap.setFont(font)
            cap.setForeground(QtGui.QBrush(QtGui.QColor(TOKENS["sidebar_label"])))
            cap.setText("  " + section)
            self.sidebar.addItem(cap)
            for icon, label, idx in items:
                it = QtWidgets.QListWidgetItem(f"  {icon}   {label}")
                it.setSizeHint(QtCore.QSize(220, 42))
                it.setData(QtCore.Qt.UserRole, idx)
                self.sidebar.addItem(it)
                page_idx_map.append((self.sidebar.count() - 1, idx))
        self._nav_map = dict(page_idx_map)

    # Reposition toasts when window moves/resizes
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "toasts"):
            self.toasts._reposition()
    def moveEvent(self, ev):
        super().moveEvent(ev)
        if hasattr(self, "toasts"):
            self.toasts._reposition()
