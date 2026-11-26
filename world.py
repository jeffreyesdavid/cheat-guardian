"""Synthetic MapleStory-style game world with planted cheaters.

Every event is one row:
    ts, account, device, ip, session, action, map_id, x, y, item_uid, balance, counterparty, amount

40 legitimate players (including hard edge cases) and 13 planted cheaters:
    2 speed hackers, 2 grind bots, 1 marathon bot, 2 item dupers (one dupe pair),
    1 integer-overflow exploiter, 1 real-money-trading (RMT) mule, 4 accounts on one shared device.

All data is fabricated. No real players, IPs or devices.
"""
import csv
import math
import random
from dataclasses import dataclass, asdict, fields
from typing import List

START = 1764000000.0  # fixed epoch so the world is reproducible
MESO_MAX = 2_147_483_647  # 32-bit signed max: where integer-overflow exploits land


@dataclass
class Event:
    ts: float
    account: str
    device: str
    ip: str
    session: str
    action: str
    map_id: str
    x: float
    y: float
    item_uid: str
    balance: int
    counterparty: str
    amount: int


COLUMNS = [f.name for f in fields(Event)]
CHEATERS = {
    "speed_01": "speed_hack", "speed_02": "speed_hack",
    "bot_01": "bot_cadence", "bot_02": "bot_cadence",
    "marathon_01": "marathon_session",
    "duper_01": "item_dupe", "duper_02": "item_dupe",
    "overflow_01": "integer_overflow",
    "mule_01": "rmt_funnel",
    "ring_01": "shared_device", "ring_02": "shared_device",
    "ring_03": "shared_device", "ring_04": "shared_device",
}
MAPS = ["henesys", "ellinia", "perion", "kerning", "sleepywood"]


