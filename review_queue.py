"""Analyst review queue: detections propose, humans decide.

No account is ever actioned automatically. Each flagged account becomes one case holding
all of its findings; an analyst approves (with an action) or rejects (with a reason).
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional

SEVERITY_RANK = {"HIGH": 1, "CRITICAL": 2}
SUGGESTED = {
    "speed_hack": "Temporary suspension; pull movement and packet logs",
    "bot_cadence": "Bot review; compare against session replay",
    "marathon_session": "Bot review; check for account sharing",
    "item_dupe": "Freeze item and trades; open rollback audit",
    "integer_overflow": "Freeze account; roll back balance; escalate exploit to engineering",
    "rmt_funnel": "Freeze outgoing trades; investigate feeder accounts",
    "shared_device": "Link accounts; review for farming ring",
}


@dataclass
class Case:
    account: str
    findings: list
    status: str = "PENDING"
    decision: Optional[str] = None
    analyst: Optional[str] = None
    note: str = ""

    @property
    def severity(self) -> str:
        return max((f.severity for f in self.findings), key=SEVERITY_RANK.get)

    @property
    def suggested_actions(self) -> List[str]:
        return sorted({SUGGESTED[f.rule] for f in self.findings})


@dataclass
class ReviewQueue:
    cases: Dict[str, Case] = field(default_factory=dict)

    def submit(self, findings) -> None:
        for f in findings:
            self.cases.setdefault(f.account, Case(f.account, [])).findings.append(f)

    def pending(self) -> List[Case]:
        return sorted((c for c in self.cases.values() if c.status == "PENDING"),
                      key=lambda c: (-SEVERITY_RANK[c.severity], c.account))

    def approve(self, account: str, analyst: str, action: str) -> Case:
        if not analyst or not action:
            raise ValueError("approval needs a named analyst and an action")
        c = self.cases[account]
        c.status, c.analyst, c.decision = "APPROVED", analyst, action
        return c

    def reject(self, account: str, analyst: str, reason: str) -> Case:
        if not analyst or not reason:
            raise ValueError("rejection needs a named analyst and a reason")
        c = self.cases[account]
        c.status, c.analyst, c.note = "REJECTED", analyst, reason
        return c

    def actioned_accounts(self) -> List[str]:
        """Only accounts a human approved. Detection alone never lands here."""
        return sorted(a for a, c in self.cases.items() if c.status == "APPROVED")
