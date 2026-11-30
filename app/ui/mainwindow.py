"""Main window: sidebar navigation, top filter bar, idle auto-lock."""
from __future__ import annotations
from datetime import date, datetime
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database, security
from .dashboard import DashboardPage
from .cashbook import CashBookPage
from .sales_receipts import SalesReceiptsPage
from .ledger import LedgerPage
from .debtors import DebtorsPage
from .reports import ReportsPage
from .masters import MastersPage
from .journal import JournalPage


class IdleFilter(QtCore.QObject):
    """Resets idle timer on any input event."""
    def __init__(self, on_activity):
        super().__init__()
        self.on_activity = on_activity

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.MouseMove, QtCore.QEvent.KeyPress,
                         QtCore.QEvent.MouseButtonPress, QtCore.QEvent.Wheel):
            self.on_activity()
        return False


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Portable Accounting")
        self.resize(1400, 860)

        self._build_top_bar()
        self._build_sidebar()
        self._build_pages()
        self._wire_idle_lock()

        self.statusBar().showMessage("Ready")

    # ---------- Top filter bar ----------
    def _build_top_bar(self):
        bar = QtWidgets.QToolBar("Filters", self)
        bar.setMovable(False)
        self.addToolBar(bar)

        bar.addWidget(QtWidgets.QLabel(" Scope: "))
        self.scope_combo = QtWidgets.QComboBox()
        self.scope_combo.addItems(["Combined (All)", "Single Company", "Multi-Company"])
        bar.addWidget(self.scope_combo)

        self.company_combo = QtWidgets.QComboBox()
        self._load_companies()
        bar.addWidget(self.company_combo)

        bar.addSeparator()
        bar.addWidget(QtWidgets.QLabel(" Period: "))
        self.period_combo = QtWidgets.QComboBox()
        self.period_combo.addItems([
            "Today", "Yesterday", "This Week", "This Month",
            "Current FY (01-Apr-26 to 31-Mar-27)", "As On Date", "Custom",
        ])
        self.period_combo.setCurrentIndex(4)
        bar.addWidget(self.period_combo)

        self.date_from = QtWidgets.QDateEdit(QtCore.QDate(2026, 4, 1))
        self.date_from.setCalendarPopup(True); self.date_from.setDisplayFormat("dd-MMM-yy")
        self.date_to = QtWidgets.QDateEdit(QtCore.QDate(2026, 11, 25))
        self.date_to.setCalendarPopup(True); self.date_to.setDisplayFormat("dd-MMM-yy")
        bar.addWidget(QtWidgets.QLabel(" From ")); bar.addWidget(self.date_from)
        bar.addWidget(QtWidgets.QLabel(" To "));   bar.addWidget(self.date_to)

        apply_btn = QtWidgets.QPushButton("Apply")
        apply_btn.clicked.connect(self._on_filters_changed)
        bar.addWidget(apply_btn)

        bar.addSeparator()
        lock_btn = QtWidgets.QPushButton("🔒 Lock Now")
        lock_btn.clicked.connect(self._lock_now)
        bar.addWidget(lock_btn)

    def _load_companies(self):
        self.company_combo.clear()
        self.company_combo.addItem("— All companies —", None)
        try:
            for r in database.current().fetchall(
                "SELECT company_id, short_code, legal_name FROM companies "
                "WHERE is_active=1 ORDER BY company_id"
            ):
                self.company_combo.addItem(f"{r['short_code']} — {r['legal_name']}", r["company_id"])
        except Exception:
            pass

    # ---------- Sidebar ----------
    def _build_sidebar(self):
        self.sidebar = QtWidgets.QListWidget()
        self.sidebar.setFixedWidth(210)
        for name, icon in [
            ("Dashboard", "📊"), ("Cash Book", "💰"), ("Sales / Receipts", "🧾"),
            ("Journal / CN·DN", "📝"),
            ("Ledger", "📘"), ("Sundry Debtors", "📑"), ("Reports & Exports", "📤"),
            ("Masters & Settings", "⚙"),
        ]:
            it = QtWidgets.QListWidgetItem(f"  {icon}  {name}")
            it.setSizeHint(QtCore.QSize(200, 40))
            self.sidebar.addItem(it)

    def _build_pages(self):
        self.stack = QtWidgets.QStackedWidget()
        self.dashboard = DashboardPage(self)
        self.cashbook = CashBookPage(self)
        self.sales = SalesReceiptsPage(self)
        self.journal = JournalPage(self)
        self.ledger = LedgerPage(self)
        self.debtors = DebtorsPage(self)
        self.reports = ReportsPage(self)
        self.masters = MastersPage(self)
        for p in (self.dashboard, self.cashbook, self.sales, self.journal,
                  self.ledger, self.debtors, self.reports, self.masters):
            self.stack.addWidget(p)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)

        central = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(central); h.setContentsMargins(0,0,0,0); h.setSpacing(0)
        h.addWidget(self.sidebar); h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

    # ---------- Filters propagation ----------
    def current_filters(self) -> dict:
        from_q = self.date_from.date().toPython()
        to_q = self.date_to.date().toPython()
        cid = self.company_combo.currentData()
        return {
            "company_id": cid,
            "from_date": from_q.strftime("%Y-%m-%d"),
            "to_date":   to_q.strftime("%Y-%m-%d"),
            "scope": self.scope_combo.currentText(),
        }

    def _on_filters_changed(self):
        f = self.current_filters()
        for p in (self.dashboard, self.cashbook, self.sales, self.journal,
                  self.ledger, self.debtors, self.reports):
            if hasattr(p, "refresh"):
                p.refresh(f)
        self.statusBar().showMessage("Filters applied", 2500)

    # ---------- Idle lock ----------
    def _wire_idle_lock(self):
        cfg = security.read_config()
        mins = int(cfg.get("idle_minutes") or 10)
        self._idle_ms = mins * 60 * 1000
        self._idle_timer = QtCore.QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._lock_now)
        self._idle_timer.start(self._idle_ms)
        f = IdleFilter(self._reset_idle)
        QtWidgets.QApplication.instance().installEventFilter(f)
        self._idle_filter = f

    def _reset_idle(self):
        if hasattr(self, "_idle_timer"):
            self._idle_timer.start(self._idle_ms)

    def _lock_now(self):
        from .login import LoginDialog
        # Stop the idle timer so it can't fire a second lock dialog on top of
        # this one while the user is typing the password.
        if hasattr(self, "_idle_timer"):
            self._idle_timer.stop()
        self.hide()
        dlg = LoginDialog(self)
        if dlg.exec() == QtWidgets.QDialog.Accepted and dlg.result_key:
            db = database.current()
            db.close()
            new_db = database.DB(dlg.result_key.hex())
            new_db.open()
            database.set_current(new_db)
            self.show()
            self._reset_idle()
        else:
            QtWidgets.QApplication.instance().quit()
