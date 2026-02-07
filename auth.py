import hashlib
from database import get_connection
from datetime import datetime

# -----------------------------
# PASSWORD HASHING
# -----------------------------
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

# -----------------------------
# SIGN UP
# -----------------------------
def signup(username: str, password: str) -> bool:
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO users (username, password, created_at)
            VALUES (?, ?, ?)
            """,
            (username, hash_password(password), datetime.now().isoformat())
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()

# -----------------------------
# LOGIN
# -----------------------------
def login(username: str, password: str):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT id FROM users
        WHERE username = ? AND password = ?
        """,
        (username, hash_password(password))
    )

    user = cur.fetchone()
    conn.close()

    return user[0] if user else None
