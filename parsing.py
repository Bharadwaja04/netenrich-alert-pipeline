"""Check and clean one incoming alert. No database or web code here."""
from datetime import datetime, timezone

from config import REQUIRED_FIELDS, SEVERITIES


def clean_alert(raw):
    """Return (alert, None) if usable, or (None, reason) if rejected."""
    if not isinstance(raw, dict):
        return None, "alert is not a JSON object"

    alert = {}
    for field in REQUIRED_FIELDS:
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            return None, f"missing or empty field: {field}"
        alert[field] = value.strip()

    alert["severity"] = alert["severity"].lower()
    if alert["severity"] not in SEVERITIES:
        return None, f"unknown severity: {alert['severity']}"

    alert["message"] = str(raw.get("message") or "")
    now = datetime.now(timezone.utc).isoformat()
    alert["timestamp"] = str(raw.get("timestamp") or now)
    return alert, None
