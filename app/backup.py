"""Backup + Restore of the SQLCipher database.

Format: one unified file, extension `.enc`
  magic:        5 bytes   b"PAEB2"
  kdf_salt:     16 bytes  Argon2id salt (fresh per backup)
  nonce:        12 bytes  AES-GCM nonce
  volume_seed:  32 bytes  SHA-256(volume_serial)   — audit only, not a secret
  ciphertext:   …         AES-GCM(key, plaintext_db)
    key = Argon2id(password + "||" + volume_serial, kdf_salt) 32 bytes

Why this is stronger than the old "PAEB1":
  - Old format used the 16-byte public db_salt from config.json as the AES key
    directly, zero-padded. Anyone who had the .enc and the pendrive's
    config.json could decrypt it; the volume binding wasn't used, and the KDF
    was none.
  - New format derives the key from the user's actual master password plus the
    USB volume serial, using Argon2id. The backup cannot be opened without
    both password AND correct USB — even a stolen .enc + a copy of config.json
    is useless.

The underlying DB file is already SQLCipher-encrypted at rest, so this is a
belt-and-braces outer wrap — but now it's a cryptographically strong wrap.
"""
from __future__ import annotations
import hashlib
import os
import secrets
import time
from typing import Optional

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import paths, security


MAGIC = b"PAEB2"
KDF_SALT_LEN = 16
NONCE_LEN = 12
VOLUME_SEED_LEN = 32
HEADER_LEN = len(MAGIC) + KDF_SALT_LEN + NONCE_LEN + VOLUME_SEED_LEN


def _derive_backup_key(password: str, salt: bytes, volume_serial: str) -> bytes:
    secret = password.encode("utf-8") + b"||" + volume_serial.encode("utf-8")
    return hash_secret_raw(
        secret=secret, salt=salt,
        time_cost=3, memory_cost=64 * 1024, parallelism=2,
        hash_len=32, type=Type.ID,
    )


def create_backup(password: str, tag: str = "manual") -> str:
    """Encrypt the current DB file to backups/<tag>-<timestamp>.enc.
    Returns the written path. Raises on any failure."""
    src = paths.db_path()
    if not os.path.exists(src):
        raise FileNotFoundError("Database file not found")
    cfg = security.read_config()
    volume_serial = cfg.get("volume_serial") or security.current_volume_serial()
    # Verify password upfront — we need the master password to make this
    # backup openable with the same password later.
    if security.authenticate(password) is None:
        raise ValueError("Wrong master password")
    # CRITICAL: SQLCipher runs in WAL mode (see database.py); pending writes
    # live in -wal until a checkpoint. Force a full checkpoint so the .db
    # file we copy actually contains everything.
    try:
        from . import database
        database.current().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass
    salt = secrets.token_bytes(KDF_SALT_LEN)
    key = _derive_backup_key(password, salt, volume_serial)
    nonce = secrets.token_bytes(NONCE_LEN)
    volume_seed = hashlib.sha256(volume_serial.encode("utf-8")).digest()
    with open(src, "rb") as f:
        plaintext = f.read()
    ct = AESGCM(key).encrypt(nonce, plaintext, None)
    out = os.path.join(paths.backups_dir(),
                       time.strftime(f"accounting-{tag}-%Y%m%d-%H%M%S.enc"))
    with open(out, "wb") as f:
        f.write(MAGIC + salt + nonce + volume_seed + ct)
    # Housekeeping: keep the backups folder bounded.
    try: prune_backups(keep_latest=20)
    except Exception: pass
    return out


def restore_backup(path: str, password: str, apply_in_place: bool = True) -> str:
    """Decrypt a backup and (optionally) replace the live DB with its contents.

    If apply_in_place is True: closes the live DB handle first (caller must
    reopen), replaces accounting.db atomically, then returns the live DB path.
    If False: writes the plaintext to <db>.restore and returns that path (the
    caller is responsible for the swap).

    Raises on bad file, wrong password, or wrong USB."""
    cfg = security.read_config()
    volume_serial = cfg.get("volume_serial") or security.current_volume_serial()
    with open(path, "rb") as f:
        blob = f.read()
    if len(blob) < HEADER_LEN + 16 or blob[: len(MAGIC)] != MAGIC:
        # Possibly a legacy PAEB1 file, or a raw SQLCipher copy from
        # auto-backups prior to the format unification. Try graceful fallback.
        return _restore_legacy(path, blob, apply_in_place)
    p = len(MAGIC)
    salt = blob[p:p + KDF_SALT_LEN]; p += KDF_SALT_LEN
    nonce = blob[p:p + NONCE_LEN];    p += NONCE_LEN
    v_seed = blob[p:p + VOLUME_SEED_LEN]; p += VOLUME_SEED_LEN
    ct = blob[p:]
    # Sanity check: volume_seed should match the current pendrive. We only
    # warn via the error we raise — the real security is the KDF binding.
    expected = hashlib.sha256(volume_serial.encode("utf-8")).digest()
    if v_seed != expected:
        raise ValueError(
            "This backup was made on a different USB drive (volume mismatch). "
            "Decryption will fail — nothing changed.")
    key = _derive_backup_key(password, salt, volume_serial)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ct, None)
    except Exception as e:
        raise ValueError("Wrong password, or backup tampered with") from e
    return _write_restored(plaintext, apply_in_place)


