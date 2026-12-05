"""USB binding, password hashing, key derivation, auto-lock support."""
from __future__ import annotations
import ctypes, hashlib, json, os, platform, secrets, string, sys, time
from typing import Optional
from argon2.low_level import hash_secret_raw, Type
from . import paths


# ---------- USB / Volume serial detection ----------

def _volume_serial_windows(drive_root: str) -> Optional[int]:
    """Return the Windows Volume Serial Number for `drive_root` (e.g. 'E:\\')."""
    serial = ctypes.c_uint(0)
    max_comp = ctypes.c_uint(0)
    fs_flags = ctypes.c_uint(0)
    GetVolumeInformationW = ctypes.windll.kernel32.GetVolumeInformationW  # type: ignore[attr-defined]
    ok = GetVolumeInformationW(
        ctypes.c_wchar_p(drive_root),
        None, 0,
        ctypes.byref(serial),
        ctypes.byref(max_comp),
        ctypes.byref(fs_flags),
        None, 0,
    )
    if not ok:
        return None
    return int(serial.value)


def current_volume_serial() -> str:
    """Return a stable identifier for the drive the app is running from.

    On Windows the real USB volume serial is used. On other OS (dev) a stable
    per-machine fallback is derived from the hostname so development works.

    Dev override: set PORTABLE_ACCT_SERIAL to an explicit value (e.g. the
    pendrive's VOL-XXXXXXXX) to decrypt a pendrive database on another machine.
    Only use this for debugging — it defeats USB binding."""
    override = os.environ.get("PORTABLE_ACCT_SERIAL")
    if override:
        return override
    root = paths.app_root()
    if platform.system() == "Windows":
        # drive letter from app_root, e.g. 'E:\\'
        drive = os.path.splitdrive(root)[0] + "\\"
        s = _volume_serial_windows(drive)
        if s is not None:
            return f"VOL-{s:08X}"
        return "VOL-UNKNOWN"
    # Dev fallback (macOS/Linux) — stable but not a real USB lock
    h = hashlib.sha256((platform.node() + "|" + root).encode()).hexdigest()[:16].upper()
    return f"DEV-{h}"


# ---------- Password / PIN hashing (Argon2id) ----------

ARGON_TIME = 3
ARGON_MEM = 64 * 1024  # 64 MiB
ARGON_PAR = 2
KEY_LEN = 32  # 256-bit key for SQLCipher


def new_salt(length: int = 16) -> bytes:
    return secrets.token_bytes(length)


def derive_key(password: str, salt: bytes, volume_serial: str) -> bytes:
    """Derive the SQLCipher encryption key from password + volume serial + salt."""
    secret = password.encode("utf-8") + b"||" + volume_serial.encode("utf-8")
    return hash_secret_raw(
        secret=secret,
        salt=salt,
        time_cost=ARGON_TIME,
        memory_cost=ARGON_MEM,
        parallelism=ARGON_PAR,
        hash_len=KEY_LEN,
        type=Type.ID,
    )


def hash_password(password: str, salt: bytes) -> str:
    raw = hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON_TIME,
        memory_cost=ARGON_MEM,
        parallelism=ARGON_PAR,
        hash_len=32,
        type=Type.ID,
    )
    return raw.hex()


def verify_password(password: str, salt: bytes, expected_hex: str) -> bool:
    return secrets.compare_digest(hash_password(password, salt), expected_hex)


def verify_user_pin(pin: str, expected_hex: str) -> bool:
    """Verify an operator PIN against the users.pin_hash column, using the
    global pin_salt from config.json."""
    cfg = read_config()
    salt_hex = cfg.get("pin_salt")
    if not salt_hex or not expected_hex: return False
    return verify_password(pin, bytes.fromhex(salt_hex), expected_hex)


# ---------- Config file (non-secret: salts + bindings only) ----------

