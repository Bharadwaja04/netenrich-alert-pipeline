import time

import dispatcher
import store


def alert(alert_id, customer, severity="warning"):
    return {"alert_id": alert_id, "customer_id": customer, "source": f"s-{alert_id}",
            "check": f"c-{alert_id}", "severity": severity}


def drain(db):
    sent, last, later = [], "", time.time() + 100
    while True:
        last = dispatcher.send_next(db, last, lambda row: sent.append((row[1], row[4])), now=later)
        if last is None:
            return sent


def test_critical_goes_first_then_customers_take_turns(tmp_path):
    db = store.connect(tmp_path / "t.db")
    store.save_batch(db, [alert("1", "a"), alert("2", "a"), alert("3", "a"),
                          alert("4", "b"), alert("5", "a", "critical")])
    assert [c for c, _ in drain(db)] == ["a", "b", "a", "a", "a"]


def test_failed_send_stays_waiting(tmp_path):
    db = store.connect(tmp_path / "t.db")
    store.save_batch(db, [alert("1", "a")])

    def broken(row):
        raise ConnectionError("notifier down")

    try:
        dispatcher.send_next(db, "", broken, now=time.time() + 100)
    except ConnectionError:
        pass
    assert drain(db) == [("a", 1)]


def test_same_check_on_many_servers_becomes_one_message_after_the_wait(tmp_path):
    db = store.connect(tmp_path / "t.db")
    alerts = [{**alert(str(i), "a"), "check": "ping"} for i in range(300)]
    store.save_batch(db, alerts, now=0)
    sent = []
    assert dispatcher.send_next(db, "", sent.append, now=29) is None
    assert dispatcher.send_next(db, "", sent.append, now=30) == "a"
    assert [row[5] for row in sent] == [300]


def test_critical_is_not_grouped_and_does_not_wait(tmp_path):
    db = store.connect(tmp_path / "t.db")
    store.save_batch(db, [{**alert(str(i), "a", "critical"), "check": "ping"} for i in range(3)],
                     now=0)
    assert len(db.execute("SELECT * FROM notifications").fetchall()) == 3
    assert dispatcher.send_next(db, "", lambda row: None, now=0) == "a"
