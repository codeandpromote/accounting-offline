"""Editable party combo with substring autocomplete and add-new-on-save prompt.

Used by every entry screen that picks a party (sales, receipt, purchase,
cash book, journal, new-entry dialog). Keeps the behaviour consistent:

  * The combo is editable; the user can type anywhere in the party name to
    filter — the completer uses case-insensitive substring matching.
  * On save, the caller invokes `resolve_or_prompt(combo, default_type, parent)`:
      - If `currentData()` is a party_id, that id is returned.
      - If the user typed text that exactly matches an existing party
        (case-insensitive), that party is returned.
      - Otherwise the user is asked "Add new party '<name>'?" — on Yes a
        row is inserted into `parties` and the new id is returned.
      - On No / empty, None is returned so the caller can decide.
"""
from __future__ import annotations
from typing import Optional
from PySide6 import QtCore, QtWidgets

from .. import database


def make_party_combo(include_direct_row: bool = False) -> QtWidgets.QComboBox:
    """Return a freshly populated editable party combo.

    `include_direct_row` adds a leading `— Direct / No party —` row with
    None as the data payload — useful for cash entries that don't need a
    party attached.
    """
    cb = QtWidgets.QComboBox()
    cb.setEditable(True)
    cb.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
    cb.setMinimumHeight(32)
    cb.setMinimumContentsLength(28)
    cb.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    reload_parties(cb, include_direct_row)
    comp = cb.completer()
    if comp is not None:
        comp.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        comp.setFilterMode(QtCore.Qt.MatchContains)
        comp.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
    return cb


def reload_parties(cb: QtWidgets.QComboBox, include_direct_row: bool = False) -> None:
    """Rebuild the combo's items from the current DB, keeping the typed text."""
    current_text = cb.currentText()
    current_id = cb.currentData()
    cb.blockSignals(True)
    cb.clear()
    if include_direct_row:
        cb.addItem("— Direct / No party —", None)
    db = database.current()
    for r in db.fetchall("SELECT party_id, party_name FROM parties WHERE is_active=1 "
                         "ORDER BY party_name"):
        cb.addItem(r["party_name"], r["party_id"])
    if current_id is not None:
        idx = cb.findData(current_id)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        else:
            cb.setEditText(current_text)
    else:
        cb.setEditText(current_text)
    cb.blockSignals(False)


def _find_by_name(name: str, include_inactive: bool = False) -> Optional[tuple[int, bool]]:
    """Return (party_id, is_active) for a case-insensitive name match, or None.

    `include_inactive=True` also matches deactivated parties, so the caller can
    offer to reactivate them instead of hitting the UNIQUE index at insert."""
    sql = ("SELECT party_id, is_active FROM parties "
           "WHERE LOWER(TRIM(party_name)) = LOWER(TRIM(?))")
    if not include_inactive:
        sql += " AND is_active=1"
    sql += " LIMIT 1"
    row = database.current().fetchone(sql, (name,))
    return (row["party_id"], bool(row["is_active"])) if row else None


def resolve_or_prompt(cb: QtWidgets.QComboBox,
                      default_type: str = "DEBTOR",
                      parent: Optional[QtWidgets.QWidget] = None,
                      allow_empty: bool = False) -> Optional[int]:
    """Figure out which party_id the combo refers to; prompt to add if new.

    `default_type` is used when inserting a new party. Caller still owns
    validation like "receipt must have a party" — this helper returns
    None if the user declines to add, and lets the caller show its own
    error.
    """
    pid = cb.currentData()
    text = cb.currentText().strip()
    if pid is not None and text and _text_matches_id(text, pid):
        return pid
    if not text:
        return None
    hit = _find_by_name(text, include_inactive=True)
    if hit is not None:
        existing_id, active = hit
        if not active:
            # Offer to reactivate rather than silently fail against the UNIQUE
            # index. Reactivation keeps the party's history intact.
            btn = QtWidgets.QMessageBox.question(
                parent, "Reactivate party?",
                f"'{text}' exists but is deactivated. Reactivate and use it?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.Yes,
            )
            if btn != QtWidgets.QMessageBox.Yes:
                return None
            database.current().execute(
                "UPDATE parties SET is_active=1 WHERE party_id=?", (existing_id,))
            reload_parties(cb, include_direct_row=cb.itemData(0) is None)
        idx = cb.findData(existing_id)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        return existing_id
    # Truly new — ask.
    btn = QtWidgets.QMessageBox.question(
        parent, "Add new party?",
        f"'{text}' is not in your party list.\n\nAdd it as a new "
        f"{default_type.title()} and continue?",
        QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
        QtWidgets.QMessageBox.Yes,
    )
    if btn != QtWidgets.QMessageBox.Yes:
        return None
    cur = database.current().execute(
        "INSERT INTO parties(party_name, party_type, default_credit_days, is_active) "
        "VALUES(?, ?, 15, 1)", (text, default_type))
    new_id = cur.lastrowid
    reload_parties(cb, include_direct_row=cb.itemData(0) is None)
    idx = cb.findData(new_id)
    if idx >= 0:
        cb.setCurrentIndex(idx)
    return new_id


