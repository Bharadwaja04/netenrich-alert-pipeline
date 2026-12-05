import dispatcher
import store


def alert(alert_id, customer, severity="warning"):
    return {"alert_id": alert_id, "customer_id": customer, "source": f"s-{alert_id}",
            "check": "cpu", "severity": severity}


def drain(db):
    sent, last = [], ""
    while True:
        last = dispatcher.send_next(db, last, lambda row: sent.append((row[1], row[4])))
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
        dispatcher.send_next(db, "", broken)
    except ConnectionError:
        pass
    assert drain(db) == [("a", 1)]
