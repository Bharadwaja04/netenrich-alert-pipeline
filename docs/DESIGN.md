# Design: alert ingestion and notification (Q3)

Status: APPROVED at 15:00. Pandas is used only for the after-run report.

## Flow

```
simulator -> save_batch (batch) -> validate -> SAVE in SQLite (one commit) -> reply
                                        |              |
                                        |              +-> dedup by fingerprint -> notification queue
                                        +-> rejected table (with reason)
worker: pick critical first, take turns between customers -> notifier (prints to log)
report (pandas): reads SQLite after a run -> counts and delays
```

## API (planned, NOT built)

`POST /alerts` with a JSON list. Fields: alert_id, customer_id, source, check, severity
(critical | warning | info), message, timestamp.

- 200: `{"accepted": n, "duplicates": n, "rejected": [{"index": i, "reason": "..."}]}`
- 422: body is not a JSON list
- 503: could not save; the sender must retry (safe, because alert_id is unique)

`GET /health` returns `{"status": "ok"}`.

## Data cleaning rules (assumptions)

- Missing or empty required field: reject with a reason, store in `rejected`, count it.
- Missing message: use an empty string.
- Missing timestamp: use the time we received it.
- Unknown extra fields: ignored for decisions, kept in the raw payload.
- Accepted alerts are never deleted. Deduplication affects notifications only.

## Guarantees

| Requirement | Mechanism | Test that proves it |
|---|---|---|
| No alert lost | Reply only after commit; unique alert_id | sent = stored + duplicates + rejected |
| Engineers not flooded | One notification per fingerprint; again if severity rises | 1000 repeats give 1 notification |
| Critical within 30 s | Critical queue served first | max critical delay during the burst |
| No customer slows others | One queue per customer, served in turns | quiet customer's delay during another's burst |

Fingerprint = customer_id + source + check.

Grouping: a non-critical notification waits 30 s; further servers with the same customer,
check and severity are counted into it. Critical notifications never wait or group.

## Scaling: measured on this Mac, 5000 inserts of 200-byte rows

| SQLite setting | one commit per alert |
|---|---|
| synchronous=FULL | 15262 /s |
| synchronous=FULL + fullfsync=1 (flushes the drive cache) | 266 /s |

The burst needs about 667 alerts/s. With real power-loss safety, one commit per alert is
too slow, so we commit one transaction per batch. Measured with fullfsync=1, 20000 alerts through
save_batch: batch of 100 = 17753 /s, batch of 500 = 48559 /s (before grouping was added).

## Approaches considered

- SQLite + FastAPI (chosen): saves to disk, nothing to install; one writer, one machine.
- RabbitMQ: built-in priorities and acknowledgements; a broker to run and learn.
- Kafka: very high volume and replay; heaviest setup.
