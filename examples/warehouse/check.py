"""Read-only, fictional stock reconciliation. Integer pieces, disjoint holds."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Snapshot:
    key: tuple = ("WH1", "A1", "SKU7", "LOT9", "pcs", "owner1")
    cutoff: str = "T1"
    on_hand: int = 120
    reserved: int = 30
    blocked: int = 10
    reported_available: int = 80
    fresh: bool = True
    in_transit: bool = False


def assess(wms, erp, *, allowed, counted=None):
    if allowed is not True:
        return "DENY", None
    if not wms or not erp or not wms.key or not wms.cutoff or wms.key != erp.key:
        return "CHECK_SCOPE", None
    if len(wms.key) != 6 or not all(wms.key) or wms.key[4] != "pcs":
        return "CHECK_SCOPE", None
    if wms.cutoff != erp.cutoff or any(s.fresh is not True or s.in_transit is not False
                                       for s in (wms, erp)):
        return "WAIT_SYNC", None
    for s in (wms, erp):
        fields = s.on_hand, s.reserved, s.blocked, s.reported_available
        if any(type(n) is not int or n < 0 for n in fields):
            return "CHECK_DATA", None
        if s.on_hand - s.reserved - s.blocked != s.reported_available:
            return "CHECK_RULE", None
    if wms != erp:
        return "RECONCILE", None
    if counted is not None:
        if type(counted) is not int or counted < 0:
            return "CHECK_DATA", None
        if counted != wms.on_hand:
            return "RECOUNT", None
    return "EXPLAIN", wms.reported_available


if __name__ == "__main__":
    s = Snapshot()
    empty = replace(s, reserved=110, reported_available=0)
    cases = [
        (s, s, {}, ("EXPLAIN", 80)),
        (s, s, {"counted": 120}, ("EXPLAIN", 80)),
        (s, s, {"counted": 118}, ("RECOUNT", None)),
        (empty, empty, {}, ("EXPLAIN", 0)),
        (s, None, {}, ("CHECK_SCOPE", None)),
        (s, replace(s, key=s.key[:4]+("box", "owner1")), {}, ("CHECK_SCOPE", None)),
        (s, replace(s, key=("WH2",)+s.key[1:]), {}, ("CHECK_SCOPE", None)),
        (s, replace(s, cutoff="T0"), {}, ("WAIT_SYNC", None)),
        (replace(s, fresh=False), s, {}, ("WAIT_SYNC", None)),
        (s, replace(s, in_transit=True), {}, ("WAIT_SYNC", None)),
        (s, replace(s, reserved=None), {}, ("CHECK_DATA", None)),
        (s, replace(s, reported_available=90), {}, ("CHECK_RULE", None)),
        (s, replace(s, on_hand=118, reported_available=78), {}, ("RECONCILE", None)),
        (s, s, {"allowed": False}, ("DENY", None)),
        (s, s, {"allowed": None}, ("DENY", None)),
    ]
    for i, (w, e, options, expected) in enumerate(cases, 1):
        actual = assess(w, e, **({"allowed": True} | options))
        if actual != expected:
            raise SystemExit(f"Case {i}: {actual} != {expected}")
    print(f"{len(cases)} warehouse cases passed")
