"""Rank providers for one request. Pure: everything it needs arrives in `ProviderView`s.

A provider is eligible when it offers the task, has a key (or needs none), is
enabled, not cooling down, every limit the request touches has room, and the
spend kinds it would burn are allowed by the policy. Eligible providers are then
ordered by the policy's strategy.

balanced score =
    quality x health
    x (1 - 0.5 x scarcity)        scarcity: share of a bucket's remainder this call eats
    x (1 + 0.5 x expiring)        expiring: unused share of a free bucket that resets soon
    x (1 - 0.3 x relative value)  value: paid-equivalent USD this call burns vs. the priciest candidate
    x spend penalty               signup credit 0.7, real money 0.3
    + user boost
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import Cost, Limit, Provider, Request
from freescraperapi.quota.ledger import BucketSpec
from freescraperapi.store import Health
from freescraperapi.types import Candidate, RoutePolicy, Spend

ALLOWED: dict[Spend, frozenset[str]] = {
    "free_only": frozenset({"free"}),
    "allow_signup_credit": frozenset({"free", "signup_credit"}),
    "allow_paid": frozenset({"free", "signup_credit", "paid"}),
}
SPEND_PENALTY = {"free": 1.0, "signup_credit": 0.7, "paid": 0.3}
RATE_PERIODS = frozenset({"minute", "hour"})


@dataclass(frozen=True)
class LimitView:
    limit: Limit
    bucket: BucketSpec
    remaining: Decimal


@dataclass(frozen=True)
class ProviderView:
    provider: Provider
    has_key: bool
    enabled: bool
    boost: float
    cooldown: str | None
    health: Health
    limits: dict[str, LimitView]


@dataclass(frozen=True)
class Choice:
    view: ProviderView
    lines: tuple[tuple[LimitView, Decimal], ...]
    score: float
    cost_usd: Decimal
    value_usd: Decimal

    @property
    def id(self) -> str:
        return self.view.provider.spec.id


def plan(
    req: Request,
    policy: RoutePolicy,
    views: list[ProviderView],
    now: datetime,
    paid_budget_left: Decimal,
) -> tuple[list[Choice], list[Candidate]]:
    allowed = ALLOWED[policy.spend]
    drafts: list[tuple[ProviderView, tuple[tuple[LimitView, Decimal], ...], Decimal, Decimal]] = []
    candidates: list[Candidate] = []

    for view in views:
        spec = view.provider.spec
        reason = _gate(req, policy, view)
        lines: tuple[tuple[LimitView, Decimal], ...] = ()
        cost_usd = value_usd = Decimal(0)
        if reason is None:
            lines, reason = _lines(view, view.provider.estimate(req))
        if reason is None:
            cost_usd = sum((a * (lv.limit.unit_usd or 0) for lv, a in lines if lv.limit.spend == "paid"), Decimal(0))
            value_usd = sum((a * (lv.limit.unit_usd or 0) for lv, a in lines
                             if lv.limit.period not in RATE_PERIODS), Decimal(0))
            reason = _affordable(lines, allowed, spec.overage, cost_usd, policy, paid_budget_left)
        if reason:
            candidates.append(Candidate(provider=spec.id, eligible=False, reason=reason))
        else:
            drafts.append((view, lines, cost_usd, value_usd))

    top_value = max((d[3] for d in drafts), default=Decimal(0))
    choices = [
        Choice(view, lines, _score(req, policy, view, lines, value_usd, top_value, now), cost_usd, value_usd)
        for view, lines, cost_usd, value_usd in drafts
    ]
    choices.sort(key=lambda c: (-c.score, c.id))
    ranked = [Candidate(provider=c.id, eligible=True, score=round(c.score, 4), cost_usd=c.cost_usd) for c in choices]
    return choices, ranked + sorted(candidates, key=lambda c: c.provider)


def _gate(req: Request, policy: RoutePolicy, view: ProviderView) -> str | None:
    spec = view.provider.spec
    if policy.provider and spec.id != policy.provider:
        return "not the requested provider"
    if policy.allow is not None and spec.id not in policy.allow:
        return "not in allow list"
    if spec.id in policy.deny:
        return "denied by policy"
    if spec.retired:
        return spec.retired
    if spec.overage == "unknown" and policy.spend != "allow_paid":  # may bill past the free tier
        return f"overage {spec.overage}: needs spend allow_paid, policy {policy.spend}"
    if not view.enabled:
        return "disabled in config"
    support = view.provider.supports(req)
    if not support.ok:
        return support.reason
    if spec.needs_key and not view.has_key:
        return "no API key"
    if view.cooldown:
        return f"cooling down: {view.cooldown}"
    return None


def _lines(view: ProviderView, costs: list[Cost]) -> tuple[tuple[tuple[LimitView, Decimal], ...], str | None]:
    lines = []
    for cost in costs:
        lv = view.limits.get(cost.limit_id)
        if lv is None:
            return (), f"estimate names unknown limit {cost.limit_id}"
        lines.append((lv, cost.amount))
    return tuple(lines), None


def _affordable(
    lines: tuple[tuple[LimitView, Decimal], ...],
    allowed: frozenset[str],
    overage: str,
    cost_usd: Decimal,
    policy: RoutePolicy,
    paid_budget_left: Decimal,
) -> str | None:
    for lv, amount in lines:
        limit = lv.limit
        if limit.spend not in allowed:
            return f"{limit.id} is {limit.spend}, policy {policy.spend}"
        margin = Decimal(0)
        if limit.spend == "free" and overage != "blocked" and limit.cap.is_finite():
            margin = (limit.cap * Decimal("0.02")).quantize(Decimal(1))
        if amount > lv.remaining - margin:
            kind = "rate limit" if limit.period in RATE_PERIODS else "quota"
            return f"{kind} {limit.id}: {lv.remaining} left, needs {amount}"
    if cost_usd > 0:
        if policy.max_cost_usd is not None and cost_usd > policy.max_cost_usd:
            return f"costs ${cost_usd}, max ${policy.max_cost_usd}"
        if cost_usd > paid_budget_left:
            return f"costs ${cost_usd}, paid budget left ${paid_budget_left}"
    return None


def _score(
    req: Request,
    policy: RoutePolicy,
    view: ProviderView,
    lines: tuple[tuple[LimitView, Decimal], ...],
    value_usd: Decimal,
    top_value: Decimal,
    now: datetime,
) -> float:
    spec = view.provider.spec
    quality = spec.quality.get(req.task, 0.5)
    health = view.health.success
    quota_lines = [(lv, a) for lv, a in lines if lv.limit.period not in RATE_PERIODS]
    penalty = min((SPEND_PENALTY[lv.limit.spend] for lv, _ in quota_lines), default=1.0)

    match policy.strategy:
        case "quality":
            base = quality * health * penalty
        case "fastest":
            latency = view.health.latency_ms or 3000.0
            base = health * penalty * 1000.0 / (1000.0 + latency)
        case "cheapest":
            relative = float(value_usd / top_value) if top_value else 0.0
            base = (1 - relative) * penalty + 0.1 * _expiring(quota_lines, now)
        case _:
            scarcity = max((float(a / lv.remaining) for lv, a in quota_lines
                            if lv.remaining.is_finite() and lv.remaining > 0), default=0.0)
            relative = float(value_usd / top_value) if top_value else 0.0
            base = (quality * health * (1 - 0.5 * scarcity) * (1 + 0.5 * _expiring(quota_lines, now))
                    * (1 - 0.3 * relative) * penalty)
    return base + view.boost


def _expiring(lines: list[tuple[LimitView, Decimal]], now: datetime) -> float:
    """Highest share of a recurring free bucket that is still unused and about to reset."""
    best = 0.0
    for lv, _ in lines:
        limit = lv.limit
        if limit.spend != "free" or limit.period == "once" or not limit.cap.is_finite() or limit.cap <= 0:
            continue
        span = (lv.bucket.end - lv.bucket.start).total_seconds()
        elapsed = (now - lv.bucket.start).total_seconds()
        if span > 0:
            best = max(best, float(lv.remaining / limit.cap) * min(max(elapsed / span, 0.0), 1.0))
    return best
