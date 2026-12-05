"""The one core every surface (SDK, CLI, HTTP, MCP) calls.

run(): cache → plan → for each ranked provider: reserve on the ledger → call →
settle/release/uncertain → health and cooldown bookkeeping → stop on success,
on an answer that would be the same everywhere (not_found, invalid), or when the
deadline or attempt budget runs out.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
from pydantic import BaseModel, TypeAdapter

from freescraperapi import keys, registry
from freescraperapi.config import Config, load
from freescraperapi.guard import BlockedTarget, check_public_url
from freescraperapi.providers.base import CallContext, Limit, Provider, ProviderError, ProviderReply, Request
from freescraperapi.quota.ledger import BucketSpec, Denied, Ledger
from freescraperapi.quota.periods import window
from freescraperapi.routing.planner import RATE_PERIODS, Choice, LimitView, ProviderView, plan
from freescraperapi.store import Store
from freescraperapi.types import (
    Attempt, Candidate, Data, Envelope, ErrorBody, ErrorCode, ExtractData, ExtractRequest, Meta,
    Request as RequestUnion, RoutePolicy, SearchData, SearchRequest, SocialData, SocialRequest, Usage,
)

CACHE_TTL = {"extract": timedelta(minutes=30), "search": timedelta(minutes=10), "social": timedelta(minutes=5)}
BUDGET = Limit("paid_usd", "usd", Decimal(0), "month")
REQUEST_ADAPTER: TypeAdapter = TypeAdapter(RequestUnion)


class LimitStatus(BaseModel):
    provider: str
    limit_id: str
    unit: str
    spend: str
    period: str
    cap: Decimal | None
    used: Decimal
    reserved: Decimal
    remaining: Decimal | None
    resets_at: datetime | None
    observed_at: datetime | None = None


class ProviderStatus(BaseModel):
    id: str
    name: str
    tasks: list[str]
    social: list[str]
    needs_key: bool
    key: str | None
    enabled: bool
    cooldown: str | None
    verified: bool
    quality: dict[str, float]
    health: float
    latency_ms: float | None
    limits: list[LimitStatus]
    signup_url: str | None
    key_url: str | None


class Engine:
    def __init__(self, config: Config, providers: dict[str, Provider] | None = None,
                 http: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self.providers = providers if providers is not None else registry.load()
        self.ledger = Ledger(config.state_path)
        self.store = Store(config.state_path)
        self._http = http
        self._reaped_at = time.monotonic()
        self.ledger.reap(_now())

    @classmethod
    def open(cls, home: Path | None = None) -> Engine:
        return cls(load(home))

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    def close(self) -> None:
        self.ledger.close()
        self.store.close()

    @property
    def http(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(follow_redirects=True, headers={"User-Agent": "freescraperapi/0.1"})
        return self._http

    async def extract(self, url: str, policy: RoutePolicy | None = None, **kw) -> Envelope[ExtractData]:
        return await self.run(ExtractRequest(url=url, **kw), policy)

    async def search(self, query: str, policy: RoutePolicy | None = None, **kw) -> Envelope[SearchData]:
        return await self.run(SearchRequest(query=query, **kw), policy)

    async def social(self, platform: str, operation: str, target: str,
                     policy: RoutePolicy | None = None, **kw) -> Envelope[SocialData]:
        return await self.run(SocialRequest(platform=platform, operation=operation, target=target, **kw), policy)

    def parse_request(self, raw: dict) -> Request:
        return REQUEST_ADAPTER.validate_python(raw)

    def policy(self, policy: RoutePolicy | None) -> RoutePolicy:
        policy = policy or RoutePolicy()
        defaults = {k: getattr(self.config, k) for k in ("strategy", "spend") if k not in policy.model_fields_set}
        return policy.model_copy(update=defaults)

    def route(self, req: Request, policy: RoutePolicy | None = None) -> list[Candidate]:
        policy, _ = self._pin(req, self.policy(policy))
        return plan(req, policy, self._views(req, _now()), _now(), self._budget_left(_now()))[1]

    async def run(self, req: Request, policy: RoutePolicy | None = None) -> Envelope:
        started = time.monotonic()
        meta = Meta(request_id=uuid.uuid4().hex[:16])
        env = await self._run(req, self.policy(policy), meta, started)
        try:
            self.store.log_request({
                "id": meta.request_id, "at": _now().isoformat(), "task": req.task, "target": _target(req)[:200],
                "provider": env.meta.provider, "ok": env.ok, "code": env.error.code if env.error else None,
                "cached": env.meta.cached, "ms": int((time.monotonic() - started) * 1000),
                "attempts": [a.model_dump(mode="json", exclude_none=True) for a in env.meta.attempts],
                "usage": [u.model_dump(mode="json") for u in env.meta.usage],
                "cost_usd": str(env.meta.cost_usd),
            })
        except Exception:  # the activity log is a convenience; it must never fail a request
            pass
        return env

    def recent(self, limit: int = 100) -> list[dict]:
        return self.store.recent_requests(limit)

    async def _run(self, req: Request, policy: RoutePolicy, meta: Meta, started: float) -> Envelope:
        rid = meta.request_id
        self._maybe_reap()

        if isinstance(req, ExtractRequest):
            try:
                await check_public_url(str(req.url))
            except BlockedTarget as exc:
                return _fail(meta, "blocked_target", str(exc))

        try:
            policy, raw_cursor = self._pin(req, policy)
        except ValueError as exc:
            return _fail(meta, "invalid_input", str(exc))
        cache_key = _cache_key(req)
        if policy.use_cache and (hit := self.store.cache_get(cache_key, _now())) and _permits(policy, hit[0]):
            meta.cached, meta.provider = True, hit[0]
            return Envelope(ok=True, data=_data_of(req, hit[1]), meta=meta)

        now = _now()
        choices, candidates = plan(req, policy, self._views(req, now), now, self._budget_left(now))
        if policy.explain:
            meta.plan = candidates
        if not choices:
            return _fail(meta, "no_route", f"no provider can serve this request. {_reasons(candidates)}"[:2000])

        last_empty: Data | None = None
        out_of_time = False
        for choice in choices[: policy.max_attempts]:
            left = policy.deadline_ms / 1000 - (time.monotonic() - started)
            if left <= 0.1:
                out_of_time = True
                break
            outcome = await self._attempt(req, choice, rid, left, raw_cursor, meta)
            if isinstance(outcome, ProviderReply):
                if _is_empty(outcome.data):
                    last_empty = outcome.data
                    continue
                if isinstance(outcome.data, SocialData) and outcome.next_cursor:
                    outcome.data.next_cursor = _wrap_cursor(choice.id, outcome.next_cursor)
                meta.provider = choice.id
                if policy.use_cache and choice.view.provider.spec.cacheable:
                    self.store.cache_put(cache_key, choice.id, outcome.data.model_dump(mode="json"),
                                         _now(), CACHE_TTL[req.task])
                return Envelope(ok=True, data=outcome.data, meta=meta)
            if outcome in ("not_found", "invalid", "auth_pinned"):
                code: ErrorCode = "invalid_input" if outcome == "invalid" else (
                    "auth" if outcome == "auth_pinned" else "not_found")
                return _fail(meta, code, meta.attempts[-1].detail or outcome)

        if last_empty is not None:
            return Envelope(ok=True, data=last_empty, meta=meta)
        if out_of_time:
            return _fail(meta, "deadline", "deadline reached")
        return _fail(meta, "all_failed", "every provider attempt failed")

    async def _attempt(self, req: Request, choice: Choice, rid: str, left: float,
                       raw_cursor: str | None, meta: Meta) -> ProviderReply | str:
        provider, spec = choice.view.provider, choice.view.provider.spec
        budget = self._budget_bucket(_now()) if choice.cost_usd > 0 else None
        lines = [(lv.bucket, amount) for lv, amount in choice.lines]
        if budget is not None:
            lines.append((budget, choice.cost_usd))
        res = self.ledger.reserve(rid, lines, _now())
        if isinstance(res, Denied):
            meta.attempts.append(Attempt(provider=spec.id, outcome="quota_exhausted", ms=0,
                                         detail=f"reservation denied on {res.bucket}"))
            return "skipped"

        t0 = time.monotonic()
        reply: ProviderReply | None = None
        err: ProviderError | None = None
        try:
            key = keys.lookup(spec)
            ctx = CallContext(http=self.http, api_key=key[0] if key else None, timeout_s=left, cursor=raw_cursor)
            try:
                async with asyncio.timeout(left):
                    reply = await provider.call(req, ctx)
            except TimeoutError:
                err = ProviderError("uncertain", "router deadline reached during the call", charged=None)
            except ProviderError as exc:
                err = exc
            except Exception as exc:  # an adapter bug must not take the router down
                err = ProviderError("transient", f"{type(exc).__name__}: {exc}"[:300], charged=None)
        except BaseException:
            self.ledger.mark_uncertain(res)
            raise
        ms = int((time.monotonic() - t0) * 1000)
        if err is not None and err.kind == "auth" and key is None:
            # no key was sent, so this target was refused: fail over, but keep the provider for other requests
            err = ProviderError("transient", f"refused without a key: {err.detail}", charged=False)

        charged = self._charged(req, choice, reply, err)
        if err is not None and err.kind == "uncertain":
            self.ledger.mark_uncertain(res)
        elif err is not None and err.kind == "transient" and err.charged is False:
            self.ledger.release(res)
        else:
            self.ledger.settle(res, self._actual(choice, charged, budget))
        self._observe(choice, reply, err)

        if reply is not None:
            meta.usage += [
                Usage(provider=choice.id, limit_id=lv.limit.id, bucket=lv.bucket.key, amount=charged[lv.limit.id],
                      unit=lv.limit.unit, spend=lv.limit.spend)
                for lv, _ in choice.lines if lv.limit.id in charged and lv.limit.period not in RATE_PERIODS
            ]
            meta.cost_usd += self._paid_usd(choice, charged)
            empty = _is_empty(reply.data)
            self.store.record(spec.id, req.task, not empty, ms)
            meta.attempts.append(Attempt(provider=spec.id, outcome="empty" if empty else "ok", ms=ms))
            return reply

        assert err is not None
        self.store.record(spec.id, req.task, err.kind in ("not_found", "invalid"), ms, err.kind)
        meta.attempts.append(Attempt(provider=spec.id, outcome=err.kind, ms=ms, detail=err.detail[:300] or None))
        if err.kind == "rate_limited":
            self.store.cool(spec.id, _now() + timedelta(seconds=err.retry_after_s or 60), "rate limited")
        elif err.kind == "auth":
            self.store.cool(spec.id, _now() + timedelta(hours=6), "API key rejected")
            if raw_cursor is not None:
                return "auth_pinned"
        return err.kind

    def _charged(self, req: Request, choice: Choice, reply: ProviderReply | None,
                 err: ProviderError | None) -> dict[str, Decimal]:
        provider = choice.view.provider
        try:
            costs = provider.settle(req, reply, err)
        except Exception:
            costs = provider.estimate(req) if reply is not None or (err and err.charged) else []
        return {c.limit_id: c.amount for c in costs}

    def _actual(self, choice: Choice, charged: dict[str, Decimal], budget: BucketSpec | None) -> dict[str, Decimal]:
        actual: dict[str, Decimal] = {}
        for lv, reserved in choice.lines:
            if lv.limit.period in RATE_PERIODS:
                actual[lv.bucket.key] = reserved
            elif lv.limit.id in charged:
                actual[lv.bucket.key] = charged[lv.limit.id]
        if budget is not None:
            actual[budget.key] = self._paid_usd(choice, charged)
        return actual

    @staticmethod
    def _paid_usd(choice: Choice, charged: dict[str, Decimal]) -> Decimal:
        return sum((charged.get(lv.limit.id, Decimal(0)) * (lv.limit.unit_usd or 0)
                    for lv, _ in choice.lines if lv.limit.spend == "paid"), Decimal(0))

    def _observe(self, choice: Choice, reply: ProviderReply | None, err: ProviderError | None) -> None:
        now = _now()
        if reply is not None:
            for limit_id, remaining in reply.remaining.items():
                if lv := choice.view.limits.get(limit_id):
                    self.ledger.observe(lv.bucket, remaining, now)
        if err is not None and err.kind == "quota_exhausted":
            ends = [lv.bucket.end for lv, _ in choice.lines
                    if lv.limit.period not in RATE_PERIODS and lv.limit.cap.is_finite()]
            until = min([*ends, now + timedelta(days=31)])
            self.store.cool(choice.id, until, "provider reported quota exhausted")

    def _maybe_reap(self) -> None:
        if time.monotonic() - self._reaped_at > 60:
            self._reaped_at = time.monotonic()
            self.ledger.reap(_now())

    def _views(self, req: Request, now: datetime) -> list[ProviderView]:
        views = []
        for provider in self.providers.values():
            spec = provider.spec
            if req.task not in spec.tasks:
                continue
            prefs = self.config.prefs(spec.id)
            cooldown = self.store.cooldown(spec.id, now)
            views.append(ProviderView(
                provider=provider,
                has_key=keys.lookup(spec) is not None if spec.needs_key else True,
                enabled=prefs.enabled,
                boost=prefs.boost,
                cooldown=f"{cooldown[1]} until {cooldown[0]:%H:%M:%S}Z" if cooldown else None,
                health=self.store.health(spec.id, req.task),
                limits={l.id: self._limit_view(spec.id, l, now) for l in spec.limits},
            ))
        return views

    def _limit_view(self, provider: str, limit: Limit, now: datetime) -> LimitView:
        start, end = window(limit, now, self.store.anchor(provider))
        bucket = BucketSpec(provider, limit.id, limit.cap, start, end)
        return LimitView(limit, bucket, self.ledger.state(bucket).remaining)

    def _budget_bucket(self, now: datetime) -> BucketSpec:
        start, end = window(BUDGET, now)
        return BucketSpec("budget", "paid_usd", self.config.paid_usd_per_month, start, end)

    def _budget_left(self, now: datetime) -> Decimal:
        return self.ledger.state(self._budget_bucket(now)).remaining

    def _pin(self, req: Request, policy: RoutePolicy) -> tuple[RoutePolicy, str | None]:
        """A social cursor belongs to the provider that issued it; force that provider."""
        if not isinstance(req, SocialRequest) or not req.cursor:
            return policy, None
        provider, raw = _unwrap_cursor(req.cursor)
        return policy.model_copy(update={"provider": provider, "max_attempts": 1}), raw

    def status(self) -> list[ProviderStatus]:
        now = _now()
        out = []
        for provider in self.providers.values():
            spec = provider.spec
            key = keys.lookup(spec)
            cooldown = self.store.cooldown(spec.id, now)
            healths = [self.store.health(spec.id, t) for t in spec.tasks]
            out.append(ProviderStatus(
                id=spec.id, name=spec.name, tasks=sorted(spec.tasks),
                social=sorted(f"{p}/{o}" for p, o in spec.social),
                needs_key=spec.needs_key, key=key[1] if key else None,
                enabled=self.config.prefs(spec.id).enabled and not spec.retired,
                cooldown=f"{cooldown[1]} until {cooldown[0].isoformat()}" if cooldown else None,
                verified=spec.verified, quality={k: v for k, v in spec.quality.items()},
                health=min((h.success for h in healths), default=1.0),
                latency_ms=next((h.latency_ms for h in healths if h.latency_ms), None),
                limits=[self._limit_status(spec.id, l, now) for l in spec.limits],
                signup_url=spec.signup_url, key_url=spec.key_url,
            ))
        return out

    def quota(self, only_keyed: bool = True) -> list[LimitStatus]:
        now = _now()
        rows = [
            self._limit_status(p.spec.id, l, now)
            for p in self.providers.values()
            if not only_keyed or not p.spec.needs_key or keys.lookup(p.spec)
            for l in p.spec.limits
        ]
        budget = self._budget_bucket(now)
        b = self.ledger.state(budget)
        rows.append(LimitStatus(provider="budget", limit_id="paid_usd", unit="usd", spend="paid", period="month",
                                cap=b.cap, used=b.used, reserved=b.reserved, remaining=b.remaining,
                                resets_at=budget.end))
        return rows

    def _limit_status(self, provider: str, limit: Limit, now: datetime) -> LimitStatus:
        start, end = window(limit, now, self.store.anchor(provider))
        s = self.ledger.state(BucketSpec(provider, limit.id, limit.cap, start, end))
        return LimitStatus(provider=provider, limit_id=limit.id, unit=limit.unit, spend=limit.spend,
                           period=limit.period, cap=_finite(s.cap), used=s.used, reserved=s.reserved,
                           remaining=_finite(s.remaining), resets_at=None if limit.period == "once" else end,
                           observed_at=s.observed_at)

    async def sync_quota(self, only: str | None = None) -> dict[str, str]:
        """Ask every keyed provider that can report its own remaining quota, and align the ledger."""
        results: dict[str, str] = {}
        for provider in self.providers.values():
            if only is not None and provider.spec.id != only:
                continue
            spec = provider.spec
            key = keys.lookup(spec)
            if spec.retired or (spec.needs_key and not key):
                continue
            ctx = CallContext(http=self.http, api_key=key[0] if key else None, timeout_s=20)
            try:
                snap = await provider.fetch_quota(ctx)
            except ProviderError as exc:
                results[spec.id] = f"error: {exc.kind}"
                continue
            if snap is None:
                continue
            if snap.period_start is not None:
                self.store.set_anchor(spec.id, snap.period_start)
            now = _now()
            limits = {l.id: l for l in spec.limits}
            for limit_id, remaining in snap.remaining.items():
                if limit := limits.get(limit_id):
                    self.ledger.observe(self._limit_view(spec.id, limit, now).bucket, remaining, now)
            if snap.remaining and all(v > 0 for v in snap.remaining.values()):
                self.store.clear_cooldown(spec.id)
            results[spec.id] = ", ".join(f"{k}={v}" for k, v in snap.remaining.items())
        return results


def _finite(value: Decimal) -> Decimal | None:
    return value if value.is_finite() else None


def _target(req: Request) -> str:
    if isinstance(req, ExtractRequest):
        return str(req.url)
    if isinstance(req, SearchRequest):
        return req.query
    return f"{req.platform}/{req.operation} {req.target}"


def _now() -> datetime:
    return datetime.now(UTC)


def _permits(policy: RoutePolicy, provider: str) -> bool:
    if policy.provider and provider != policy.provider:
        return False
    if policy.allow is not None and provider not in policy.allow:
        return False
    return provider not in policy.deny


def _reasons(candidates: list[Candidate]) -> str:
    """`cooling down until …: jina | no API key: brave, exa`, the short and actionable groups first."""
    groups: dict[str, list[str]] = {}
    for c in candidates:
        if c.reason:
            groups.setdefault(c.reason, []).append(c.provider)
    return " | ".join(f"{reason}: {', '.join(ids)}" for reason, ids in sorted(groups.items(), key=lambda g: len(g[1])))


def _fail(meta: Meta, code: ErrorCode, message: str) -> Envelope:
    return Envelope(ok=False, meta=meta, error=ErrorBody(code=code, message=message))


def _is_empty(data: Data) -> bool:
    if isinstance(data, ExtractData):
        return not data.content.strip()
    if isinstance(data, SearchData):
        return not data.hits
    return not data.items


def _data_of(req: Request, raw: dict) -> Data:
    model = {"extract": ExtractData, "search": SearchData, "social": SocialData}[req.task]
    return model.model_validate(raw)


def _cache_key(req: Request) -> str:
    return hashlib.sha256(req.model_dump_json().encode()).hexdigest()


def _wrap_cursor(provider: str, raw: str) -> str:
    return base64.urlsafe_b64encode(f"{provider}\n{raw}".encode()).decode().rstrip("=")


def _unwrap_cursor(cursor: str) -> tuple[str, str]:
    try:
        provider, raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode().split("\n", 1)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("cursor was not issued by this router") from exc
    return provider, raw