def add_party_button(cb: QtWidgets.QComboBox,
                     default_type: str = "DEBTOR",
                     parent: Optional[QtWidgets.QWidget] = None) -> QtWidgets.QPushButton:
    """Return a `+ Add` button that opens a small dialog to create a new party
    and selects it in `cb` on success. Use next to every party combo."""
    btn = QtWidgets.QPushButton("＋ Add")
    btn.setToolTip("Add a new party (shared across all companies)")
    btn.setMaximumWidth(80)

    def _open():
        dlg = QtWidgets.QDialog(parent or cb.window())
        dlg.setWindowTitle("Add new party")
        f = QtWidgets.QFormLayout(dlg)
        e_name = QtWidgets.QLineEdit()
        e_name.setPlaceholderText("Party / party name")
        # Pre-fill with whatever the user had typed in the combo.
        typed = cb.currentText().strip()
        if typed and cb.currentData() is None:
            e_name.setText(typed)
        e_type = QtWidgets.QComboBox()
        e_type.addItems(["DEBTOR", "CREDITOR", "BOTH"])
        idx = e_type.findText(default_type.upper())
        if idx >= 0:
            e_type.setCurrentIndex(idx)
        e_alias = QtWidgets.QLineEdit(); e_alias.setPlaceholderText("Short name (optional)")
        e_phone = QtWidgets.QLineEdit(); e_phone.setPlaceholderText("Phone (optional)")
        e_gstin = QtWidgets.QLineEdit(); e_gstin.setPlaceholderText("GSTIN (optional)")
        e_cd    = QtWidgets.QSpinBox(); e_cd.setRange(0, 365); e_cd.setValue(15)
        f.addRow("Name*",         e_name)
        f.addRow("Type*",         e_type)
        f.addRow("Alias",         e_alias)
        f.addRow("Phone",         e_phone)
        f.addRow("GSTIN",         e_gstin)
        f.addRow("Credit days",   e_cd)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok |
                                        QtWidgets.QDialogButtonBox.Cancel)
        f.addRow(bb)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        e_name.setFocus()
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return
        name = e_name.text().strip()
        if not name:
            QtWidgets.QMessageBox.warning(parent, "Name required",
                                          "Party name cannot be blank.")
            return
        hit = _find_by_name(name, include_inactive=True)
        if hit is not None:
            existing_id, active = hit
            if not active:
                database.current().execute(
                    "UPDATE parties SET is_active=1 WHERE party_id=?", (existing_id,))
            QtWidgets.QMessageBox.information(
                parent, "Already exists",
                f"'{name}' is already in the party list — selected it for you.")
            reload_parties(cb, include_direct_row=cb.itemData(0) is None)
            i = cb.findData(existing_id)
            if i >= 0: cb.setCurrentIndex(i)
            return
        cur = database.current().execute(
            "INSERT INTO parties(party_name, alias_name, party_type, gstin, phone, "
            "                    default_credit_days, is_active) "
            "VALUES(?, ?, ?, ?, ?, ?, 1)",
            (name, e_alias.text().strip() or None, e_type.currentText(),
             e_gstin.text().strip() or None, e_phone.text().strip() or None,
             e_cd.value()))
        new_id = cur.lastrowid
        reload_parties(cb, include_direct_row=cb.itemData(0) is None)
        i = cb.findData(new_id)
        if i >= 0: cb.setCurrentIndex(i)

    btn.clicked.connect(_open)
    return btn


def make_party_row(include_direct_row: bool = False,
                   default_type: str = "DEBTOR",
                   parent: Optional[QtWidgets.QWidget] = None
                   ) -> tuple[QtWidgets.QWidget, QtWidgets.QComboBox]:
    """Return (container, combo) — the container packs the party combo and
    an inline ＋ Add button side-by-side. Drop the container into a form
    row and keep the combo for `resolve_or_prompt()` on save."""
    cb = make_party_combo(include_direct_row=include_direct_row)
    btn = add_party_button(cb, default_type=default_type, parent=parent)
    host = QtWidgets.QWidget()
    h = QtWidgets.QHBoxLayout(host); h.setContentsMargins(0,0,0,0); h.setSpacing(6)
    h.addWidget(cb, 1); h.addWidget(btn, 0)
    return host, cb


def _text_matches_id(text: str, pid: int) -> bool:
    row = database.current().fetchone(
        "SELECT party_name FROM parties WHERE party_id=?", (pid,))
    if not row:
        return False
    return row["party_name"].strip().lower() == text.strip().lower()
