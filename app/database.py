"""Encrypted SQLite (SQLCipher) connection + schema + helpers."""
from __future__ import annotations
import json, os, sqlite3, time
from contextlib import contextmanager
from typing import Any, Iterable, Optional

try:
    import sqlcipher3 as _sqlc  # binary wheel
    _CIPHER = True
except Exception:  # dev fallback: plain sqlite (no encryption)
    _sqlc = sqlite3  # type: ignore[assignment]
    _CIPHER = False

from . import paths


class _Row(dict):
    """Row that supports both r["col"] and r.col access, mirrors sqlite3.Row
    enough for our callers. Works under stdlib sqlite3 AND sqlcipher3,
    whereas sqlite3.Row is tied to its own Cursor type."""
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as e:
            raise AttributeError(name) from e


def _dict_row(cursor, row):
    return _Row((d[0], row[i]) for i, d in enumerate(cursor.description))


SCHEMA_SQL = r"""
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    role TEXT NOT NULL DEFAULT 'ADMIN',
    pin_hash TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS companies (
    company_id INTEGER PRIMARY KEY AUTOINCREMENT,
    short_code TEXT UNIQUE NOT NULL,
    legal_name TEXT NOT NULL,
    address TEXT,
    state_pin TEXT,
    udyam_no TEXT,
    cin_no TEXT,
    gstin TEXT,
    email TEXT,
    phone TEXT,
    fy_start TEXT NOT NULL,
    fy_end TEXT NOT NULL,
    opening_cash REAL NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bank_accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER REFERENCES companies(company_id),
    account_name TEXT NOT NULL,
    mode TEXT NOT NULL,
    opening_balance REAL NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_bank_company ON bank_accounts(company_id);

CREATE TABLE IF NOT EXISTS parties (
    party_id INTEGER PRIMARY KEY AUTOINCREMENT,
    party_name TEXT NOT NULL,
    alias_name TEXT,
    party_type TEXT NOT NULL,
    address TEXT,
    gstin TEXT,
    phone TEXT,
    default_credit_days INTEGER NOT NULL DEFAULT 15,
    is_active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_party_name ON parties(party_name);

CREATE TABLE IF NOT EXISTS party_opening_balances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(company_id),
    party_id INTEGER NOT NULL REFERENCES parties(party_id),
    as_on_date TEXT NOT NULL,
    amount REAL NOT NULL,
    dr_cr TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vouchers (
    voucher_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(company_id),
    voucher_date TEXT NOT NULL,
    voucher_type TEXT NOT NULL,
    voucher_no TEXT,
    party_id INTEGER REFERENCES parties(party_id),
    bank_account_id INTEGER REFERENCES bank_accounts(account_id),
    payment_mode TEXT,
    sub_section TEXT,
    gross_amount REAL NOT NULL DEFAULT 0,
    discount_type TEXT NOT NULL DEFAULT 'NONE',
    discount_value REAL NOT NULL DEFAULT 0,
    discount_amount REAL NOT NULL DEFAULT 0,
    net_amount REAL NOT NULL DEFAULT 0,
    due_date TEXT,
    narration TEXT,
    created_by TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_vch_company_date ON vouchers(company_id, voucher_date);
CREATE INDEX IF NOT EXISTS ix_vch_party ON vouchers(party_id);

CREATE TABLE IF NOT EXISTS voucher_ledger_lines (
    line_id INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_id INTEGER REFERENCES vouchers(voucher_id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES companies(company_id),
    entry_date TEXT NOT NULL,
    party_id INTEGER REFERENCES parties(party_id),
    to_by TEXT NOT NULL,
    particulars TEXT NOT NULL,
    vch_type_label TEXT,
    vch_no TEXT,
    debit REAL NOT NULL DEFAULT 0,
    credit REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_ll_party ON voucher_ledger_lines(party_id, entry_date);
CREATE INDEX IF NOT EXISTS ix_ll_company ON voucher_ledger_lines(company_id, entry_date);

CREATE TABLE IF NOT EXISTS pending_bills (
    bill_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(company_id),
    party_id INTEGER NOT NULL REFERENCES parties(party_id),
    bill_date TEXT NOT NULL,
    ref_no TEXT,
    opening_amount REAL NOT NULL,
    pending_amount REAL NOT NULL,
    dr_cr TEXT NOT NULL,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN'
);
CREATE INDEX IF NOT EXISTS ix_bill_party ON pending_bills(party_id);
CREATE INDEX IF NOT EXISTS ix_bill_company ON pending_bills(company_id);

CREATE TABLE IF NOT EXISTS bill_allocations (
    alloc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_voucher_id INTEGER REFERENCES vouchers(voucher_id) ON DELETE CASCADE,
    bill_id INTEGER REFERENCES pending_bills(bill_id),
    cash_received REAL NOT NULL DEFAULT 0,
    discount_allowed REAL NOT NULL DEFAULT 0,
    total_settled REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp INTEGER NOT NULL,
    user_id INTEGER,
    username TEXT,
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    details_json TEXT
);
"""


