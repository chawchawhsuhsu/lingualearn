"""Authentication: PBKDF2 password hashing (stdlib), registration, login with lockout."""
import hashlib
import hmac
import os
import re
from datetime import datetime, timedelta, timezone

import db
from utils import now_iso

ITERATIONS = 240_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_FAILS, LOCK_MINUTES = 5, 10


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


def _row_to_dict(row) -> dict | None:
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    if hasattr(row, "keys"):
        return {k: row[k] for k in row.keys()}
    return None


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, AttributeError, TypeError):
        return False


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must contain at least one letter and one digit."
    return None


def register(email: str, name: str, password: str, role: str):
    """Self-registration. Only student/tutor roles can be chosen; admins are created by seed/admins."""
    email = (email or "").strip().lower()
    name = (name or "").strip()

    if role not in ("student", "tutor"):
        return False, "Invalid role."
    if not EMAIL_RE.match(email):
        return False, "Please enter a valid email address."
    if len(name) < 2 or len(name) > 80:
        return False, "Please enter your name (2-80 characters)."
    problem = password_problem(password or "")
    if problem:
        return False, problem

    try:
        if db.fetch_one("SELECT id FROM users WHERE email=?", (email,)):
            return False, "An account with this email already exists."
        with db.session() as c:
            cur = c.execute(
                "INSERT INTO users(email,name,password_hash,role,is_active,date_joined) VALUES(?,?,?,?,1,?)",
                (email, name, hash_password(password), role, now_iso()),
            )
            uid = cur.lastrowid
            if role == "student":
                c.execute("INSERT OR IGNORE INTO student_profiles(user_id) VALUES(?)", (uid,))
            else:
                c.execute("INSERT OR IGNORE INTO tutor_profiles(user_id) VALUES(?)", (uid,))
    except Exception as exc:
        return False, f"Registration error: {exc}"

    if role == "tutor":
        return (
            True,
            "Account created. Your tutor profile must be approved by an administrator before students can see it.",
        )
    return True, "Account created. You can now sign in."


def _recent_failures(email: str) -> int:
    since = _utc_iso(_utc_now() - timedelta(minutes=LOCK_MINUTES))
    row = _row_to_dict(
        db.fetch_one(
            "SELECT COUNT(*) AS n FROM login_attempts WHERE email=? AND success=0 AND attempted_at>=?",
            (email, since),
        )
    )
    return int(row.get("n", 0)) if row else 0


def _record_attempt(email: str, success: bool) -> None:
    try:
        db.execute(
            "INSERT INTO login_attempts(email,attempted_at,success) VALUES(?,?,?)",
            (email, _utc_iso(), int(success)),
        )
    except Exception:
        pass


def login(email: str, password: str):
    email = (email or "").strip().lower()
    password = password or ""

    if not email or not password:
        return None, "Please enter both email and password."

    try:
        if _recent_failures(email) >= MAX_FAILS:
            return None, f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes."

        user = _row_to_dict(db.fetch_one("SELECT * FROM users WHERE email=?", (email,)))
        if not user:
            _record_attempt(email, False)
            return None, "Invalid email or password."

        is_active = user.get("is_active", 1)
        if is_active is None:
            is_active = 1

        if not bool(is_active):
            _record_attempt(email, False)
            return None, "This account is inactive. Please contact an administrator."

        if not verify_password(password, user.get("password_hash")):
            _record_attempt(email, False)
            return None, "Invalid email or password."

        _record_attempt(email, True)
        return user, "OK"
    except Exception as exc:
        return None, f"Sign-in error: {exc}"


def get_user(uid: int):
    """Always re-read from the DB: role/active flags are never trusted from the browser session."""
    if uid is None:
        return None
    try:
        row = db.fetch_one(
            "SELECT id,email,name,role,is_active,is_synthetic FROM users WHERE id=?",
            (uid,),
        )
        return _row_to_dict(row)
    except Exception:
        return None


def set_role(uid: int, role: str) -> None:
    if role not in ("student", "tutor", "admin"):
        raise ValueError("bad role")
    with db.session() as c:
        c.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
        if role == "student":
            c.execute("INSERT OR IGNORE INTO student_profiles(user_id) VALUES(?)", (uid,))
        elif role == "tutor":
            c.execute("INSERT OR IGNORE INTO tutor_profiles(user_id) VALUES(?)", (uid,))