def read_config() -> dict:
    if not os.path.exists(paths.config_path()):
        return {}
    try:
        with open(paths.config_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write_config(cfg: dict) -> None:
    with open(paths.config_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def is_initialized() -> bool:
    cfg = read_config()
    return bool(cfg.get("initialized"))


def initialize_security(master_password: str, pin: str, idle_minutes: int = 10) -> bytes:
    """First-run setup. Returns the derived DB key for immediate use."""
    serial = current_volume_serial()
    db_salt = new_salt()
    pw_salt = new_salt()
    pin_salt = new_salt()
    cfg = {
        "initialized": True,
        "volume_serial": serial,
        "db_salt": db_salt.hex(),
        "pw_salt": pw_salt.hex(),
        "pin_salt": pin_salt.hex(),
        "pw_hash": hash_password(master_password, pw_salt),
        "pin_hash": hash_password(pin, pin_salt) if pin else "",
        "idle_minutes": idle_minutes,
        "created_at": int(time.time()),
    }
    write_config(cfg)
    return derive_key(master_password, db_salt, serial)


def authenticate(secret: str, is_pin: bool = False) -> Optional[bytes]:
    """Return the DB key if `secret` matches, else None.

    Also verifies the USB volume serial binding — if the exe was copied to a
    different drive, this fails and the DB stays locked."""
    cfg = read_config()
    if not cfg.get("initialized"):
        return None
    expected_serial = cfg.get("volume_serial", "")
    current = current_volume_serial()
    if expected_serial != current:
        return None
    if is_pin:
        if not cfg.get("pin_hash"):
            return None
        if not verify_password(secret, bytes.fromhex(cfg["pin_salt"]), cfg["pin_hash"]):
            return None
        # PIN unlock still needs the master password to derive the DB key.
        # We cache the derived key in-memory in the session; for PIN unlock we
        # keep a wrapped copy of the key in config (encrypted by the PIN).
        wrapped = cfg.get("key_wrapped_by_pin")
        if not wrapped:
            return None
        return _unwrap_key(wrapped, secret, bytes.fromhex(cfg["pin_salt"]))
    # master password path
    if not verify_password(secret, bytes.fromhex(cfg["pw_salt"]), cfg["pw_hash"]):
        return None
    return derive_key(secret, bytes.fromhex(cfg["db_salt"]), current)


# ---------- Key wrap for PIN quick-unlock ----------

def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _wrap_key(key: bytes, pin: str, pin_salt: bytes) -> str:
    stretched = hash_secret_raw(
        secret=pin.encode("utf-8"),
        salt=pin_salt + b"wrap",
        time_cost=ARGON_TIME,
        memory_cost=ARGON_MEM,
        parallelism=ARGON_PAR,
        hash_len=len(key),
        type=Type.ID,
    )
    return _xor(key, stretched).hex()


def _unwrap_key(wrapped_hex: str, pin: str, pin_salt: bytes) -> bytes:
    wrapped = bytes.fromhex(wrapped_hex)
    stretched = hash_secret_raw(
        secret=pin.encode("utf-8"),
        salt=pin_salt + b"wrap",
        time_cost=ARGON_TIME,
        memory_cost=ARGON_MEM,
        parallelism=ARGON_PAR,
        hash_len=len(wrapped),
        type=Type.ID,
    )
    return _xor(wrapped, stretched)


def enable_pin_quick_unlock(master_password: str, pin: str) -> bool:
    """Called after master-password login to allow PIN quick-unlock next time."""
    cfg = read_config()
    if not cfg.get("initialized"):
        return False
    if not verify_password(master_password, bytes.fromhex(cfg["pw_salt"]), cfg["pw_hash"]):
        return False
    key = derive_key(master_password, bytes.fromhex(cfg["db_salt"]), cfg["volume_serial"])
    pin_salt = bytes.fromhex(cfg["pin_salt"])
    cfg["pin_hash"] = hash_password(pin, pin_salt)
    cfg["key_wrapped_by_pin"] = _wrap_key(key, pin, pin_salt)
    write_config(cfg)
    return True
