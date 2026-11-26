"""cheat-guardian tests. Run from the repo root: python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import detectors as d  # noqa: E402
from review_queue import ReviewQueue  # noqa: E402
from sql_runner import run_sql_by_rule  # noqa: E402
from world import CHEATERS, Event, build_world  # noqa: E402

EVENTS = build_world()


def ev(acct="a", ts=0.0, action="move", x=0.0, y=0.0, device="dev", session="s", map_id="m",
       item_uid="", balance=1000, counterparty="", amount=0):
    return Event(ts, acct, device, "10.0.0.1", session, action, map_id, x, y, item_uid, balance, counterparty, amount)


def flagged(rule):
    return {f.account for f in getattr(d, rule)(EVENTS)}


class TestWorld(unittest.TestCase):
    def test_world_has_13_cheaters_and_40_legit_players(self):
        accounts = {e.account for e in EVENTS}
        self.assertEqual(len(set(CHEATERS) & accounts), 13)
        self.assertEqual(len(accounts - set(CHEATERS)), 40)


class TestEachRuleCatchesItsCheaters(unittest.TestCase):
    def test_every_rule_catches_exactly_its_planted_accounts(self):
        for rule in {r for r in CHEATERS.values()}:
            expected = {a for a, r in CHEATERS.items() if r == rule}
            self.assertEqual(flagged(rule), expected, rule)

    def test_all_13_caught_zero_false_positives(self):
        hits = {f.account for f in d.run_all(EVENTS)}
        self.assertEqual(hits, set(CHEATERS))


class TestEdgeCasesStayClean(unittest.TestCase):
    def test_teleport_skill_is_not_a_speed_hack(self):
        self.assertNotIn("player_35", flagged("speed_hack"))

    def test_long_session_with_real_breaks_is_not_a_marathon(self):
        self.assertNotIn("player_36", flagged("marathon_session"))

    def test_family_pc_with_three_accounts_is_not_a_ring(self):
        self.assertTrue({"player_37", "player_38", "player_39"}.isdisjoint(flagged("shared_device")))

    def test_wealthy_veteran_is_not_an_overflow(self):
        self.assertNotIn("player_40", flagged("integer_overflow"))

    def test_friendly_gifts_are_not_rmt(self):
        self.assertTrue({"player_01", "player_02"}.isdisjoint(flagged("rmt_funnel")))


class TestRuleBoundaries(unittest.TestCase):
    def test_speed_ignores_map_change(self):
        events = [ev(ts=0, x=0, map_id="a"), ev(ts=0.5, x=5000, map_id="b")]
        self.assertEqual(d.speed_hack(events), [])

    def test_bot_needs_enough_actions(self):
        events = [ev(ts=i * 1.5) for i in range(20)]  # perfectly regular but too short to judge
        self.assertEqual(d.bot_cadence(events), [])

    def test_negative_balance_counts_as_overflow(self):
        self.assertEqual(len(d.integer_overflow([ev(balance=-5)])), 1)

    def test_rmt_needs_volume_not_just_senders(self):
        events = [ev(action="trade_in", counterparty=f"f{i}", amount=1000) for i in range(6)]
        self.assertEqual(d.rmt_funnel(events), [])

    def test_break_resets_marathon_clock(self):
        # 10 h of play, a 20-minute break, then 10 h more: 20 h total but never 16 h straight
        events = [ev(ts=t) for t in range(0, 36000, 60)]
        events += [ev(ts=t) for t in range(37200, 73200, 60)]
        self.assertEqual(d.marathon_session(events), [])

    def test_world_is_reproducible(self):
        a, b = build_world(), build_world()
        self.assertEqual([(e.account, e.ts) for e in a][:200], [(e.account, e.ts) for e in b][:200])

    def test_item_dupe_flags_both_holders(self):
        events = [ev(acct="x", action="item_acquire", item_uid="U1"), ev(acct="y", action="item_acquire", item_uid="U1")]
        self.assertEqual({f.account for f in d.item_dupe(events)}, {"x", "y"})


class TestReviewQueue(unittest.TestCase):
    def setUp(self):
        self.q = ReviewQueue()
        self.q.submit(d.run_all(EVENTS))

    def test_nothing_actioned_without_approval(self):
        self.assertEqual(self.q.actioned_accounts(), [])
        self.assertEqual(len(self.q.pending()), 13)

    def test_critical_cases_reviewed_first(self):
        first = self.q.pending()[0]
        self.assertEqual(first.severity, "CRITICAL")

    def test_decisions_require_analyst_and_reason(self):
        with self.assertRaises(ValueError):
            self.q.approve("speed_01", analyst="", action="suspend")
        with self.assertRaises(ValueError):
            self.q.reject("ring_01", analyst="jd", reason="")
        self.q.approve("speed_01", analyst="jd", action="7-day suspension")
        self.q.reject("ring_01", analyst="jd", reason="verified internet cafe")
        self.assertEqual(self.q.actioned_accounts(), ["speed_01"])


class TestSqlParity(unittest.TestCase):
    def test_sql_rules_match_python_rule_by_rule(self):
        sql = run_sql_by_rule(EVENTS)
        for rule in {r for r in CHEATERS.values()}:
            self.assertEqual(sql.get(rule, set()), flagged(rule), rule)


if __name__ == "__main__":
    unittest.main()
