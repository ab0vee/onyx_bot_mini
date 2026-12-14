import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 3


class RecentLeadError(Exception):
    """A different request was submitted within the last minute."""


SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY,
    submission_key TEXT NOT NULL UNIQUE,
    client_id INTEGER NOT NULL,
    client_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    car TEXT NOT NULL,
    service TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'working', 'agreed', 'unreachable')),
    assignee_id INTEGER,
    assignee_name TEXT,
    client_username TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    cancelled_at TEXT
);
CREATE TABLE IF NOT EXISTS lead_photos (
    lead_id INTEGER PRIMARY KEY REFERENCES leads(id) ON DELETE CASCADE,
    jpeg BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
    lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    admin_id INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt INTEGER NOT NULL DEFAULT 0,
    sent_at TEXT,
    failed_at TEXT,
    event TEXT NOT NULL DEFAULT 'new',
    PRIMARY KEY (lead_id, admin_id)
);
CREATE TABLE IF NOT EXISTS admin_onboarding (
    admin_id INTEGER PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS deleted_lead_numbers (id INTEGER PRIMARY KEY);
"""

INDEXES = (
    """CREATE INDEX IF NOT EXISTS notifications_pending
       ON notifications(next_attempt) WHERE sent_at IS NULL AND failed_at IS NULL""",
    "CREATE INDEX IF NOT EXISTS leads_client ON leads(client_id, created_at)",
)


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)
            connection.execute("BEGIN IMMEDIATE")
            self._ensure_column(connection, "leads", "client_username", "TEXT")
            self._ensure_column(connection, "leads", "completed_at", "TEXT")
            self._ensure_column(connection, "leads", "cancelled_at", "TEXT")
            self._ensure_column(connection, "notifications", "failed_at", "TEXT")
            self._ensure_column(connection, "notifications", "event", "TEXT NOT NULL DEFAULT 'new'")
            for statement in INDEXES:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @staticmethod
    def _ensure_column(connection, table, column, definition):
        columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def admin_has_seen_intro(self, admin_id: int) -> bool:
        with self.connect() as connection:
            return connection.execute(
                "SELECT 1 FROM admin_onboarding WHERE admin_id = ?", (admin_id,)
            ).fetchone() is not None

    def mark_admin_intro_seen(self, admin_id: int):
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO admin_onboarding (admin_id) VALUES (?) ON CONFLICT(admin_id) DO NOTHING",
                (admin_id,),
            )

    def create_lead(self, key, client_id, name, phone, car, service, admin_ids, *,
                    username=None, photo=None, limit_frequency=False):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute(
                "SELECT id, client_id FROM leads WHERE submission_key = ?", (key,)
            ).fetchone()
            if previous:
                if previous["client_id"] != client_id:
                    raise ValueError("Ключ заявки уже использован.")
                return previous["id"]
            if limit_frequency and self._recent(connection, client_id, 60):
                raise RecentLeadError
            inserted = connection.execute(
                """INSERT INTO leads (id, submission_key, client_id, client_name, phone, car, service, client_username)
                   VALUES (1 + MAX(COALESCE((SELECT MAX(id) FROM leads), 0),
                                   COALESCE((SELECT MAX(id) FROM deleted_lead_numbers), 0)),
                           ?, ?, ?, ?, ?, ?, ?)""",
                (key, client_id, name, phone, car, service, username),
            )
            lead_id = inserted.lastrowid
            if photo:
                connection.execute("INSERT INTO lead_photos VALUES (?, ?)", (lead_id, photo))
            connection.executemany(
                "INSERT INTO notifications (lead_id, admin_id) VALUES (?, ?)",
                ((lead_id, admin_id) for admin_id in admin_ids),
            )
            return lead_id

    def photo(self, lead_id):
        with self.connect() as connection:
            row = connection.execute("SELECT jpeg FROM lead_photos WHERE lead_id = ?", (lead_id,)).fetchone()
            return row["jpeg"] if row else None

    def client_leads(self, client_id):
        with self.connect() as connection:
            return connection.execute(
                """SELECT leads.*, lead_photos.lead_id IS NOT NULL AS has_photo
                   FROM leads LEFT JOIN lead_photos ON leads.id = lead_photos.lead_id
                   WHERE client_id = ? ORDER BY leads.id DESC""", (client_id,)
            ).fetchall()

    def cancel_lead(self, lead_id, client_id, admin_ids):
        with self.connect() as connection:
            changed = connection.execute(
                """UPDATE leads SET cancelled_at = CURRENT_TIMESTAMP
                   WHERE id = ? AND client_id = ? AND completed_at IS NULL AND cancelled_at IS NULL""",
                (lead_id, client_id),
            )
            if changed.rowcount:
                # Replace stale pending sends. A late acknowledgement for 'new' cannot clear 'cancelled'.
                connection.execute("DELETE FROM notifications WHERE lead_id = ?", (lead_id,))
                connection.executemany(
                    "INSERT INTO notifications (lead_id, admin_id, event) VALUES (?, ?, 'cancelled')",
                    ((lead_id, admin_id) for admin_id in admin_ids),
                )
            return connection.execute(
                "SELECT * FROM leads WHERE id = ? AND client_id = ?", (lead_id, client_id)
            ).fetchone()

    def lead(self, lead_id):
        with self.connect() as connection:
            return connection.execute(
                """SELECT leads.*, lead_photos.lead_id IS NOT NULL AS has_photo
                   FROM leads LEFT JOIN lead_photos ON leads.id = lead_photos.lead_id
                   WHERE leads.id = ?""", (lead_id,)
            ).fetchone()

    def leads(self, before=None):
        with self.connect() as connection:
            return connection.execute(
                """SELECT * FROM leads WHERE id < COALESCE(?, 9223372036854775807)
                   ORDER BY id DESC LIMIT 9""",
                (before,),
            ).fetchall()

    def claim(self, lead_id, admin_id, admin_name):
        with self.connect() as connection:
            return bool(connection.execute(
                """UPDATE leads SET status = 'working', assignee_id = ?, assignee_name = ?
                   WHERE id = ? AND cancelled_at IS NULL AND status IN ('new', 'unreachable')""",
                (admin_id, admin_name, lead_id),
            ).rowcount)

    def resolve(self, lead_id, admin_id, status):
        with self.connect() as connection:
            return bool(connection.execute(
                """UPDATE leads SET status = ?
                   WHERE id = ? AND assignee_id = ? AND status = 'working' AND cancelled_at IS NULL""",
                (status, lead_id, admin_id),
            ).rowcount)

    def complete_lead(self, lead_id, admin_id):
        with self.connect() as connection:
            return bool(connection.execute(
                """UPDATE leads SET completed_at = CURRENT_TIMESTAMP
                   WHERE id = ? AND assignee_id = ? AND status = 'agreed'
                     AND completed_at IS NULL AND cancelled_at IS NULL""",
                (lead_id, admin_id),
            ).rowcount)

    def delete_lead(self, lead_id):
        with self.connect() as connection:
            reserved = connection.execute(
                """INSERT INTO deleted_lead_numbers (id)
                   SELECT id FROM leads WHERE id = ?""", (lead_id,)
            )
            if not reserved.rowcount:
                return False
            connection.execute("DELETE FROM notifications WHERE lead_id = ?", (lead_id,))
            connection.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
            return True

    def has_recent_lead(self, client_id, seconds=60):
        with self.connect() as connection:
            return self._recent(connection, client_id, seconds)

    @staticmethod
    def _recent(connection, client_id, seconds):
        return connection.execute(
            """SELECT 1 FROM leads
               WHERE client_id = ? AND created_at >= datetime('now', ?) LIMIT 1""",
            (client_id, f"-{int(seconds)} seconds"),
        ).fetchone() is not None

    def due_notifications(self, admin_ids):
        if not admin_ids:
            return []
        placeholders = ", ".join("?" for _ in admin_ids)
        with self.connect() as connection:
            return connection.execute(
                f"""SELECT leads.*, notifications.admin_id, notifications.attempts, notifications.event
                    FROM notifications JOIN leads ON leads.id = notifications.lead_id
                    WHERE sent_at IS NULL AND failed_at IS NULL AND next_attempt <= ?
                      AND admin_id IN ({placeholders})
                    ORDER BY next_attempt, lead_id LIMIT 20""",
                (int(time.time()), *admin_ids),
            ).fetchall()

    def notification_sent(self, lead_id, admin_id, event="new"):
        with self.connect() as connection:
            connection.execute(
                """UPDATE notifications SET sent_at = CURRENT_TIMESTAMP
                   WHERE lead_id = ? AND admin_id = ? AND event = ? AND failed_at IS NULL""",
                (lead_id, admin_id, event),
            )

    def notification_retry(self, lead_id, admin_id, delay, event="new"):
        with self.connect() as connection:
            connection.execute(
                """UPDATE notifications
                   SET attempts = attempts + 1, next_attempt = ?
                   WHERE lead_id = ? AND admin_id = ? AND event = ? AND sent_at IS NULL AND failed_at IS NULL""",
                (int(time.time()) + delay, lead_id, admin_id, event),
            )

    def notification_failed(self, lead_id, admin_id, event="new"):
        with self.connect() as connection:
            connection.execute(
                """UPDATE notifications
                   SET attempts = attempts + 1, failed_at = CURRENT_TIMESTAMP
                   WHERE lead_id = ? AND admin_id = ? AND event = ? AND sent_at IS NULL""",
                (lead_id, admin_id, event),
            )
