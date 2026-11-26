"""cheat-guardian: run every detection on the synthetic world and print the review queue.

    python3 cheat_guardian.py            # Python detections + review queue
    python3 cheat_guardian.py --sql      # also run rules/detections.sql and compare
"""
import sys

from detectors import run_all
from review_queue import ReviewQueue
from world import CHEATERS, build_world


def score(cases, events):
    accounts = {e.account for e in events}
    flagged = set(cases)
    bad = set(CHEATERS)
    tp, fp, fn = len(flagged & bad), len(flagged - bad), len(bad - flagged)
    return len(accounts), tp, fp, fn


def main() -> None:
    events = build_world()
    queue = ReviewQueue()
    queue.submit(run_all(events))
    n, tp, fp, fn = score(queue.cases, events)

    print("CHEAT-GUARDIAN | MMORPG CHEAT & FRAUD REVIEW QUEUE")
    print("=" * 64)
    print(f"Events: {len(events):,} | Accounts: {n} | Cheaters caught: {tp}/{tp + fn} | False positives: {fp}")
    print("No account is actioned without analyst approval.")
    print("-" * 64)
    for c in queue.pending():
        print(f"[{c.severity}] {c.account}")
        for f in c.findings:
            print(f"    {f.rule}: {f.evidence}")
        print(f"    suggested: {'; '.join(c.suggested_actions)}")

    if "--sql" in sys.argv:
        from sql_runner import run_sql
        sql_accounts = run_sql(events)
        same = sql_accounts == set(queue.cases)
        print("-" * 64)
        print(f"SQL rules flagged {len(sql_accounts)} accounts; matches Python: {'yes' if same else 'NO'}")


if __name__ == "__main__":
    main()
