"""Students, their AI keys and the settings of the owner, in one SQLite file."""
import hashlib
import secrets
import sqlite3
import threading
import time
from datetime import date
from pathlib import Path

_lock = threading.Lock()
_recent: dict[str, list[float]] = {}
_db: sqlite3.Connection
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"   # no 0/o or 1/l/i, because people type the class code by hand


def open_db(path: Path) -> None:
    global _db
    path.parent.mkdir(parents=True, exist_ok=True)
    _db = sqlite3.connect(path, check_same_thread=False, timeout=10)
    _db.row_factory = sqlite3.Row
    _db.executescript("""
    CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY, email TEXT, name TEXT, key TEXT UNIQUE,
        workflow TEXT, credential TEXT, blocked INTEGER DEFAULT 0, created TEXT);
    CREATE TABLE IF NOT EXISTS usage(id TEXT, day TEXT, requests INTEGER, PRIMARY KEY(id, day));
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, token TEXT UNIQUE, first TEXT, last TEXT, email TEXT,
        state TEXT DEFAULT 'waiting', created TEXT);   -- waiting, approved, refused or joined
    """)
    if not get("code"):
        put("code", "".join(secrets.choice(ALPHABET) for _ in range(8)))
        put("ai", "1")
    if not get("approve"):
        put("approve", "1")


def get(k: str) -> str:
    with _lock:
        row = _db.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return row["v"] if row else ""


def put(k: str, v: str) -> None:
    with _lock, _db:
        _db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, v))


def student(user_id: str) -> dict | None:
    with _lock:
        row = _db.execute("SELECT * FROM students WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None


def by_key(key: str) -> dict | None:
    with _lock:
        row = _db.execute("SELECT * FROM students WHERE key=?", (key,)).fetchone()
    return dict(row) if row and key else None


def add(user_id: str, email: str, name: str) -> dict:
    with _lock, _db:
        _db.execute("INSERT OR IGNORE INTO students(id,email,name,key,created) VALUES(?,?,?,?,?)",
                    (user_id, email, name, "sk-class-" + secrets.token_urlsafe(24), date.today().isoformat()))
    return student(user_id)


def change(user_id: str, **values) -> None:
    assert set(values) <= {"workflow", "credential", "blocked", "email", "name"}
    with _lock, _db:
        _db.execute(f"UPDATE students SET {','.join(k + '=?' for k in values)} WHERE id=?", (*values.values(), user_id))


def take(user_id: str, per_minute: int, per_day: int) -> str | None:
    """Counts one AI request. Returns a message when a limit is reached."""
    now, today = time.time(), date.today().isoformat()
    with _lock, _db:
        recent = [t for t in _recent.get(user_id, []) if now - t < 60]
        used = _db.execute("SELECT requests FROM usage WHERE id=? AND day=?", (user_id, today)).fetchone()
        if len(recent) >= per_minute:
            return f"Limit reached: {per_minute} requests per minute. Wait a moment."
        if used and used["requests"] >= per_day:
            return f"Limit reached: {per_day} requests per day. Try again tomorrow."
        _recent[user_id] = [*recent, now]
        _db.execute("INSERT INTO usage VALUES(?,?,1) ON CONFLICT(id,day) DO UPDATE SET requests=requests+1", (user_id, today))
    return None


def listing() -> list[dict]:
    with _lock:
        rows = _db.execute("""SELECT s.id, s.name, s.email, s.blocked, s.created,
            COALESCE((SELECT requests FROM usage u WHERE u.id=s.id AND day=?),0) today,
            COALESCE((SELECT SUM(requests) FROM usage u WHERE u.id=s.id),0) total
            FROM students s ORDER BY s.name COLLATE NOCASE""", (date.today().isoformat(),)).fetchall()
    return [dict(r) for r in rows]


# ---------- People who ask to join ----------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ask(first: str, last: str, email: str) -> tuple[str, str]:
    """Saves a request to join. Returns a problem, or the token with which this browser can finish later."""
    with _lock, _db:
        if _db.execute("SELECT 1 FROM students WHERE email=?", (email,)).fetchone():
            return "This email already has an account. Sign in instead.", ""
        if _db.execute("SELECT 1 FROM requests WHERE email=? AND state='refused'", (email,)).fetchone():
            return "The owner did not accept this request.", ""
        _db.execute("DELETE FROM requests WHERE email=? AND state='waiting'", (email,))
        if _db.execute("SELECT COUNT(*) FROM requests WHERE state='waiting'").fetchone()[0] >= 200:
            return "Too many people are waiting. Try again later.", ""
        token = secrets.token_urlsafe(24)
        _db.execute("INSERT INTO requests(token,first,last,email,created) VALUES(?,?,?,?,?)",
                    (_hash(token), first, last, email, date.today().isoformat()))
    return "", token


def request(token: str) -> dict | None:
    with _lock:
        row = _db.execute("SELECT * FROM requests WHERE token=?", (_hash(token),)).fetchone()
    return dict(row) if row else None


def decide(request_id: int, state: str) -> None:
    with _lock, _db:
        _db.execute("UPDATE requests SET state=? WHERE id=? AND state!='joined'", (state, request_id))


def requests() -> list[dict]:
    with _lock:
        rows = _db.execute("SELECT id, first || ' ' || last name, email, state, created FROM requests "
                           "WHERE state!='joined' ORDER BY state='waiting' DESC, id").fetchall()
    return [dict(r) for r in rows]


def waiting() -> int:
    with _lock:
        return _db.execute("SELECT COUNT(*) FROM requests WHERE state='waiting'").fetchone()[0]
