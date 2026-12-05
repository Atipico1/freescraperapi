from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://serpapi.com"
TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}


class Serpapi(Provider):
    spec = ProviderSpec(
        id="serpapi",
        name="SerpApi",
        tasks=frozenset({"search"}),
        limits=(
            Limit("searches", "request", Decimal(250), "month", "anniversary", unit_usd=Decimal("0.025")),
            Limit("hourly", "request", Decimal(50), "hour"),
        ),
        key_env=("SERPAPI_API_KEY", "SERPAPI_KEY"),
        quality={"search": 0.9},
        signup_url="https://serpapi.com/users/sign_up",
        key_url="https://serpapi.com/manage-api-key",
        docs_url="https://serpapi.com/search-api",
    )

    def estimate(self, req: Request) -> list[Cost]:
        return [*one("searches"), *one("hourly")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        body = await request_json(ctx, "GET", f"{API}/search.json", params={
            "api_key": ctx.api_key, "engine": "google", "q": req.query,
            "gl": req.country.lower() if req.country else None,
            "tbs": TBS[req.freshness] if req.freshness else None,
        })
        error = body.get("error")
        if error:
            text = str(error).lower()
            if "hasn't returned any results" in text:
                return ProviderReply(SearchData(hits=[]))
            if "run out of searches" in text:
                raise ProviderError("quota_exhausted", str(error)[:200], charged=False)
            if "api key" in text:
                raise ProviderError("auth", str(error)[:200], charged=False)
            raise ProviderError("transient", str(error)[:200], charged=None)
        hits = [
            SearchHit(title=r.get("title") or r["link"], url=r["link"], snippet=r.get("snippet"),
                      published_at=_when(r.get("date")))
            for r in body.get("organic_results") or [] if r.get("link")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/account.json", params={"api_key": ctx.api_key})
        return QuotaSnapshot(remaining={
            "searches": Decimal(str(body.get("total_searches_left", 0))),
            "hourly": Decimal(str(body.get("account_rate_limit_per_hour", 0) - body.get("this_hour_searches", 0))),
        })


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
