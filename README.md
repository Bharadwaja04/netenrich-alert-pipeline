# Alert ingestion and notification (Problem Q3)

Saves a burst of alerts in batches, notifies once per problem, sends critical alerts first and
makes customers take turns. Python and SQLite.

- [Full project report](docs/REPORT.md)
- [Architecture diagrams](docs/ARCHITECTURE.md)
- [System design principles and edge cases](docs/SYSTEM_DESIGN.md)
- [Design decisions](docs/DESIGN.md)

| File | Job |
|---|---|
| `parsing.py` | Validate and clean one alert |
| `store.py` | Save, deduplicate, group |
| `dispatcher.py` | Critical first, customers in turns |
| `simulate.py`, `report.py` | Replay the 200,000 burst and summarise it |
| `fairness.py` | Compare turns with first-in-first-out |
| `config.py` | Constants |

## 1. Problem and my scope
A monitoring platform receives alerts from 500 customers: about 500 a minute normally, and a
burst of 200,000 in 5 minutes during an outage. No alert may be lost, on-call engineers must
not be flooded, critical alerts must reach them within 30 s, and one customer's burst must not
slow the others.

Built: validation, batched durable saving, deduplication, grouping, critical-first dispatch,
turns between customers, and a burst simulation. **Not built: an HTTP API** (planned with
FastAPI) and real SMS/email sending.

Assumptions (not given in the problem):
- Alert fields: alert_id, customer_id, source, check, severity (critical, warning, info),
  optional message and timestamp.
- The sender posts batches and resends a batch if it gets no reply.
- The notifier can send 10 messages a second.
- A rejected alert is recorded with its reason. Accepted alerts are never deleted.

## 2. How to run
Python 3.12.
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python simulate.py
python fairness.py
```

## 3. Design
```
batch of alerts -> clean_alert (parsing.py) -> one SQLite transaction (store.py)
                                                 |- alerts / rejected   (every alert kept)
                                                 |- problems            (dedup by fingerprint)
                                                 '- notifications       (grouping)
dispatcher.py: most urgent first, customers in turns -> notify()
simulate.py: simulated clock -> report.py (pandas summary)
```
| Requirement | How |
|---|---|
| No alert lost | Whole batch saved in one transaction; unique (customer_id, alert_id) makes resending safe |
| Engineers not flooded | Same customer+source+check notifies once, again only if severity rises; warnings group across servers for 30 s |
| Critical within 30 s | Critical never waits or groups, and is picked first |
| No customer slows others | Within a severity level, customers take turns |
| Notifier failure | A notification is marked sent only after sending; it may repeat, but is not lost |

Why SQLite and not RabbitMQ or Kafka: it saves to disk with nothing to install, and I can
explain all of it. The price is one writer on one machine.

Pandas is used only for the after-run report. Deleting duplicate rows with it would lose alerts.

### Scaling (measured on one Mac)
| Test | Alerts per second |
|---|---|
| One commit per alert, synchronous=FULL | 15,262 |
| Same, plus fullfsync=1 (flushes the drive cache) | 266 |
| Batches of 100 with fullfsync=1, full save and dedup | 17,753 |
| Batches of 500 | 48,559 |

The burst needs about 667/s, so one commit per alert is too slow with fullfsync and batching
is required. The first two rows are 5,000 bare inserts; the last two are 20,000 alerts through
save_batch. The limit that remains is the notifier, not the database.

Caching: none. The lookups use SQLite primary keys and indexes.

## 4. Results
Real output of `python3 simulate.py`:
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
real run time: 8.1s
```
Before grouping, the same run produced 3,697 notifications (2,000 for the noisy customer).

How to read the delays: they are on a **simulated clock** that moves in 0.75 s steps. 0.0 means
"sent in the same step". They do not include processing or network time.

### Does taking turns matter?
Real output of `python3 fairness.py`:
```
2000 noisy criticals, then 20 quiet customers
worst quiet delay, first-in-first-out: 202.0s
worst quiet delay, taking turns:       2.1s
```
The 200,000 run above does not stress fairness, so this separate scenario does.
It also shows the limit: the noisy customer's own 2,000 criticals cannot all meet 30 s.

## 5. How I checked correctness
- 14 pytest tests: null, blank and wrong-type fields; resends; 1000 repeats; severity rising;
  same alert_id from two customers; a crash in the middle of a batch; notifier failure;
  critical order and customer turns; grouping.
- The simulation checks generated = stored + rejected. The first run printed `lost: -2`:
  resent bad alerts were recorded twice. I wrote a failing test, then fixed it.
- The AI consulted a reviewer model (advisor) before the problem choice, before the design and
  at final review.

## Known limits
- A problem is never closed, so if it recovers and breaks again there is no new notification.
- Critical alerts are not grouped. More than about 300 distinct critical problems at once would
  miss the 30 s target at 10 sends a second.
- A server added to an already sent group starts a new group.
- One process and one SQLite file. The turn position is kept in memory.
- Two identical malformed alerts are recorded as one rejected row: without valid fields
  they cannot be told apart.
- The group message stores one example server and a count.

## 6. What I would do with more time
FastAPI endpoint with /health and error codes; resolve and reopen problems; flapping,
inhibition and silencing; escalation if nobody acknowledges; grouping for critical storms;
notifier timeouts and retry with backoff; a message broker and several workers.

