from parsing import clean_alert

GOOD = {
    "alert_id": "a-1",
    "customer_id": "cust-42",
    "source": "db-server-3",
    "check": "disk_usage",
    "severity": " CRITICAL ",
}


def test_good_alert_is_cleaned_and_gets_defaults():
    alert, reason = clean_alert(GOOD)
    assert reason is None
    assert alert["severity"] == "critical"
    assert alert["message"] == ""
    assert alert["timestamp"]


def test_null_blank_or_missing_required_field_is_rejected():
    for bad in [None, "   ", 5]:
        alert, reason = clean_alert({**GOOD, "customer_id": bad})
        assert alert is None
        assert "customer_id" in reason
    assert clean_alert({})[0] is None


def test_unknown_severity_and_non_object_are_rejected():
    assert "severity" in clean_alert({**GOOD, "severity": "urgent"})[1]
    assert clean_alert("hello")[0] is None
    assert clean_alert(None)[0] is None
