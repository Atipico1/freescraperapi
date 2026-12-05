from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, QuotaSnapshot, Request,
    bearer, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.linkup.so/v1"
MAX_RESULTS = 20
DAYS = {"day": 1, "week": 7, "month": 31, "year": 366}


class Linkup(Provider):
    spec = ProviderSpec(
        id="linkup",
        name="Linkup",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("usd", "usd", Decimal(20), "month", "anniversary", unit_usd=Decimal(1)),),
        key_env=("LINKUP_API_KEY",),
        quality={"search": 0.75, "extract": 0.7},
        signup_url="https://app.linkup.so/",
        key_url="https://app.linkup.so/",
        docs_url="https://docs.linkup.so/pages/documentation/endpoints/search/reference",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [Cost("usd", Decimal("0.005"))]
        assert isinstance(req, ExtractRequest)
        return [Cost("usd", Decimal("0.005") if req.render_js else Decimal("0.001"))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        payload = {"url": str(req.url), "renderJs": req.render_js, "includeRawContent": req.format == "html"}
        body = await request_json(ctx, "POST", f"{API}/fetch", headers=bearer(ctx), json=payload)
        content = body.get("rawContent") if req.format == "html" else body.get("markdown")
        return ProviderReply(ExtractData(url=str(req.url), title=None, content=content or "", format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {
            "q": req.query, "depth": "fast", "outputType": "searchResults",
            "maxResults": min(req.limit, MAX_RESULTS),
        }
        if req.freshness:
            payload["fromDate"] = (datetime.now(UTC) - timedelta(days=DAYS[req.freshness])).date().isoformat()
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        hits = [
            SearchHit(title=r.get("name") or r["url"], url=r["url"], snippet=r.get("content"),
                      published_at=_when(r.get("publishedAt")))
            for r in body.get("results") or [] if r.get("url") and r.get("type", "text") == "text"
        ]
        return ProviderReply(SearchData(hits=hits))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/credits/balance", headers=bearer(ctx))
        return QuotaSnapshot(remaining={"usd": Decimal(str(body.get("balance", 0)))})


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None
