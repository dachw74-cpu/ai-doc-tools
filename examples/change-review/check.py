"""Executable examples for a proposed review policy. No real access checks."""
import unittest
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Review:
    version: int = 2
    source: str = "policy-v3#4"
    owner: str = "sponsor"
    author: str = "analyst"
    reviewer: str = "reviewer"
    approver: str = "sponsor"
    issue_open: bool = False
    # Each tuple identifies the specific revision and source seen by the actor.
    reviewed: tuple = (2, "policy-v3#4")
    submitted: tuple = (2, "policy-v3#4")
    current_grants: frozenset = frozenset({("reviewer", "review"), ("sponsor", "accept")})


def decide(r):
    if not r.owner or not r.source or r.issue_open:
        return "CLARIFY"
    if not all((r.author, r.reviewer, r.approver)) or len({r.author, r.reviewer, r.approver}) != 3:
        return "SEPARATE_ROLES"
    if not {(r.reviewer, "review"), (r.approver, "accept")} <= r.current_grants:
        return "DENY"
    if not r.reviewed == r.submitted == (r.version, r.source):
        return "NEW_REVIEW"
    return "ELIGIBLE_FOR_DECISION"


class Policy(unittest.TestCase):
    def test_examples(self):
        cases = [
            ({}, "ELIGIBLE_FOR_DECISION"),
            (dict(owner=""), "CLARIFY"),
            (dict(source=""), "CLARIFY"),
            (dict(issue_open=True), "CLARIFY"),
            (dict(version=3), "NEW_REVIEW"),
            (dict(source="policy-v4#4"), "NEW_REVIEW"),
            (dict(submitted=(1, "policy-v3#4")), "NEW_REVIEW"),
            (dict(reviewer="analyst"), "SEPARATE_ROLES"),
            (dict(approver="analyst"), "SEPARATE_ROLES"),
            (dict(approver="reviewer"), "SEPARATE_ROLES"),
            (dict(current_grants=frozenset({("reviewer", "review")})), "DENY"),
            (dict(current_grants=frozenset({("sponsor", "accept")})), "DENY"),
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                self.assertEqual(decide(replace(Review(), **change)), expected)
        print(f"{len(cases)} policy examples passed")


if __name__ == "__main__":
    unittest.main()
