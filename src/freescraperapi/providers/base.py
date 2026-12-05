"""Provider contract.

One module per provider under `freescraperapi.providers`. Each module exposes a
`Provider` subclass whose `spec` declares the provider's limits and prices and
whose methods turn a normalized request into one HTTP exchange.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar, Literal, NamedTuple

import httpx

from freescraperapi.types import (
    Data, ExtractRequest, Platform, SearchRequest, SocialOp, SocialRequest, Task, Unit,
)

Request = ExtractRequest | SearchRequest | SocialRequest

Period = Literal["minute", "hour", "day", "month", "once"]
Reset = Literal["calendar", "anniversary", "pacific"]
SpendKind = Literal["free", "signup_credit", "paid"]
Overage = Literal["blocked", "billed", "unknown"]
ErrorKind = Literal[
    "quota_exhausted", "rate_limited", "transient", "not_found", "invalid", "auth", "uncertain",
]


@dataclass(frozen=True)
class Limit:
    """One quota the provider enforces.

    period/reset: `month`+`calendar` resets on the 1st (UTC); `month`+`anniversary`
    resets on the account's signup day; `day`+`pacific` resets at midnight
    America/Los_Angeles; `once` never resets (signup credit).
    unit_usd: paid-equivalent price of one unit, used to rank providers by the
    value a request burns. None when no public price exists.
    """

    id: str
    unit: Unit
    cap: Decimal
    period: Period
    reset: Reset = "calendar"
    spend: SpendKind = "free"
    unit_usd: Decimal | None = None


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    tasks: frozenset[Task]
    limits: tuple[Limit, ...]
    needs_key: bool = True
    key_env: tuple[str, ...] = ()
    overage: Overage = "blocked"
    cacheable: bool = True
    quality: dict[Task, float] = field(default_factory=dict)
    social: frozenset[tuple[Platform, SocialOp]] = frozenset()
    signup_url: str | None = None
    key_url: str | None = None
    docs_url: str | None = None
    verified: bool = False
    retired: str | None = None  # why the service is gone; a retired provider is never called


class Cost(NamedTuple):
    limit_id: str
    amount: Decimal


class Support(NamedTuple):
    ok: bool
    reason: str | None = None


SUPPORTED = Support(True)


@dataclass
class CallContext:
    http: httpx.AsyncClient
    api_key: str | None
    timeout_s: float
    cursor: str | None = None


@dataclass
class ProviderReply:
    data: Data
    cost: list[Cost] | None = None
    next_cursor: str | None = None
    remaining: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class QuotaSnapshot:
    """What the provider itself reports about the account's remaining quota."""

    remaining: dict[str, Decimal]
    period_start: datetime | None = None


class ProviderError(Exception):
    def __init__(
        self,
        kind: ErrorKind,
        detail: str = "",
        *,
        retry_after_s: float | None = None,
        charged: bool | None = None,
    ) -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail
        self.retry_after_s = retry_after_s
        self.charged = charged


class Provider:
    spec: ClassVar[ProviderSpec]

    def supports(self, req: Request) -> Support:
        if req.task not in self.spec.tasks:
            return Support(False, f"{req.task} not offered")
        if isinstance(req, SocialRequest) and (req.platform, req.operation) not in self.spec.social:
            return Support(False, f"{req.platform}/{req.operation} not offered")
        return SUPPORTED

    def estimate(self, req: Request) -> list[Cost]:
        raise NotImplementedError

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        raise NotImplementedError

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot | None:
        """Override when the provider has a free endpoint that reports remaining quota."""
        return None

    def settle(self, req: Request, reply: ProviderReply | None, err: ProviderError | None) -> list[Cost]:
        """Units actually charged. Defaults: the provider-reported cost, else the
        estimate on success or on a failure the provider charged for."""
        if reply is not None:
            return reply.cost if reply.cost is not None else self.estimate(req)
        if err is not None and err.charged:
            return self.estimate(req)
        return []


def one(limit_id: str, amount: int | str | Decimal = 1) -> list[Cost]:
    return [Cost(limit_id, Decimal(amount))]


_QUOTA_WORDS = ("quota", "credit", "exceeded your", "insufficient", "upgrade", "plan limit", "out of")
# Rejected keys that some providers report as 400/422 (Brave, YouTube, Scrapingdog).
_BAD_KEY_PHRASES = ("subscription_token_invalid", "api key not valid", "api_key is not valid", "your api key is valid")


def classify_http(resp: httpx.Response) -> ProviderError:
    """Map a non-2xx provider response to a ProviderError."""
    status = resp.status_code
    body = resp.text[:800].lower()
    retry_after = _retry_after(resp)
    if status in (401, 403) and any(w in body for w in _QUOTA_WORDS):
        return ProviderError("quota_exhausted", f"HTTP {status}", charged=False)
    if status in (401, 403) or (status in (400, 422) and any(p in body for p in _BAD_KEY_PHRASES)):
        return ProviderError("auth", f"HTTP {status}", charged=False)
    if status == 402 or (status == 429 and any(w in body for w in _QUOTA_WORDS)):
        return ProviderError("quota_exhausted", f"HTTP {status}", charged=False)
    if status == 429:
        return ProviderError("rate_limited", "HTTP 429", retry_after_s=retry_after, charged=False)
    if status in (404, 410):
        return ProviderError("not_found", f"HTTP {status}", charged=None)
    if status in (400, 422):
        return ProviderError("invalid", f"HTTP {status}: {resp.text[:200]}", charged=False)
    return ProviderError("transient", f"HTTP {status}", retry_after_s=retry_after)


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


async def request_json(
    ctx: CallContext,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json: Any = None,
    data: Any = None,
) -> Any:
    """Send one request and return the parsed JSON body.

    Raises ProviderError: `transient` when the connection failed before the
    request reached the provider (never charged), `uncertain` when it timed out
    after sending (may have been charged), otherwise per `classify_http`.
    """
    resp = await send(ctx, method, url, headers=headers, params=params, json=json, data=data)
    try:
        return resp.json()
    except ValueError as exc:
        raise ProviderError("transient", "non-JSON response", charged=None) from exc


async def send(
    ctx: CallContext,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json: Any = None,
    data: Any = None,
) -> httpx.Response:
    """Like `request_json` but returns the raw 2xx response."""
    clean_params = {k: v for k, v in (params or {}).items() if v is not None}
    try:
        resp = await ctx.http.request(
            method, url, headers=headers, params=clean_params, json=json, data=data,
            timeout=ctx.timeout_s,
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ProviderError("transient", type(exc).__name__, charged=False) from exc
    except httpx.TimeoutException as exc:
        raise ProviderError("uncertain", type(exc).__name__, charged=None) from exc
    except httpx.HTTPError as exc:
        raise ProviderError("transient", type(exc).__name__, charged=None) from exc
    if resp.status_code >= 300:
        raise classify_http(resp)
    return resp


def bearer(ctx: CallContext) -> dict[str, str]:
    return {"Authorization": f"Bearer {ctx.api_key}"} if ctx.api_key else {}
