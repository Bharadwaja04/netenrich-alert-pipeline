# Project report: alert ingestion and notification (Q3)

Netenrich Build Sprint, 5 December 2026. Times are IST.

## 1. The problem
A monitoring platform receives alerts from 500 customers, about 500 a minute normally. In a
major incident 200,000 arrive within 5 minutes (about 667 a second). Requirements:

1. No alert is lost.
2. On-call engineers are not flooded.
3. Critical alerts reach them within 30 seconds.
4. One customer's burst does not slow down everyone else.

Alerts arrive already made by the customers' monitoring tools. We receive, store, group and
notify; we do not watch their systems ourselves.

## 2. Why this problem
| Option | Score out of 25 (estimate) | Reason |
|---|---|---|
| Q1 mobile wallet | 21 | Smaller and safer, fewer things to show |
| Q2 food delivery | 13 | Live map and 20,000 location writes a second: too much for the time |
| **Q3 alerts (chosen)** | **23** | Clear runnable output, good room for design, close to earlier project work |

## 3. Background research
- Grouping, deduplication, inhibition and silencing:
  [Alertmanager docs](https://raw.githubusercontent.com/prometheus/alertmanager/HEAD/docs/alertmanager.md)
- Keeping a noisy customer from delaying others:
  [SQS fair queues](https://aws.amazon.com/blogs/compute/building-resilient-multi-tenant-systems-with-amazon-sqs-fair-queues)
- Broker comparison: [RabbitMQ and Kafka](https://rabbitmq.com/docs/compare/kafka)

## 4. Scope
**Built:** validation, batched saving, deduplication, grouping, critical-first sending, turns
between customers, burst simulation, summary report, fairness comparison.

**Not built:** HTTP API, real notifier, resolving problems, escalation, inhibition, silencing,
message broker, several servers.

## 5. Architecture
```
simulate.py -> store.save_batch (one transaction per batch)
                 |-> parsing.clean_alert -- bad --> rejected
                 |-> alerts          every accepted alert
                 |-> problems        one row per customer + source + check
                 '-> notifications   new or worse problem; non-critical ones group
dispatcher.send_next -> most urgent ready level, next customer -> notify() -> mark sent
report.py, fairness.py -> results
```
More diagrams: [ARCHITECTURE.md](ARCHITECTURE.md).

## 6. Decisions and reasons
| Decision | Why | Alternative not taken | Cost |
|---|---|---|---|
| Python and SQLite | Saves to disk, nothing to install, explainable | RabbitMQ, Kafka, Redis Streams | One writer, one machine |
| Save in batches | With fullfsync, one commit per alert gave 266/s; the burst needs 667/s | Weaker disk safety | Sender waits for the whole batch |
| synchronous=FULL and fullfsync=1 | An accepted alert should survive power loss | Default macOS flushing: faster, less safe | Slower commits |
| Save and queue the notification in one transaction | Otherwise a crash between them leaves a saved alert that never notifies, since the resend is a duplicate | Two commits | A failure redoes the batch |
| Key (customer_id, alert_id) | Makes resends harmless; two customers may use the same id | alert_id alone | Sender must keep the id on resend |
| Fingerprint customer + source + check | Identifies one problem | Compare message text | A changed check name is a new problem |
| Notify again only if severity rises | Repeats stay quiet, worsening does not | Notify every repeat | - |
| Group non-critical for 30 s by customer, check, severity | One message for many servers | No grouping: 3,697 messages instead of 819 | Warnings are delayed |
| Never group or delay critical | The 30 s requirement | Group everything | A critical storm floods |
| Turns between customers | Stops one burst blocking others | First in, first out | The noisy customer's backlog waits |
| Mark sent only after sending | A failure cannot lose a message | Mark before sending | A message may repeat |
| Reject bad alerts with a reason | Nothing disappears silently | Drop them | Sender must fix and resend |
| pandas only for the report | Using it to remove duplicates would delete alerts | pandas in the live path | - |
| Simulated clock | A 5 minute burst replays in seconds | Real-time run | Delays exclude processing and network |

## 7. Assumptions
Not given in the problem: the alert fields (alert_id, customer_id, source, check, severity,
optional message and timestamp); severity levels critical, warning, info, set by the sender;
senders post batches and resend without a reply; the notifier sends 10 messages a second; the
mix in the simulation (about 90% from one customer, 0.1% critical, some bad records).

## 8. How each requirement is met
| Requirement | Mechanism | Evidence | Remaining gap |
|---|---|---|---|
| No alert lost | Transaction per batch, safe flush, resends ignored | 200,000 = 199,799 stored + 201 rejected | No killed-process or power-cut test |
| Not flooded | Deduplication and grouping | 819 notifications | Still many at 10/s; problems never close |
| Critical within 30 s | No wait, sent first | 0 of 200 late (simulated) | Thousands of distinct criticals |
| No customer slows others | Turns | Worst quiet delay 2.1 s against 202.0 s | Saving has no per-customer limit |

## 9. Results
Re-run on a fresh clone at 15:42:
```
alerts generated: 200000, resent copies ignored: 3998
stored: 199799, rejected: 201, lost: 0
reason
missing or empty field: customer_id    201
notifications: 819, still unsent: 0
problems covered by these notifications: 3697
                   count  median   max
severity customer
critical noisy       183     0.0   0.0
         others       17     0.0   0.0
warning  noisy         1    87.0  87.0
         others      618    40.5  86.2
critical notifications later than 30s: 0
real run time: 8.0s

2000 noisy criticals, then 20 quiet customers
worst quiet delay, first-in-first-out: 202.0s
worst quiet delay, taking turns:       2.1s
```
14 pytest tests passed on the same clone. Delays are simulated seconds in 0.75 s steps.

Save speed measured during the sprint (before grouping was added):

| Test | Alerts a second |
|---|---|
| 5,000 single inserts, synchronous=FULL | 15,262 |
| Same with fullfsync=1 | 266 |
| 20,000 alerts, save_batch, batches of 100 | 17,753 |
| Batches of 500 | 48,559 |

## 10. Timeline (git commits)
| Time | Step |
|---|---|
| 14:35 | Instructions, prompt-log hook, AI log |
| 15:05 | Validation, tests, design |
| 15:06 | Batched saving and deduplication |
| 15:07 | Dispatcher, simulation, report; fixed double-counted rejects |
| 15:09 | Grouping and README |
| 15:10 | Prompt log |
| 15:13 | Fairness comparison |
| 15:17 | Architecture and design documents; published on GitHub |
| 15:23 | Session transcript |

The planned end was about 15:33 (an assumption). This report was written after it.

## 11. What the AI got wrong and how it was caught
| Mistake | Caught by | Fix |
|---|---|---|
| Resent bad alerts recorded twice (`lost: -2`) | The simulation's count check | Failing test, then unique raw payload |
| First log row claimed work not yet done | Advisor review | Row rewritten |
| Assumed SQLite would keep up with one commit per alert | Benchmark with fullfsync | Batched saving |
| Fairness claimed but not stressed by the burst run | Advisor review | fairness.py |
| DESIGN.md and README log out of date | Advisor review | Updated |

The advisor was consulted before the problem choice, before the design and at final review.

## 12. Process shortcuts
To save time, the dispatcher, simulator, report and grouping were written in large steps,
without the planned run-and-explain check after each piece. I asked the AI to explain them
afterwards; explaining them back myself is still to be done as Round 2 preparation. The transcript was exported once, near the end, instead of
after each phase.

## 13. With more time
HTTP API with /health and clear error codes; resolve and reopen problems; notifier timeout and
retry with backoff; escalation without acknowledgement; grouping for critical storms;
per-customer intake limits; inhibition and silencing; a message broker, several workers and a
server database.
