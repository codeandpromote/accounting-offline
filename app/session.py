"""In-memory session state: who is logged in right now, what role."""
from __future__ import annotations
from typing import Optional


class _Session:
    def __init__(self):
        self.username: str = "ADMIN"
        self.role: str = "ADMIN"
        self.user_id: Optional[int] = None

    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    def set(self, username: str, role: str, user_id: Optional[int] = None):
        self.username = username
        self.role = role
        self.user_id = user_id


_session = _Session()


def user() -> str: return _session.username
def role() -> str: return _session.role
def is_admin() -> bool: return _session.is_admin()
def set_user(username: str, role: str, user_id: Optional[int] = None) -> None:
    _session.set(username, role, user_id)
