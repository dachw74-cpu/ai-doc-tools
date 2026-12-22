"""Offline decision examples. No network, credentials, inference or quota debit."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Route:
    name: str
    internal: bool
    approved: bool = True
    healthy: bool = True
    qualified: bool = True
    budget_ok: bool = True
    available_tokens: int | None = 2000


def choose(routes, *, allowed, scope, tokens, pending=False):
    if pending:
        return "RECONCILE"
    if scope not in ("INTERNAL", "EXPORT_APPROVED") or type(tokens) is not int or tokens <= 0:
        return "HOLD"
    for r in routes:
        if r.name not in allowed or (scope == "INTERNAL" and r.internal is not True):
            continue
        if not all(v is True for v in (r.approved, r.healthy, r.qualified, r.budget_ok)):
            continue
        if type(r.available_tokens) is int and r.available_tokens >= tokens:
            return r.name
    return "HOLD"


if __name__ == "__main__":
    local = Route("local", True)
    api = Route("api", False)
    down = replace(local, healthy=False)
    defaults = dict(allowed={"local", "api"}, scope="EXPORT_APPROVED", tokens=2000)
    cases = [
        ([api], {}, "api"),
        ([local], dict(scope="INTERNAL"), "local"),
        ([local, api], {}, "local"),
        ([api, local], dict(scope="INTERNAL"), "local"),
        ([down, api], dict(scope="INTERNAL"), "HOLD"),
        ([down, api], {}, "api"),
        ([down, api], dict(allowed={"local"}), "HOLD"),
        ([replace(api, available_tokens=None)], {}, "HOLD"),
        ([replace(api, available_tokens=1999)], {}, "HOLD"),
        ([replace(api, budget_ok=False)], {}, "HOLD"),
        ([replace(api, approved=False)], {}, "HOLD"),
        ([replace(local, qualified=False)], {}, "HOLD"),
        ([local, api], dict(pending=True), "RECONCILE"),
        ([api], dict(scope="UNKNOWN"), "HOLD"),
        ([local], dict(tokens=0), "HOLD"),
    ]
    for n, (routes, changes, expected) in enumerate(cases, 1):
        actual = choose(routes, **(defaults | changes))
        if actual != expected:
            raise SystemExit(f"Case {n}: {actual} != {expected}")
    print(f"{len(cases)} routing examples passed")
