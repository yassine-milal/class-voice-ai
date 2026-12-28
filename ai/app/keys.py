"""API keys. Only a hash of each key is stored, so the database never reveals a key.
Used by manage.py:  python -m app.keys add|remove|list|on|off|status"""
import hashlib
import secrets
import sqlite3
import sys
import threading
import time
from datetime import date

from . import config

_lock = threading.Lock()
config.STATE_DIR.mkdir(parents=True, exist_ok=True)
_db = sqlite3.connect(config.STATE_DIR / "api.db", check_same_thread=False, timeout=10)
_db.executescript("""
CREATE TABLE IF NOT EXISTS keys(name TEXT PRIMARY KEY, hash TEXT UNIQUE, created TEXT);
CREATE TABLE IF NOT EXISTS usage(name TEXT, day TEXT, requests INTEGER, PRIMARY KEY(name, day));
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
""")
_recent: dict[str, list[float]] = {}


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def enabled() -> bool:
    with _lock:   # one connection is shared by many requests, so reads need the lock too
        row = _db.execute("SELECT v FROM settings WHERE k='enabled'").fetchone()
    return bool(row and row[0] == "1")


def set_enabled(on: bool) -> None:
    with _lock, _db:
        _db.execute("INSERT OR REPLACE INTO settings VALUES('enabled', ?)", ("1" if on else "0",))


def limits(name: str) -> tuple[int, int]:
    """"platform" is the class dashboard. It serves everybody and has its own limit for each student."""
    if name == "platform":
        return config.PLATFORM_PER_MINUTE, config.PLATFORM_PER_DAY
    return config.PER_MINUTE, config.PER_DAY


def add(name: str, key: str = "") -> str:
    key = key or "sk-class-" + secrets.token_urlsafe(24)
    with _lock, _db:
        _db.execute("INSERT INTO keys VALUES(?,?,?)", (name, _hash(key), date.today().isoformat()))
    return key


def remove(name: str) -> bool:
    with _lock, _db:
        return _db.execute("DELETE FROM keys WHERE name=?", (name,)).rowcount > 0


def owner_of(key: str) -> str | None:
    with _lock:
        row = _db.execute("SELECT name FROM keys WHERE hash=?", (_hash(key),)).fetchone()
    return row[0] if row else None


def take(name: str) -> str | None:
    """Counts one request. Returns a message when a limit is reached."""
    now, today = time.time(), date.today().isoformat()
    per_minute, per_day = limits(name)
    with _lock, _db:
        recent = [t for t in _recent.get(name, []) if now - t < 60]
        used = _db.execute("SELECT requests FROM usage WHERE name=? AND day=?", (name, today)).fetchone()
        if len(recent) >= per_minute:
            return f"Limit reached: {per_minute} requests per minute. Wait a moment."
        if used and used[0] >= per_day:
            return f"Limit reached: {per_day} requests per day. Try again tomorrow."
        _recent[name] = [*recent, now]
        _db.execute("INSERT INTO usage VALUES(?,?,1) ON CONFLICT(name,day) DO UPDATE SET requests=requests+1", (name, today))
    return None


def listing() -> list[tuple]:
    return _db.execute("""SELECT k.name, k.created, COALESCE((SELECT requests FROM usage u WHERE u.name=k.name AND day=?),0),
                          COALESCE((SELECT SUM(requests) FROM usage u WHERE u.name=k.name),0) FROM keys k ORDER BY k.name""",
                       (date.today().isoformat(),)).fetchall()


if __name__ == "__main__":
    command, name = sys.argv[1], (sys.argv[2].strip() if len(sys.argv) > 2 else "")
    if command == "add":
        try:
            print(add(name, sys.argv[3].strip() if len(sys.argv) > 3 else ""))
        except sqlite3.IntegrityError:
            sys.exit(f"{name} already has a key, or this key is taken. Remove the old one first.")
    elif command == "remove":
        print(f"Removed the key of {name}." if remove(name) else f"There is no key for {name}.")
    elif command == "list":
        for n, created, day, total in listing():
            print(f"{n:20s} created {created}   today {day:4d}   total {total}")
        if not listing():
            print("No keys yet.")
    elif command in ("on", "off"):
        set_enabled(command == "on")
    elif command == "status":
        print("on" if enabled() else "off")
