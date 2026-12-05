import pytest

import store


def alert(alert_id, severity="warning", customer="cust-1"):
    return {"alert_id": alert_id, "customer_id": customer, "source": "web-1",
            "check": "cpu", "severity": severity}


@pytest.fixture
def db(tmp_path):
    return store.connect(tmp_path / "test.db")


def count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_repeats_are_all_stored_but_notify_once(db):
    result = store.save_batch(db, [alert(f"a-{i}") for i in range(1000)])
    assert result["accepted"] == 1000
    assert count(db, "alerts") == 1000
    assert count(db, "notifications") == 1


def test_resend_is_stored_once(db):
    store.save_batch(db, [alert("a-1")])
    assert store.save_batch(db, [alert("a-1")])["duplicates"] == 1
    assert count(db, "alerts") == 1


def test_same_alert_id_from_two_customers_is_not_a_duplicate(db):
    result = store.save_batch(db, [alert("a-1"), alert("a-1", customer="cust-2")])
    assert result["accepted"] == 2


def test_notify_again_only_when_severity_rises(db):
    store.save_batch(db, [alert("1"), alert("2", "critical"), alert("3", "info"),
                          alert("4", "critical")])
    assert count(db, "notifications") == 2


def test_bad_alert_is_recorded_and_others_are_saved(db):
    result = store.save_batch(db, [alert("1"), {"alert_id": "2"}, None, alert("3")])
    assert result["accepted"] == 2
    assert count(db, "rejected") == 2


def test_failure_in_the_middle_saves_nothing(db, monkeypatch):
    def crash(db, alert, now):
        raise RuntimeError("crash")

    monkeypatch.setattr(store, "update_problem", crash)
    with pytest.raises(RuntimeError):
        store.save_batch(db, [alert("1")])
    assert count(db, "alerts") == 0


def test_resent_bad_alert_is_recorded_once(db):
    store.save_batch(db, [{"alert_id": "2"}])
    store.save_batch(db, [{"alert_id": "2"}])
    assert count(db, "rejected") == 1