class World:
    def __init__(self, seed: int = 24):
        self.rng = random.Random(seed)
        self.events: List[Event] = []
        self.n = 0

    def add(self, **kw):
        kw.setdefault("item_uid", "")
        kw.setdefault("counterparty", "")
        kw.setdefault("amount", 0)
        self.events.append(Event(**kw))

    def human_session(self, acct, device, ip, t, n_actions, balance, map_id=None, speed=(20, 90)):
        """Irregular human play: varied gaps, varied actions, plausible movement."""
        rng = self.rng
        map_id = map_id or rng.choice(MAPS)
        x, y = rng.uniform(0, 2000), rng.uniform(0, 600)
        sess = f"{acct}-s{int(t)}"
        for _ in range(n_actions):
            gap = rng.lognormvariate(1.2, 0.7)  # mostly a few seconds, sometimes long pauses
            t += gap
            action = rng.choices(["move", "attack", "loot", "quest", "chat", "shop"], [5, 4, 2, 1, 1, 1])[0]
            if action == "move":
                dist = rng.uniform(*speed) * gap * rng.uniform(0.3, 1.0)
                ang = rng.uniform(0, 6.283)
                x += dist * math.cos(ang)
                y += dist * math.sin(ang)
            if action == "loot":
                balance += rng.randint(50, 900)
            if action == "shop":
                balance = max(0, balance - rng.randint(100, 3000))
            self.add(ts=t, account=acct, device=device, ip=ip, session=sess, action=action,
                     map_id=map_id, x=round(x, 1), y=round(y, 1), balance=balance)
        return t, balance

    def build(self) -> List[Event]:
        rng = self.rng

        # ---- 40 legitimate players --------------------------------------
        for i in range(1, 35):  # 34 ordinary players
            acct, dev, ip = f"player_{i:02d}", f"dev-{i:03d}", f"10.20.{i}.{rng.randint(2, 250)}"
            t = START + rng.uniform(0, 3600)
            bal = rng.randint(10_000, 5_000_000)
            for _ in range(rng.randint(1, 3)):  # a few sessions with real breaks
                t, bal = self.human_session(acct, dev, ip, t, rng.randint(25, 60), bal)
                t += rng.uniform(1800, 20000)

        # edge case: legit teleport skill (fast, but an allowed action, not raw movement)
        acct, dev, ip = "player_35", "dev-035", "10.20.35.9"
        t, bal = self.human_session(acct, dev, ip, START, 30, 400_000)
        self.add(ts=t + 2, account=acct, device=dev, ip=ip, session=f"{acct}-tp", action="skill_teleport",
                 map_id="henesys", x=1900.0, y=100.0, balance=bal)

        # edge case: long but human session (11 hours with real breaks)
        acct, dev, ip = "player_36", "dev-036", "10.20.36.9"
        t = START
        bal = 900_000
        for _ in range(6):
            t, bal = self.human_session(acct, dev, ip, t, 40, bal)
            t += rng.uniform(1500, 2400)  # 25-40 minute breaks

        # edge case: siblings sharing one family PC (3 accounts, under the ring threshold)
        for k in (37, 38, 39):
            self.human_session(f"player_{k}", "dev-family", "10.20.37.4", START + k * 4000, 30, 250_000)

        # edge case: wealthy veteran with a big but normal balance and friendly trades
        acct, dev, ip = "player_40", "dev-040", "10.20.40.9"
        t, bal = self.human_session(acct, dev, ip, START, 40, 1_500_000_000)
        for friend in ("player_01", "player_02"):
            t += 60
            bal -= 2_000_000
            self.add(ts=t, account=acct, device=dev, ip=ip, session=f"{acct}-gift", action="trade_out",
                     map_id="henesys", x=0, y=0, balance=bal, counterparty=friend, amount=2_000_000)
            self.add(ts=t + 1, account=friend, device=f"dev-0{friend[-2:]}", ip="10.20.1.1",
                     session=f"{friend}-gift", action="trade_in", map_id="henesys", x=0, y=0,
                     balance=3_000_000, counterparty=acct, amount=2_000_000)

        # ---- 13 planted cheaters ----------------------------------------
        # speed hackers: normal play, then impossible jumps across the map
        for k in (1, 2):
            acct, dev, ip = f"speed_{k:02d}", f"dev-sp{k}", f"10.66.0.{k}"
            t, bal = self.human_session(acct, dev, ip, START, 30, 200_000, map_id="perion")
            for j in range(3):
                t += 0.4
                self.add(ts=t, account=acct, device=dev, ip=ip, session=f"{acct}-x", action="move",
                         map_id="perion", x=100.0 + 1800 * (j % 2), y=300.0, balance=bal)

        # grind bots: metronome timing, one action loop
        for k in (1, 2):
            acct, dev, ip = f"bot_{k:02d}", f"dev-bt{k}", f"10.66.1.{k}"
            t, bal = START + 500, 50_000
            for j in range(80):
                t += 1.5 + (0.01 if j % 2 else -0.01)
                bal += 120 if j % 4 == 3 else 0
                self.add(ts=t, account=acct, device=dev, ip=ip, session=f"{acct}-s", action=["attack", "attack", "attack", "loot"][j % 4],
                         map_id="sleepywood", x=500.0, y=200.0, balance=bal)

        # marathon bot: 20 hours, never more than 2 minutes idle
        acct, dev, ip = "marathon_01", "dev-mr1", "10.66.2.1"
        t, bal = START, 10_000
        while t < START + 20 * 3600:
            t += rng.uniform(30, 120)
            bal += 40
            self.add(ts=t, account=acct, device=dev, ip=ip, session=f"{acct}-s", action=rng.choice(["attack", "loot", "move"]),
                     map_id="ellinia", x=rng.uniform(400, 420), y=200.0, balance=bal)

        # item dupers: the same unique item appears in two inventories with no trade between them
        for k in (1, 2):
            acct, dev, ip = f"duper_{k:02d}", f"dev-dp{k}", f"10.66.3.{k}"
            t, bal = self.human_session(acct, dev, ip, START + 9000, 25, 300_000)
            self.add(ts=START + 9000 + 900 + k, account=acct, device=dev, ip=ip, session=f"{acct}-d", action="item_acquire",
                     map_id="kerning", x=0, y=0, item_uid="ITEM-ZAKUM-HELM-000777", balance=bal)

        # integer overflow: balance slams to the 32-bit max after a crafted sell
        acct, dev, ip = "overflow_01", "dev-of1", "10.66.4.1"
        t, bal = self.human_session(acct, dev, ip, START, 30, 80_000)
        self.add(ts=t + 3, account=acct, device=dev, ip=ip, session=f"{acct}-o", action="shop_sell",
                 map_id="kerning", x=0, y=0, balance=MESO_MAX, amount=MESO_MAX - bal)

        # RMT mule: many fresh accounts each push a large sum into one account
        mule, mdev, mip = "mule_01", "dev-ml1", "10.66.5.1"
        t, bal = self.human_session(mule, mdev, mip, START, 25, 20_000)
        for f in range(1, 9):
            feeder = f"feeder_{f:02d}"  # throwaway farm accounts (too new to have play history)
            t += rng.uniform(20, 90)
            bal += 40_000_000
            self.add(ts=t, account=mule, device=mdev, ip=mip, session=f"{mule}-r", action="trade_in",
                     map_id="henesys", x=0, y=0, balance=bal, counterparty=feeder, amount=40_000_000)

        # shared-device ring: 4 accounts driven from one machine
        for k in (1, 2, 3, 4):
            self.human_session(f"ring_{k:02d}", "dev-RING-9F2", "10.66.6.6", START + k * 1200, 25, 100_000)

        self.events.sort(key=lambda e: (e.account, e.ts))
        return self.events


def build_world(seed: int = 24) -> List[Event]:
    return World(seed).build()


def write_csv(events: List[Event], path: str) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for e in events:
            w.writerow(asdict(e))


if __name__ == "__main__":
    ev = build_world()
    write_csv(ev, "data/events.csv")
    print(f"wrote {len(ev)} events for {len({e.account for e in ev})} accounts to data/events.csv")