class DB:
    def __init__(self, key_hex: str):
        self.key_hex = key_hex
        self.conn: Optional[sqlite3.Connection] = None

    def open(self) -> None:
        path = paths.db_path()
        self.conn = _sqlc.connect(path, isolation_level=None, check_same_thread=False)
        # Portable row factory: works under both stdlib sqlite3 and sqlcipher3
        # (sqlcipher3 rejects sqlite3.Row with its own cursor type).
        self.conn.row_factory = _dict_row
        if _CIPHER:
            # Attach key before any other statement
            self.conn.execute(f"PRAGMA key = \"x'{self.key_hex}'\"")
            self.conn.execute("PRAGMA cipher_page_size = 4096")
            self.conn.execute("PRAGMA kdf_iter = 64000")
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        # sanity check: force decryption
        try:
            self.conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except Exception as e:
            self.close()
            raise RuntimeError("Database could not be decrypted — wrong password or tampered file.") from e
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        assert self.conn is not None
        self.conn.executescript(SCHEMA_SQL)
        # app version stamp
        self.conn.execute(
            "INSERT OR IGNORE INTO app_meta(key, value) VALUES('schema_version', '1')"
        )
        # --- Idempotent additive migrations (safe to run on every open) ---
        self._add_column_if_missing("companies", "state_code", "TEXT")
        self._add_column_if_missing("parties",   "state_code", "TEXT")
        self._add_column_if_missing("parties",   "contact_name", "TEXT")
        self._add_column_if_missing("parties",   "email", "TEXT")
        self._add_column_if_missing("parties",   "notes", "TEXT")
        self._add_column_if_missing("vouchers",  "taxable_amount", "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "gst_rate",       "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "cgst",           "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "sgst",           "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "igst",           "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "is_reversed",    "INTEGER NOT NULL DEFAULT 0")
        self._add_column_if_missing("vouchers",  "reversed_by",    "INTEGER")  # voucher_id of the reversal
        # Deduplicate master data and lock down the duplicates so this never
        # happens again. Runs on every open; the first pass fixes historical
        # rows, later passes are no-ops.
        self._dedupe_parties()
        self._dedupe_bank_accounts()
        self._create_dedupe_indexes()

    def _add_column_if_missing(self, table: str, col: str, decl: str) -> None:
        assert self.conn is not None
        cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")

    def _dedupe_parties(self) -> None:
        """Merge duplicate party rows (case-insensitive name match).

        For each group of duplicates, the lowest party_id is kept. Every
        reference in vouchers, voucher_ledger_lines, pending_bills and
        party_opening_balances is repointed to that canonical row, then the
        duplicates are deleted. Idempotent."""
        assert self.conn is not None
        groups = self.conn.execute(
            "SELECT LOWER(TRIM(party_name)) AS key, "
            "       GROUP_CONCAT(party_id) AS ids, COUNT(*) AS n "
            "FROM parties GROUP BY key HAVING n > 1").fetchall()
        for g in groups:
            ids = sorted(int(x) for x in g["ids"].split(","))
            keep, dupes = ids[0], ids[1:]
            placeholders = ",".join("?" * len(dupes))
            for tbl in ("vouchers", "voucher_ledger_lines",
                        "pending_bills", "party_opening_balances"):
                self.conn.execute(
                    f"UPDATE {tbl} SET party_id = ? "
                    f"WHERE party_id IN ({placeholders})",
                    (keep, *dupes))
            self.conn.execute(
                f"DELETE FROM parties WHERE party_id IN ({placeholders})", dupes)

    def _dedupe_bank_accounts(self) -> None:
        """Merge duplicate bank accounts by case-insensitive account_name."""
        assert self.conn is not None
        groups = self.conn.execute(
            "SELECT LOWER(TRIM(account_name)) AS key, "
            "       GROUP_CONCAT(account_id) AS ids, COUNT(*) AS n "
            "FROM bank_accounts GROUP BY key HAVING n > 1").fetchall()
        for g in groups:
            ids = sorted(int(x) for x in g["ids"].split(","))
            keep, dupes = ids[0], ids[1:]
            placeholders = ",".join("?" * len(dupes))
            self.conn.execute(
                f"UPDATE vouchers SET bank_account_id = ? "
                f"WHERE bank_account_id IN ({placeholders})",
                (keep, *dupes))
            self.conn.execute(
                f"DELETE FROM bank_accounts WHERE account_id IN ({placeholders})",
                dupes)

    def _create_dedupe_indexes(self) -> None:
        """Lock down the deduplicated tables with UNIQUE indexes so future
        inserts cannot re-introduce duplicates. Case-insensitive to match
        the dedupe keys above."""
        assert self.conn is not None
        for sql in (
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_party_name_ci "
            "    ON parties(LOWER(TRIM(party_name)))",
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_bank_account_name_ci "
            "    ON bank_accounts(LOWER(TRIM(account_name)))",
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_company_legal_name_ci "
            "    ON companies(LOWER(TRIM(legal_name)))",
        ):
            try:
                self.conn.execute(sql)
            except Exception:
                # A duplicate that slipped through deduplication would fail
                # here — ignore so the app still opens, the user can clean
                # up from Masters.
                pass

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            finally:
                self.conn = None

    # ---------- helpers ----------

    def execute(self, sql: str, params: Any = ()) -> sqlite3.Cursor:
        """Execute SQL with either positional (tuple/list) OR named (dict)
        parameters.  Passing them through unchanged is important: tuple(dict)
        yields the keys, silently corrupting every ":name" query."""
        assert self.conn is not None
        return self.conn.execute(sql, params)

    def executemany(self, sql: str, seq) -> None:
        assert self.conn is not None
        self.conn.executemany(sql, seq)

    def fetchall(self, sql: str, params: Any = ()) -> list:
        return list(self.execute(sql, params).fetchall())

    def fetchone(self, sql: str, params: Any = ()):
        return self.execute(sql, params).fetchone()

    @contextmanager
    def tx(self):
        assert self.conn is not None
        try:
            self.conn.execute("BEGIN")
            yield self.conn
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def log(self, user: str, action: str, entity_type: str = "", entity_id: str = "", details: dict | None = None) -> None:
        self.execute(
            "INSERT INTO audit_logs(timestamp,user_id,username,action,entity_type,entity_id,details_json) "
            "VALUES(?,?,?,?,?,?,?)",
            (int(time.time()), None, user, action, entity_type, entity_id, json.dumps(details or {})),
        )

    def is_seeded(self) -> bool:
        row = self.fetchone("SELECT value FROM app_meta WHERE key='seeded'")
        return bool(row and row["value"] == "1")

    def mark_seeded(self) -> None:
        self.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('seeded','1')")


# Singleton accessor used by UI code
_current: Optional[DB] = None


def set_current(db: DB) -> None:
    global _current
    _current = db


def current() -> DB:
    if _current is None:
        raise RuntimeError("Database not opened yet")
    return _current


def is_encryption_available() -> bool:
    return _CIPHER