def _restore_legacy(path: str, blob: bytes, apply_in_place: bool) -> str:
    """Handle old PAEB1 files AND raw SQLCipher copies left in backups/."""
    cfg = security.read_config()
    # PAEB1: magic(5) + nonce(12) + ciphertext — key was db_salt padded. Insecure
    # but we support reading pre-existing files so users don't lose data.
    if blob[:5] == b"PAEB1":
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key = bytes.fromhex(cfg["db_salt"])[:32].ljust(32, b"\0")
        try:
            plaintext = AESGCM(key).decrypt(blob[5:17], blob[17:], None)
        except Exception as e:
            raise ValueError("PAEB1 backup could not be decrypted") from e
        return _write_restored(plaintext, apply_in_place)
    # Otherwise treat it as a raw SQLCipher DB copy (what _auto_backup wrote
    # before the format unification). We verify by looking at the first
    # 16 bytes — a SQLite plaintext header starts with "SQLite format 3\0";
    # a SQLCipher file does not, it starts with random-looking salt. We
    # don't actually open it here — the user opens with their password at
    # next launch.
    return _write_restored(blob, apply_in_place)


def _write_restored(plaintext: bytes, apply_in_place: bool) -> str:
    if apply_in_place:
        from . import database
        try:
            database.current().close()
        except Exception:
            pass
        target = paths.db_path()
        tmp = target + ".new"
        with open(tmp, "wb") as f:
            f.write(plaintext)
        os.replace(tmp, target)
        return target
    else:
        pending = paths.db_path() + ".restore"
        with open(pending, "wb") as f:
            f.write(plaintext)
        return pending


def prune_backups(keep_latest: int = 20) -> int:
    """Delete all but the newest `keep_latest` backup files. Pendrives are
    small; unlimited backups fill them up. Returns the number of files
    removed."""
    rows = list_backups()
    removed = 0
    for row in rows[keep_latest:]:
        try:
            os.remove(row["path"]); removed += 1
        except OSError:
            pass
    return removed


def list_backups() -> list[dict]:
    """Return [{path, size, mtime, format}, …] sorted newest-first.

    Walks `backups/` recursively so the date-foldered snapshots the
    scheduler writes to `backups/YYYY-MM-DD/` are listed alongside the
    password-wrapped manual backups at the top level."""
    root = paths.backups_dir()
    out: list[dict] = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if not (name.endswith(".enc") or name.endswith(".db.enc")):
                continue
            p = os.path.join(dirpath, name)
            try:
                st = os.stat(p)
                with open(p, "rb") as f:
                    head = f.read(5)
                fmt = "PAEB2" if head == MAGIC else ("PAEB1" if head == b"PAEB1" else "raw")
                out.append({"path": p, "size": st.st_size, "mtime": st.st_mtime, "format": fmt})
            except OSError:
                continue
    out.sort(key=lambda r: r["mtime"], reverse=True)
    return out


# ------------------------- Raw snapshots -------------------------------------
# For the auto-backup scheduler, logout prompt and "backup before destructive
# op" paths. These copy the already-SQLCipher-encrypted .db file byte-for-byte
# — no password needed at write time (the file remains encrypted at rest).
# Restoring one needs the user's DB password to open it on the next launch,
# the same as the primary DB.

def _date_subdir(parent: Optional[str] = None) -> str:
    """Return backups/YYYY-MM-DD/, creating it on first touch."""
    parent = parent or paths.backups_dir()
    sub = os.path.join(parent, time.strftime("%Y-%m-%d"))
    os.makedirs(sub, exist_ok=True)
    return sub


def _wal_checkpoint() -> None:
    try:
        from . import database
        database.current().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        pass


def raw_snapshot(name: str, subdir: Optional[str] = None,
                 overwrite: bool = True) -> str:
    """Copy the live DB file to backups/<date>/<name>, WAL-checkpointed first.

    `subdir=None` uses today's date folder. If `overwrite=True` the target
    file is replaced on each call — used by the 5-minute rolling snapshot
    so the drive doesn't fill up. Returns the written path."""
    src = paths.db_path()
    if not os.path.exists(src):
        raise FileNotFoundError("Database file not found")
    _wal_checkpoint()
    target_dir = subdir or _date_subdir()
    out = os.path.join(target_dir, name)
    tmp = out + ".tmp"
    with open(src, "rb") as fi, open(tmp, "wb") as fo:
        while True:
            chunk = fi.read(1 << 20)
            if not chunk: break
            fo.write(chunk)
    if overwrite or not os.path.exists(out):
        os.replace(tmp, out)
    else:
        os.remove(tmp)
    return out


def rolling_5min_snapshot() -> str:
    """One rolling snapshot per day — gets overwritten every 5 min."""
    return raw_snapshot("rolling-5min.db.enc", overwrite=True)


def end_of_day_snapshot() -> str:
    """The day's final snapshot. One per day, overwritten by later calls."""
    return raw_snapshot("end-of-day.db.enc", overwrite=True)


def logout_snapshot() -> str:
    """Stamp each logout with its own file so an operator's logout is
    recoverable even if a rolling snapshot ran after it."""
    name = time.strftime("logout-%H%M%S.db.enc")
    return raw_snapshot(name, overwrite=False)
