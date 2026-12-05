# Architecture

## Components and data flow (what is built)

```mermaid
flowchart TD
    S[simulate.py<br/>sends batches on a simulated clock] --> SB[store.save_batch<br/>one transaction per batch]
    SB --> P[parsing.clean_alert<br/>validate and clean]
    P -->|bad| R[(rejected<br/>reason + raw)]
    P -->|good| A[(alerts<br/>every accepted alert)]
    A -->|new, not a resend| PR[(problems<br/>one row per fingerprint)]
    PR -->|new problem or severity rose| N[(notifications<br/>waiting queue)]
    N --> D[dispatcher.send_next<br/>most urgent, then next customer]
    D --> NT[notify<br/>stub: sends nothing]
    NT -->|after success| N
    A --> RP[report.py<br/>pandas summary]
    R --> RP
    N --> RP
```

## One alert, step by step

```mermaid
sequenceDiagram
    participant Sender
    participant Store as store.py
    participant DB as SQLite
    participant Disp as dispatcher.py
    Sender->>Store: batch of alerts
    Store->>DB: BEGIN
    Store->>DB: insert alerts, update problems, queue notifications
    Store->>DB: COMMIT
    Store-->>Sender: accepted, duplicates, rejected
    Disp->>DB: pick the next ready notification
    Disp->>Disp: notify()
    Disp->>DB: mark as sent
```

## Files

| File | Job | Key function |
|---|---|---|
| config.py | Constants | - |
| parsing.py | Validate and clean one alert | clean_alert |
| store.py | Save, deduplicate, group | save_batch, queue_notification |
| dispatcher.py | Priority and turns | send_next |
| simulate.py | Replay the burst | run |
| report.py | Summary after a run | show |
| fairness.py | Turns against first-in-first-out | run |

## Tables

| Table | Key | Purpose |
|---|---|---|
| alerts | (customer_id, alert_id) | Every accepted alert |
| rejected | raw | Bad input and why |
| problems | (customer_id, source, check_name) | Worst severity seen and count |
| notifications | id | Queue: waiting while `sent` is empty |

## Planned, not built

HTTP API in front of save_batch, a real notifier, a message broker, several workers.
