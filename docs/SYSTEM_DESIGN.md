# System design principles and edge cases

## Principles used

| Principle | Meaning | Where | Trade-off |
|---|---|---|---|
| Atomicity | All of a batch happens, or none | `with db:` in save_batch | One unexpected failure redoes the whole batch |
| Durability | Saved data survives a crash | WAL, synchronous=FULL, fullfsync=1 | Slow per commit: 266/s one at a time |
| Batching | Many alerts share one commit | save_batch | The sender waits for the whole batch |
| Idempotency | Sending twice has the effect of once | key (customer_id, alert_id), INSERT OR IGNORE | Sender must keep the same id on resend |
| Deduplication | Notify per problem, not per alert | problems table | A problem is never closed yet |
| Grouping | Many servers, one message | queue_notification | Warnings wait at least 30 s |
| Priority scheduling | Urgent work first | pick_next | Low severity can wait a long time |
| Fairness (round-robin) | Customers take turns | pick_next | The noisy customer's own backlog waits |
| At-least-once delivery | Mark sent only after sending | send_next | A message can be sent twice |
| Input validation | Bad data gets a reason | clean_alert | Sender must fix and resend |
| Indexing | Find the next item without scanning everything | indexes pending and grouping | Extra work on each write |
| Separation of concerns | Parsing, storage, dispatch, report are separate | one file each | - |

Not used: caching, load balancing, replicas, sharding, a message broker.

## Edge cases

Status: **tested** (a test or measured run), **by design** (follows from the code, not
tested), **partial**, **open** (not solved).

### No alert lost
| Case | How it is handled | Status |
|---|---|---|
| Failure in the middle of saving | Transaction rolls back; sender resends | tested (raised error, not a killed process) |
| Saved, but the reply is lost | Resend is ignored as a duplicate | tested |
| Failure while sending a notification | It stays waiting | tested (raised error) |
| Null, blank, wrong type, unknown severity | Rejected with a reason and recorded | tested |
| Same alert_id from two customers | Both kept | tested |
| Disk full | The commit fails and nothing is half saved | by design |

### Engineers not flooded
| Case | How it is handled | Status |
|---|---|---|
| Same alert thousands of times | One notification | tested |
| Same check on hundreds of servers | One grouped warning | tested |
| Problem gets more severe | New notification | tested |
| New critical hidden in a group | Critical never groups | tested |
| Many different checks, one root cause | Only the same check groups; no inhibition | partial |
| Flapping (fires, recovers, fires) | Stays silent because problems never close, which also hides a real recurrence | open |

### Critical within 30 s
| Case | How it is handled | Status |
|---|---|---|
| Critical behind many warnings | Picked first | tested |
| Thousands of distinct criticals at once | Limited by the notifier rate | open |
| Notifier slow or down | Nothing is marked sent; no timeout or retry, and an error stops the loop | partial |
| Engineer never acknowledges | No escalation | open |

### One customer does not slow others
| Case | How it is handled | Status |
|---|---|---|
| One customer floods the send queue | Turns: worst quiet delay 2.1 s against 202.0 s first-in-first-out | tested (fairness.py) |
| Several customers burst together | Same turns | by design |
| One customer floods the saving step | All batches share one writer; no per-customer limit | open |

## Scaling: what breaks first

1. The notifier (assumed 10 sends a second).
2. The single SQLite writer, if load grows far past the measured batch rate.
3. One machine: no failover.

Next steps: per-customer rate limits at intake, a message broker, several workers, and a
server database.
