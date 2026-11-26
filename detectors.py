"""cheat-guardian detections (Python reference implementation).

Each detector takes a list of events and returns Findings. Every finding names the rule,
the account, a severity and the evidence behind it, so an analyst can verify it before
anything happens to the account. The same seven rules live in rules/detections.sql and
rules/detections.spl.
"""
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List

# --- Thresholds (each one is a decision an analyst should be able to defend) ---
MAX_SPEED = 400.0            # units/sec; fastest legitimate movement buff is well under this
BOT_MIN_ACTIONS = 40         # don't judge rhythm on a short sample
BOT_MAX_CV = 0.05            # gap spread under 5% of the average gap = machine-regular
MARATHON_HOURS = 16.0        # continuous play with no real break
MARATHON_BREAK_SEC = 900     # a gap of 15+ minutes counts as a break
OVERFLOW_NEAR = 2_147_483_000  # within ~650 of the 32-bit max
RMT_MIN_SENDERS = 5          # distinct accounts sending to one receiver
RMT_MIN_TOTAL = 100_000_000  # total received from them
RING_MIN_ACCOUNTS = 4        # accounts on one device (families share; rings are larger)
TELEPORT_ACTIONS = {"skill_teleport"}  # allowed fast travel, not raw movement


@dataclass
class Finding:
    rule: str
    account: str
    severity: str
    evidence: str
    extra: Dict = field(default_factory=dict)


def by_account(events) -> Dict[str, list]:
    out = defaultdict(list)
    for e in events:
        out[e.account].append(e)
    for evs in out.values():
        evs.sort(key=lambda e: e.ts)
    return out


def speed_hack(events) -> List[Finding]:
    found = []
    for acct, evs in by_account(events).items():
        moves = [e for e in evs if e.action == "move"]
        peak, at = 0.0, None
        for a, b in zip(moves, moves[1:]):
            if a.map_id != b.map_id or b.session != a.session:
                continue
            dt = max(b.ts - a.ts, 0.05)
            v = math.hypot(b.x - a.x, b.y - a.y) / dt
            if v > peak:
                peak, at = v, b
        if peak > MAX_SPEED:
            found.append(Finding("speed_hack", acct, "CRITICAL",
                                 f"moved {peak:,.0f} units/s on {at.map_id} (limit {MAX_SPEED:.0f})", {"ts": at.ts}))
    return found


def bot_cadence(events) -> List[Finding]:
    found = []
    for acct, evs in by_account(events).items():
        if len(evs) < BOT_MIN_ACTIONS:
            continue
        gaps = [b.ts - a.ts for a, b in zip(evs, evs[1:]) if b.ts - a.ts < MARATHON_BREAK_SEC]
        if len(gaps) < BOT_MIN_ACTIONS - 1:
            continue
        cv = statistics.pstdev(gaps) / statistics.mean(gaps)
        if cv < BOT_MAX_CV:
            found.append(Finding("bot_cadence", acct, "HIGH",
                                 f"{len(gaps)} actions with timing spread {cv:.3f} (human players vary far more)"))
    return found


def marathon_session(events) -> List[Finding]:
    found = []
    for acct, evs in by_account(events).items():
        start = evs[0].ts
        longest = 0.0
        for a, b in zip(evs, evs[1:]):
            if b.ts - a.ts >= MARATHON_BREAK_SEC:
                start = b.ts
            longest = max(longest, b.ts - start)
        hours = longest / 3600
        if hours >= MARATHON_HOURS:
            found.append(Finding("marathon_session", acct, "HIGH",
                                 f"{hours:.1f} hours of continuous play without a 15-minute break"))
    return found


def item_dupe(events) -> List[Finding]:
    holders = defaultdict(set)
    for e in events:
        if e.item_uid and e.action in ("item_acquire", "craft", "loot"):
            holders[e.item_uid].add(e.account)
    found = []
    for uid, accts in holders.items():
        if len(accts) > 1:
            for a in sorted(accts):
                found.append(Finding("item_dupe", a, "CRITICAL",
                                     f"unique item {uid} also held by {', '.join(sorted(accts - {a}))} with no trade"))
    return found


def integer_overflow(events) -> List[Finding]:
    found = []
    for acct, evs in by_account(events).items():
        hit = next((e for e in evs if e.balance >= OVERFLOW_NEAR or e.balance < 0), None)
        if hit:
            found.append(Finding("integer_overflow", acct, "CRITICAL",
                                 f"balance hit {hit.balance:,} after '{hit.action}' (32-bit limit is 2,147,483,647)"))
    return found


def rmt_funnel(events) -> List[Finding]:
    senders, total = defaultdict(set), defaultdict(int)
    for e in events:
        if e.action == "trade_in" and e.counterparty:
            senders[e.account].add(e.counterparty)
            total[e.account] += e.amount
    found = []
    for acct, s in senders.items():
        if len(s) >= RMT_MIN_SENDERS and total[acct] >= RMT_MIN_TOTAL:
            found.append(Finding("rmt_funnel", acct, "HIGH",
                                 f"received {total[acct]:,} mesos from {len(s)} different accounts"))
    return found


def shared_device(events) -> List[Finding]:
    on_device = defaultdict(set)
    for e in events:
        on_device[e.device].add(e.account)
    found = []
    for dev, accts in on_device.items():
        if len(accts) >= RING_MIN_ACCOUNTS:
            for a in sorted(accts):
                found.append(Finding("shared_device", a, "HIGH",
                                     f"device {dev} drives {len(accts)} accounts"))
    return found


DETECTORS = [speed_hack, bot_cadence, marathon_session, item_dupe, integer_overflow, rmt_funnel, shared_device]


def run_all(events) -> List[Finding]:
    out = []
    for d in DETECTORS:
        out.extend(d(events))
    return out
