"""Centralized paths: everything lives next to the exe on the pendrive."""
import os, sys


def app_root() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir() -> str:
    p = os.path.join(app_root(), "data")
    os.makedirs(p, exist_ok=True)
    return p


def backups_dir() -> str:
    p = os.path.join(app_root(), "backups")
    os.makedirs(p, exist_ok=True)
    return p


def exports_dir() -> str:
    p = os.path.join(app_root(), "exports")
    os.makedirs(p, exist_ok=True)
    return p


def db_path() -> str:
    return os.path.join(data_dir(), "accounting.db")


def config_path() -> str:
    return os.path.join(data_dir(), "config.json")
