"""Choose which notification to send next: most urgent first, customers in turns."""
import time

NEXT_CUSTOMER = """
SELECT id, customer_id, source, check_name, rank, servers FROM notifications
WHERE sent IS NULL AND send_after <= ? AND rank = ? AND customer_id > ?
ORDER BY customer_id, id LIMIT 1
"""


def pick_next(db, last_customer, now):
    rank = db.execute(
        "SELECT MIN(rank) FROM notifications WHERE sent IS NULL AND send_after <= ?",
        (now,)).fetchone()[0]
    if rank is None:
        return None
    row = db.execute(NEXT_CUSTOMER, (now, rank, last_customer)).fetchone()
    # nobody after the last customer: start again from the beginning
    return row or db.execute(NEXT_CUSTOMER, (now, rank, "")).fetchone()


def send_next(db, last_customer, notify, now=None):
    """Send one notification. Return its customer, or None if nothing is waiting."""
    now = time.time() if now is None else now
    row = pick_next(db, last_customer, now)
    if row is None:
        return None
    notify(row)
    # marked only after sending: a crash in between sends it again, never loses it
    with db:
        db.execute("UPDATE notifications SET sent = ? WHERE id = ?",
                   (now, row[0]))
    return row[1]
