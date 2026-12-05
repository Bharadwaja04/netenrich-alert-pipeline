"""Save alerts in SQLite and decide which ones need a notification."""
import json
import sqlite3
import time

from config import GROUP_WAIT_SECONDS, SEVERITIES
from parsing import clean_alert

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    customer_id TEXT, alert_id TEXT, source TEXT, check_name TEXT,
    severity TEXT, message TEXT, timestamp TEXT, received REAL, raw TEXT,
    PRIMARY KEY (customer_id, alert_id));
CREATE TABLE IF NOT EXISTS rejected (reason TEXT, raw TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS problems (
    customer_id TEXT, source TEXT, check_name TEXT, rank INTEGER, count INTEGER,
    PRIMARY KEY (customer_id, source, check_name));
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY, customer_id TEXT, source TEXT, check_name TEXT,
    rank INTEGER, servers INTEGER, created REAL, send_after REAL, sent REAL);
CREATE INDEX IF NOT EXISTS grouping ON notifications (customer_id, check_name, rank, sent);
CREATE INDEX IF NOT EXISTS pending ON notifications (sent, rank, customer_id, id);
"""


def connect(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA fullfsync=1")  # macOS: also flush the drive cache
    db.execute("PRAGMA checkpoint_fullfsync=1")
    db.executescript(SCHEMA)
    return db


def save_batch(db, raw_alerts, now=None):
    """Save a whole batch in ONE transaction: all of it is saved, or none."""
    now = time.time() if now is None else now
    result = {"accepted": 0, "duplicates": 0, "rejected": []}
    with db:
        for index, raw in enumerate(raw_alerts):
            alert, reason = clean_alert(raw)
            if alert is None:
                db.execute("INSERT OR IGNORE INTO rejected VALUES (?, ?)", (reason, json.dumps(raw)))
                result["rejected"].append({"index": index, "reason": reason})
            elif insert_alert(db, alert, raw, now):
                update_problem(db, alert, now)
                result["accepted"] += 1
            else:
                result["duplicates"] += 1
    return result


def insert_alert(db, alert, raw, now):
    """Return False if this customer already sent this alert_id."""
    cursor = db.execute(
        "INSERT OR IGNORE INTO alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (alert["customer_id"], alert["alert_id"], alert["source"], alert["check"],
         alert["severity"], alert["message"], alert["timestamp"], now,
         json.dumps(raw)))
    return cursor.rowcount == 1


def update_problem(db, alert, now):
    """Notify for a new problem, or when a known problem gets more severe."""
    key = (alert["customer_id"], alert["source"], alert["check"])
    rank = SEVERITIES.index(alert["severity"])  # 0 is the most urgent
    row = db.execute(
        "SELECT rank FROM problems WHERE customer_id=? AND source=? AND check_name=?",
        key).fetchone()
    if row is None:
        db.execute("INSERT INTO problems VALUES (?, ?, ?, ?, 1)", (*key, rank))
    else:
        db.execute(
            "UPDATE problems SET count = count + 1, rank = MIN(rank, ?) "
            "WHERE customer_id=? AND source=? AND check_name=?", (rank, *key))
    if row is None or rank < row[0]:
        queue_notification(db, key, rank, now)


def queue_notification(db, key, rank, now):
    """Critical goes alone and at once. Others join a waiting group for the same check."""
    customer_id, source, check = key
    critical = rank == 0
    if not critical:
        cursor = db.execute(
            "UPDATE notifications SET servers = servers + 1 "
            "WHERE customer_id=? AND check_name=? AND rank=? AND sent IS NULL",
            (customer_id, check, rank))
        if cursor.rowcount:
            return
    send_after = now if critical else now + GROUP_WAIT_SECONDS
    db.execute(
        "INSERT INTO notifications "
        "(customer_id, source, check_name, rank, servers, created, send_after) "
        "VALUES (?, ?, ?, ?, 1, ?, ?)", (customer_id, source, check, rank, now, send_after))
