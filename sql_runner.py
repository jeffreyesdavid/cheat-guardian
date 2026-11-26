"""Run rules/detections.sql against the synthetic world in SQLite and collect flagged accounts."""
import os
import sqlite3
from dataclasses import astuple
from typing import Dict, Set

from world import COLUMNS

RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules", "detections.sql")


def load(events) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(f"CREATE TABLE events ({', '.join(COLUMNS)})")
    conn.executemany(f"INSERT INTO events VALUES ({', '.join('?' * len(COLUMNS))})", [astuple(e) for e in events])
    return conn


def queries():
    text = open(RULES, encoding="utf-8").read()
    body = "\n".join(l for l in text.splitlines() if not l.strip().startswith("--"))
    return [q.strip() for q in body.split(";") if q.strip()]


def run_sql_by_rule(events) -> Dict[str, Set[str]]:
    conn = load(events)
    out: Dict[str, Set[str]] = {}
    for q in queries():
        for rule, account, _evidence in conn.execute(q):
            out.setdefault(rule, set()).add(account)
    return out


def run_sql(events) -> Set[str]:
    return set().union(*run_sql_by_rule(events).values())
