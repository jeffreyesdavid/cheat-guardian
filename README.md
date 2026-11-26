# cheat-guardian

**MMORPG cheat and fraud detection in Python, SQL and Splunk SPL, with an analyst review queue.**

cheat-guardian finds abuse in game telemetry, explains every flag in plain English and hands each case to a human analyst. Nothing is ever actioned automatically. Part of the [Guardian series](https://github.com/jeffreyesdavid) of open-source security tools.

**Project page:** [jeffreyesdavid.github.io/cheat-guardian](https://jeffreyesdavid.github.io/cheat-guardian/)

## Results

On a synthetic MapleStory-style world of 53 accounts and 4,674 events:

| Metric | Result |
|---|---|
| Planted cheaters caught | **13 of 13** |
| Legitimate players flagged | **0 of 40**, including deliberate edge cases |
| SQL rules vs. Python rules | **Identical results, rule by rule** (verified by a test) |
| Automated tests | **19** |

## The Seven Detections

| Rule | What it catches | Signal | Severity |
|---|---|---|---|
| `speed_hack` | Movement hacks and teleports | Distance ÷ time between moves in the same session and map exceeds 400 units/s | CRITICAL |
| `bot_cadence` | Grind bots | 40+ actions whose timing spread (coefficient of variation) is under 5% | HIGH |
| `marathon_session` | Bots and account sharing | 16+ hours of play without a single 15-minute break | HIGH |
| `item_dupe` | Item duplication exploits | One unique item ID held by two accounts with no trade between them | CRITICAL |
| `integer_overflow` | Currency overflow exploits | Balance at the 32-bit ceiling (2,147,483,647) or below zero | CRITICAL |
| `rmt_funnel` | Real-money trading | 5+ distinct accounts sending 100M+ mesos into one receiver | HIGH |
| `shared_device` | Farming rings | 4+ accounts operated from one device | HIGH |

Every threshold is a deliberate, explainable decision, documented at the top of [`detectors.py`](detectors.py).

## Built to Avoid Punishing Honest Players

The world includes legitimate players designed to look suspicious:

| Edge case | Why it could be a false positive | Why it stays clean |
|---|---|---|
| Teleport skill user | Crosses the map instantly | Allowed skills are a separate action, not raw movement |
| 11-hour player | Very long playtime | Takes real 25 to 40 minute breaks |
| Three siblings on one PC | Shared device | Below the ring threshold; families share computers |
| Wealthy veteran | Huge balance, gifts to friends | Far from the overflow ceiling; two friendly gifts are not a funnel |

## One Rule, Three Languages

Detection logic should not be locked into one tool:

- [`detectors.py`](detectors.py): Python reference implementation
- [`rules/detections.sql`](rules/detections.sql): SQL using window functions and gaps-and-islands, runs on SQLite with Snowflake notes inline
- [`rules/detections.spl`](rules/detections.spl): Splunk SPL using `streamstats`, `stats` and `mvexpand`

A test runs the SQL against the same world and confirms it flags exactly the same accounts as Python for every rule. The SPL mirrors the SQL with identical thresholds; it is written for a Splunk index and is not executed in this repository.

## Analyst Review Queue

[`review_queue.py`](review_queue.py) turns findings into cases:

- One case per account, holding all of its findings and a suggested action (for example, *freeze item and trades; open rollback audit*).
- CRITICAL cases are reviewed first.
- Approving requires a named analyst and an action; rejecting requires a named analyst and a reason.
- Only approved cases are ever actioned. Detection alone never touches an account.

## Quickstart

Python 3.10+, standard library only.

```bash
python3 world.py                          # write the synthetic world to data/events.csv
python3 cheat_guardian.py                 # run detections and print the review queue
python3 cheat_guardian.py --sql           # also run the SQL rules and compare
python3 -m unittest discover -s tests -v  # 19 tests
```

Sample output:

```
CHEAT-GUARDIAN | MMORPG CHEAT & FRAUD REVIEW QUEUE
Events: 4,674 | Accounts: 53 | Cheaters caught: 13/13 | False positives: 0
No account is actioned without analyst approval.
[CRITICAL] duper_01
    item_dupe: unique item ITEM-ZAKUM-HELM-000777 also held by duper_02 with no trade
    suggested: Freeze item and trades; open rollback audit
[CRITICAL] overflow_01
    integer_overflow: balance hit 2,147,483,647 after 'shop_sell' (32-bit limit is 2,147,483,647)
[HIGH] mule_01
    rmt_funnel: received 320,000,000 mesos from 8 different accounts
```

## Limits

- All data is synthetic, so the results prove the logic, not real-world accuracy. Thresholds would be calibrated on real telemetry by measuring false-positive rates.
- Fixed-threshold rules can be evaded by adaptive cheaters, such as bots that add random timing jitter. [aegis-log-sentinel](https://github.com/jeffreyesdavid/aegis-log-sentinel) adds an unsupervised machine-learning layer for exactly that case.

## Roadmap

- **v2:** per-map speed baselines and movement path repetition
- **v3:** economy anomaly model across the whole market
- **v4:** live mode with phone alerts

## Ethics

Built for defenders. Contains detection logic only, no cheat or exploit code. All accounts, devices and IP addresses are fabricated.

## License

MIT