## 7. AI-use log
Full prompts are in `logs/prompts.jsonl` (the first message is not there; the hook was added after it).

| time | what I asked | what the AI gave (1 line) | how I checked | what I changed or rejected, and why |
|------|--------------|---------------------------|---------------|-------------------------------------|
| 14:34 | Save CLAUDE.md and the prompt-logging hook; read the problem sets from a photo | Saved files, set up git, consulted advisor before scoring | Ran the hook command in a temp folder; advisor consult | Advisor caught that the AI's first log row claimed a scoring and a consult that had not happened yet; row rewritten |
| 14:40 | Research monitoring platforms and alert storms for Q3 (what, why, for whom, edge cases) | Plain-language explanation and edge cases per requirement | Web search plus fetch of [Alertmanager docs](https://raw.githubusercontent.com/prometheus/alertmanager/HEAD/docs/alertmanager.md) and [SQS fair queues](https://aws.amazon.com/blogs/compute/building-resilient-multi-tenant-systems-with-amazon-sqs-fair-queues) | I chose Q3 and asked to understand the problem before any design or code |
| 14:46 | Restated the problem; asked what data arrives and what alerts to send | Graded restatement 'partly right', gave an example alert and notifications | Compared against the Q3 text in the photo | I had the platform watching company data; corrected: Q3 receives alerts that already exist. Alert fields are our assumption |
| 14:49 | Predicted storage and notifications for 1000 repeated warnings plus 1 critical | Marked it mostly wrong (store and notify were swapped); re-explained with a timeline | Worked through the example by hand | Severity order was right; learning point: store every alert, notify per problem |
| 14:52 | Second prediction (201 stored, 2 notifications); search for better frameworks | Marked numbers right, reason partly right; compared RabbitMQ, Kafka, Redis Streams, SQLite and proposed an MVP | Web search: [RabbitMQ vs Kafka](https://rabbitmq.com/docs/compare/kafka), [SQLite pragma docs](https://www.sqlite.org/pragma.html) | Search summary called NORMAL the default sync mode; it conflicts with SQLite's own advice to keep the default FULL, so we will set synchronous=FULL explicitly. Added re-notify on severity rise (my idea) |
| 14:58 | Use pandas for dedup and grouping, filter nulls, build, stress test, push to GitHub | Advisor consult before design lock; draft DESIGN.md; measured SQLite commit rate | Advisor; ran a benchmark: 15262 commits/s without fullfsync, 266/s with it (needs about 667/s) | AI's earlier guess that SQLite would handle the burst only holds with batched commits. Pushed back on dropping data: reject with a reason, never delete accepted alerts. [SQLite fullfsync](https://www.sqlite.org/pragma.html#pragma_fullfsync) |
| 15:00 | Approved the design; build step 1 (validate and clean one alert) | config.py, parsing.py and 3 tests | Ran pytest; I run it and explain it back before commit | Approved pandas only for the report; rejected alerts get a reason instead of being dropped silently |
| 15:05 | Next step with about 30 minutes left | store.py: batch save and dedup in one transaction, 6 tests | Ran pytest (9 passed) and measured batched saves: 17753/s at batch 100, 48559/s at batch 500 | I described the tests as checking duplicates; corrected: parsing tests did not. Primary key is (customer_id, alert_id) so two customers can reuse an id |
| 15:07 | Critical-first dispatcher, burst simulator, pandas report | dispatcher.py, simulate.py, report.py and tests | Ran 200k simulation: first run printed lost: -2; wrote a failing test, then fixed | AI bug: a resent bad alert was recorded twice in rejected. Made the raw payload unique there |
| 15:09 | I chose grouping warnings over building the API next | Non-critical notifications wait 30 s and merge by customer, check and severity; 2 new tests | Ran pytest (14 passed) and the 200k simulation: notifications fell from 3697 to 819 | I chose to defer FastAPI so the flooding guarantee is handled first |
| 15:10 | README, clean-clone check and secret scan | README with real output | Fresh clone with a new venv: 14 tests passed and the same simulation numbers; grep found no keys or gmail addresses | Stated in README that there is no HTTP API and that delays are simulated |
| 15:11 | Final review | Advisor: fairness was claimed but the burst never tested it; DESIGN.md and the README log were out of date | Advisor consult | Added fairness.py and fixed both documents |
| 15:13 | Prove that taking turns matters | fairness.py compares turns with first-in-first-out | Ran it: worst quiet-customer delay 202.0 s with first-in-first-out, 2.1 s with turns | The 200k run alone did not prove fairness |
| 15:13 | (process note) | To save time the AI wrote the dispatcher, simulator, report and grouping in large steps | Tests and runs | This skipped my step-by-step rule: I had not run or explained those pieces when they were committed |
| 15:17 | Make the repo public; add architecture diagrams, a design principles and edge cases document, and a proper README | docs/ARCHITECTURE.md, docs/SYSTEM_DESIGN.md, README updates | Checked claims against code and tests; secret scan before push | Edge cases are marked tested, by design, partial or open, so unsolved ones are not claimed |
| 15:42 | Write a start-to-end report with decisions and reasons, and commit | docs/REPORT.md | Fresh clone: 14 tests passed, simulation and fairness numbers matched | Report states process shortcuts and open gaps |
