"""Replay the burst on a simulated clock and print the results. Run: python3 simulate.py"""
import os
import random
import tempfile
import time

import config
import dispatcher
import report
import store


def make_alert(i):
    """Customer cust-000 is the noisy one: about 90% of the burst."""
    noisy = random.random() < 0.9
    customer = "cust-000" if noisy else f"cust-{random.randrange(1, config.CUSTOMERS):03d}"
    alert = {"alert_id": f"a-{i}", "customer_id": customer,
             "source": f"server-{random.randrange(2000 if noisy else 3)}",
             "check": "ping_failed", "severity": "warning"}
    if i % 1000 == 0:
        alert.update(severity="critical", source=f"core-{i}")
    if i % 997 == 1:
        alert["customer_id"] = None  # bad data on purpose
    return alert


def run(db, total):
    batches = [[make_alert(i) for i in range(start, min(start + config.BATCH_SIZE, total))]
               for start in range(0, total, config.BATCH_SIZE)]
    step = config.BURST_SECONDS / (config.TOTAL_ALERTS / config.BATCH_SIZE)
    clock, budget, last = 0.0, 0.0, ""
    resent = 0

    def notify(row):
        pass  # a real system would send SMS or email here

    for number, batch in enumerate(batches):
        store.save_batch(db, batch, now=clock)
        if number % 50 == 0:  # the sender missed our reply and sends the batch again
            resent += store.save_batch(db, batch, now=clock)["duplicates"]
        budget += step * config.SENDS_PER_SECOND
        while budget >= 1:
            sent_to = dispatcher.send_next(db, last, notify, now=clock)
            if sent_to is None:
                budget = 0
                break
            last, budget = sent_to, budget - 1
        clock += step

    while True:  # burst is over: drain what is still waiting
        clock += 1 / config.SENDS_PER_SECOND
        sent_to = dispatcher.send_next(db, last, notify, now=clock)
        if sent_to is not None:
            last = sent_to
        elif db.execute("SELECT COUNT(*) FROM notifications WHERE sent IS NULL").fetchone()[0] == 0:
            return resent


if __name__ == "__main__":
    random.seed(1)
    path = os.path.join(tempfile.mkdtemp(), "alerts.db")
    db = store.connect(path)
    started = time.perf_counter()
    resent = run(db, config.TOTAL_ALERTS)
    print(f"alerts generated: {config.TOTAL_ALERTS}, resent copies ignored: {resent}")
    report.show(db, config.TOTAL_ALERTS)
    print(f"real run time: {time.perf_counter() - started:.1f}s")
