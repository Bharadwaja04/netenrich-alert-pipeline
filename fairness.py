"""Do turns between customers matter? Compare with first-in-first-out. Run: python3 fairness.py"""
import os
import tempfile

import config
import dispatcher
import store

NOISY_PROBLEMS = 2000
QUIET_CUSTOMERS = 20


def critical(customer, i):
    return {"alert_id": f"{customer}-{i}", "customer_id": customer, "source": f"s-{i}",
            "check": "down", "severity": "critical"}


def send_fifo(db, now):
    row = db.execute("SELECT id, customer_id FROM notifications "
                     "WHERE sent IS NULL ORDER BY id LIMIT 1").fetchone()
    if row is None:
        return None
    with db:
        db.execute("UPDATE notifications SET sent = ? WHERE id = ?", (now, row[0]))
    return row[1]


def run(fair):
    """The noisy customer's alerts arrive first, then one from each quiet customer."""
    db = store.connect(os.path.join(tempfile.mkdtemp(), "f.db"))
    store.save_batch(db, [critical("noisy", i) for i in range(NOISY_PROBLEMS)], now=0)
    store.save_batch(db, [critical(f"quiet-{i:02d}", 0) for i in range(QUIET_CUSTOMERS)], now=0)
    clock, last = 0.0, ""
    while True:
        clock += 1 / config.SENDS_PER_SECOND
        if fair:
            last = dispatcher.send_next(db, last, lambda row: None, now=clock)
        else:
            last = send_fifo(db, clock)
        if last is None:
            break
    return db.execute("SELECT MAX(sent) FROM notifications "
                      "WHERE customer_id LIKE 'quiet%'").fetchone()[0]


if __name__ == "__main__":
    print(f"{NOISY_PROBLEMS} noisy criticals, then {QUIET_CUSTOMERS} quiet customers")
    print(f"worst quiet delay, first-in-first-out: {run(False):.1f}s")
    print(f"worst quiet delay, taking turns:       {run(True):.1f}s")
