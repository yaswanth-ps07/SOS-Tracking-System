"""
=============================================================
  SOS & Emergency Location Tracking System - Database Layer
=============================================================
"""

import sqlite3
import hashlib
import datetime
from config import DATABASE_FILE


def get_connection():
    """Return a thread-safe SQLite connection."""
    conn = sqlite3.connect(DATABASE_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = get_connection()
    cur  = conn.cursor()

    # ── Users ─────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    UNIQUE NOT NULL,
            password_hash TEXT    NOT NULL,
            full_name     TEXT,
            phone         TEXT,
            email         TEXT,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active     BOOLEAN   DEFAULT 1
        )
    """)

    # ── Emergency contacts ────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS emergency_contacts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES users(id),
            name       TEXT    NOT NULL,
            phone      TEXT    NOT NULL,
            email      TEXT,
            relation   TEXT,
            is_primary BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── Location history ──────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS location_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id),
            latitude    REAL    NOT NULL,
            longitude   REAL    NOT NULL,
            altitude    REAL,
            accuracy    REAL,
            speed       REAL,
            address     TEXT,
            timestamp   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── SOS alerts ────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sos_alerts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id),
            latitude    REAL    NOT NULL,
            longitude   REAL    NOT NULL,
            message     TEXT,
            status      TEXT    DEFAULT 'active',  -- active/resolved/cancelled
            alert_type  TEXT    DEFAULT 'sos',     -- sos/medical/fire/police
            resolved_at TIMESTAMP,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── Geofences ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS geofences (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES users(id),
            name       TEXT    NOT NULL,
            latitude   REAL    NOT NULL,
            longitude  REAL    NOT NULL,
            radius     REAL    NOT NULL DEFAULT 500,
            is_active  BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── Alert notifications log ───────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_id     INTEGER REFERENCES sos_alerts(id),
            contact_id   INTEGER REFERENCES emergency_contacts(id),
            method       TEXT,   -- sms/email/call
            status       TEXT,   -- sent/failed/pending
            sent_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()
    print("[DB] Database initialised successfully.")


# ─── Helpers ──────────────────────────────────────────────────

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def create_user(username, password, full_name="", phone="", email=""):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, phone, email) VALUES (?,?,?,?,?)",
            (username, hash_password(password), full_name, phone, email)
        )
        conn.commit()
        return True, "User created."
    except sqlite3.IntegrityError:
        return False, "Username already exists."
    finally:
        conn.close()


def authenticate_user(username, password):
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM users WHERE username=? AND password_hash=? AND is_active=1",
        (username, hash_password(password))
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def add_emergency_contact(user_id, name, phone, email="", relation="", is_primary=False):
    conn = get_connection()
    conn.execute(
        "INSERT INTO emergency_contacts (user_id, name, phone, email, relation, is_primary) VALUES (?,?,?,?,?,?)",
        (user_id, name, phone, email, relation, int(is_primary))
    )
    conn.commit()
    conn.close()


def get_emergency_contacts(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM emergency_contacts WHERE user_id=?", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_location(user_id, lat, lon, altitude=None, accuracy=None, speed=None, address=""):
    conn = get_connection()
    conn.execute(
        "INSERT INTO location_history (user_id, latitude, longitude, altitude, accuracy, speed, address) VALUES (?,?,?,?,?,?,?)",
        (user_id, lat, lon, altitude, accuracy, speed, address)
    )
    conn.commit()
    conn.close()


def get_latest_location(user_id):
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM location_history WHERE user_id=? ORDER BY timestamp DESC LIMIT 1",
        (user_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_location_history(user_id, limit=100):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM location_history WHERE user_id=? ORDER BY timestamp DESC LIMIT ?",
        (user_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_sos_alert(user_id, lat, lon, message="", alert_type="sos"):
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        "INSERT INTO sos_alerts (user_id, latitude, longitude, message, alert_type) VALUES (?,?,?,?,?)",
        (user_id, lat, lon, message, alert_type)
    )
    alert_id = cur.lastrowid
    conn.commit()
    conn.close()
    return alert_id


def resolve_sos_alert(alert_id):
    conn = get_connection()
    conn.execute(
        "UPDATE sos_alerts SET status='resolved', resolved_at=? WHERE id=?",
        (datetime.datetime.now(), alert_id)
    )
    conn.commit()
    conn.close()


def get_active_alerts(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM sos_alerts WHERE user_id=? AND status='active' ORDER BY created_at DESC",
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_alerts(user_id, limit=50):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM sos_alerts WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_geofence(user_id, name, lat, lon, radius=500):
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        "INSERT INTO geofences (user_id, name, latitude, longitude, radius) VALUES (?,?,?,?,?)",
        (user_id, name, lat, lon, radius)
    )
    gid = cur.lastrowid
    conn.commit()
    conn.close()
    return gid


def get_geofences(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM geofences WHERE user_id=? AND is_active=1", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
