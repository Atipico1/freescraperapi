from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, bearer, one, request_json,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://www.searchapi.io/api/v1"
PERIOD = {"day": "last_day", "week": "last_week", "month": "last_month", "year": "last_year"}


class Searchapi(Provider):
    spec = ProviderSpec(
        id="searchapi",
        name="SearchApi.io",
        tasks=frozenset({"search"}),
        limits=(Limit("searches", "request", Decimal(100), "once", spend="signup_credit", unit_usd=Decimal("0.004")),),
        key_env=("SEARCHAPI_API_KEY",),
        quality={"search": 0.9},
        signup_url="https://www.searchapi.io/signup",
        key_url="https://www.searchapi.io/api-keys",
        docs_url="https://www.searchapi.io/docs/google",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("searches")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        body = await request_json(ctx, "GET", f"{API}/search", headers=bearer(ctx), params={
            "engine": "google", "q": req.query,
            "gl": req.country.lower() if req.country else None,
            "time_period": PERIOD[req.freshness] if req.freshness else None,
        })
        if body.get("error"):
            raise ProviderError("transient", str(body["error"])[:200], charged=None)
        hits = [
            SearchHit(title=r.get("title") or r["link"], url=r["link"], snippet=r.get("snippet"),
                      published_at=_when(r.get("date")))
            for r in body.get("organic_results") or [] if r.get("link")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/me", headers=bearer(ctx))
        account = body.get("account") or {}
        start = (body.get("subscription") or {}).get("period_start")
        return QuotaSnapshot(
            remaining={"searches": Decimal(str(account.get("remaining_searches", 0)))},
            period_start=_when(start),
        )


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None
