from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, Request, one, request_json,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://api.search.brave.com/res/v1/web/search"
MAX_COUNT = 20
COUNTRIES = frozenset(
    "AR AU AT BE BR CA CL DK FI FR DE GR HK IN ID IT JP KR MY MX NL NZ NO CN PL PT PH RU SA ZA ES SE CH TW TR GB US".split()
)
FRESHNESS = {"day": "pd", "week": "pw", "month": "pm", "year": "py"}


class Brave(Provider):
    spec = ProviderSpec(
        id="brave",
        name="Brave Search API",
        tasks=frozenset({"search"}),
        limits=(Limit("requests", "request", Decimal(1000), "month", "calendar", unit_usd=Decimal("0.005")),),
        key_env=("BRAVE_SEARCH_API_KEY", "BRAVE_API_KEY"),
        overage="billed",
        cacheable=False,
        quality={"search": 0.8},
        signup_url="https://api-dashboard.search.brave.com/register",
        key_url="https://api-dashboard.search.brave.com/app/keys",
        docs_url="https://api-dashboard.search.brave.com/documentation/services/web-search",
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("requests")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        country = (req.country or "").upper()
        body = await request_json(
            ctx, "GET", API,
            headers={"X-Subscription-Token": ctx.api_key or "", "Accept": "application/json"},
            params={
                "q": req.query,
                "count": min(req.limit, MAX_COUNT),
                "country": country if country in COUNTRIES else None,
                "freshness": FRESHNESS.get(req.freshness) if req.freshness else None,
            },
        )
        hits = [
            SearchHit(title=r.get("title") or r["url"], url=r["url"], snippet=r.get("description"),
                      published_at=_when(r.get("page_age")))
            for r in (body.get("web") or {}).get("results") or [] if r.get("url")
        ]
        return ProviderReply(SearchData(hits=hits))


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None
