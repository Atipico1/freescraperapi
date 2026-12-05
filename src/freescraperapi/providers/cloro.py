from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, Support, bearer, request_json, send,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://api.cloro.dev/v1"


def _pages(req: SearchRequest) -> int:
    return min(10, -(-req.limit // 10))


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value, "%b %d, %Y") if value else None
    except ValueError:
        return None


class Cloro(Provider):
    spec = ProviderSpec(
        id="cloro",
        name="cloro",
        tasks=frozenset({"search"}),
        limits=(Limit("credits", "credit", Decimal(500), "month", unit_usd=Decimal("0.0008")),),
        key_env=("CLORO_API_KEY",),
        quality={"search": 0.85},
        signup_url="https://dashboard.cloro.dev",
        key_url="https://dashboard.cloro.dev",
        docs_url="https://cloro.dev/docs",
        verified=True,
    )

    def supports(self, req: Request) -> Support:
        sup = super().supports(req)
        if sup.ok and isinstance(req, SearchRequest) and req.freshness:
            return Support(False, "freshness filter not offered")
        return sup

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SearchRequest)
        return [Cost("credits", Decimal(5 + 2 * (_pages(req) - 1)))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        payload: dict = {"query": req.query, "country": (req.country or "US").upper(), "pages": _pages(req)}
        resp = await send(ctx, "POST", f"{API}/monitor/google", headers=bearer(ctx), json=payload)
        try:
            body = resp.json()
        except ValueError as exc:
            raise ProviderError("transient", "non-JSON response", charged=None) from exc
        if not body.get("success"):
            raise ProviderError("transient", str(body.get("error"))[:200], charged=False)
        organic = (body.get("result") or {}).get("organicResults") or []
        hits = [
            SearchHit(title=h.get("title") or h["link"], url=h["link"], snippet=h.get("snippet"),
                      published_at=_when(h.get("date")))
            for h in organic if h.get("link")
        ]
        charged = resp.headers.get("x-credits-charged")
        cost = [Cost("credits", Decimal(charged))] if charged else None
        return ProviderReply(SearchData(hits=hits[: req.limit]), cost=cost)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/credits", headers=bearer(ctx))
        return QuotaSnapshot(remaining={"credits": Decimal(str(body.get("remaining", 0)))})
