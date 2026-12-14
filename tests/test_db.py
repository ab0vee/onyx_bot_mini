import sqlite3

from bot.db import Database


def make_db(tmp_path):
    db = Database(tmp_path / "onyx.sqlite3")
    db.initialize()
    return db


def create_lead(db, key="lead-key", client_id=100, admins=(10,)):
    return db.create_lead(
        key,
        client_id,
        "Иван Петров",
        "+79001234567",
        "Toyota Camry",
        "Полировка",
        admins,
        username="ivan",
    )


def test_create_lead_is_idempotent(tmp_path):
    db = make_db(tmp_path)
    first = create_lead(db)
    second = create_lead(db)

    assert first == second
    assert db.lead(first)["client_name"] == "Иван Петров"
    assert len(db.due_notifications((10,))) == 1


def test_claim_resolve_and_complete(tmp_path):
    db = make_db(tmp_path)
    lead_id = create_lead(db)

    assert db.claim(lead_id, 10, "Админ")
    assert not db.claim(lead_id, 11, "Другой админ")
    assert not db.resolve(lead_id, 11, "agreed")
    assert db.resolve(lead_id, 10, "agreed")
    assert db.complete_lead(lead_id, 10)
    assert db.lead(lead_id)["completed_at"] is not None
    assert not db.complete_lead(lead_id, 10)


def test_delete_lead_reserves_number_and_removes_notifications(tmp_path):
    db = make_db(tmp_path)
    first = create_lead(db)
    assert db.delete_lead(first)
    assert db.lead(first) is None
    assert db.due_notifications((10,)) == []

    second = create_lead(db, key="second")
    assert second > first


def test_notification_failure_stops_retries(tmp_path):
    db = make_db(tmp_path)
    lead_id = create_lead(db)

    assert db.due_notifications((10,))
    db.notification_failed(lead_id, 10)
    assert db.due_notifications((10,)) == []


def test_recent_lead_is_detected_per_client(tmp_path):
    db = make_db(tmp_path)
    create_lead(db, client_id=100)

    assert db.has_recent_lead(100)
    assert not db.has_recent_lead(101)


def test_initialize_migrates_legacy_schema(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE leads (
            id INTEGER PRIMARY KEY,
            submission_key TEXT NOT NULL UNIQUE,
            client_id INTEGER NOT NULL,
            client_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            car TEXT NOT NULL,
            service TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',
            assignee_id INTEGER,
            assignee_name TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE notifications (
            lead_id INTEGER NOT NULL REFERENCES leads(id),
            admin_id INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt INTEGER NOT NULL DEFAULT 0,
            sent_at TEXT,
            PRIMARY KEY (lead_id, admin_id)
        );
        CREATE TABLE admin_onboarding (admin_id INTEGER PRIMARY KEY);
        CREATE TABLE deleted_lead_numbers (id INTEGER PRIMARY KEY);
        INSERT INTO leads (id, submission_key, client_id, client_name, phone, car, service)
        VALUES (7, 'legacy', 100, 'Иван Петров', '+79001234567', 'BMW X5', 'Полировка');
        INSERT INTO notifications (lead_id, admin_id) VALUES (7, 10);
        """
    )
    connection.commit()
    connection.close()

    db = Database(path)
    db.initialize()

    with db.connect() as connection:
        lead_columns = {row["name"] for row in connection.execute("PRAGMA table_info(leads)")}
        notification_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(notifications)")
        }
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert {"client_username", "completed_at", "cancelled_at"} <= lead_columns
    assert {"failed_at", "event"} <= notification_columns
    assert version == 3
    assert db.client_leads(100)[0]["id"] == 7
    assert db.due_notifications((10,))[0]["event"] == "new"
    db.cancel_lead(7, 100, (10,))
    db.initialize()
    assert db.due_notifications((10,))[0]["event"] == "cancelled"
