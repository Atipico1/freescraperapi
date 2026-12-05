from __future__ import annotations

import json
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, QuotaSnapshot, Request, one,
    request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.scrapingdog.com"


class Scrapingdog(Provider):
    spec = ProviderSpec(
        id="scrapingdog",
        name="Scrapingdog",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("credits", "credit", Decimal(100), "once", spend="signup_credit", unit_usd=Decimal("0.0002")),),
        key_env=("SCRAPINGDOG_API_KEY",),
        quality={"extract": 0.7, "search": 0.75},
        signup_url="https://api.scrapingdog.com/register",
        key_url="https://api.scrapingdog.com/dashboard",
        docs_url="https://docs.scrapingdog.com",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return one("credits", 5)
        assert isinstance(req, ExtractRequest)
        return one("credits", 5 if req.render_js else 1)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        params = {
            "api_key": ctx.api_key,
            "url": str(req.url),
            "dynamic": "true" if req.render_js else "false",
            "formats": None if req.format == "html" else "markdown",
        }
        resp = await send(ctx, "GET", f"{API}/scrape", params=params)
        content = resp.text
        if req.format != "html":
            try:
                parsed = json.loads(content)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict) and isinstance(parsed.get("markdown"), str):
                content = parsed["markdown"]
        return ProviderReply(ExtractData(url=str(req.url), content=content, format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        params = {
            "api_key": ctx.api_key,
            "query": req.query,
            "country": req.country.lower() if req.country else None,
            "page": 0,
        }
        body = await request_json(ctx, "GET", f"{API}/google", params=params)
        hits = [
            SearchHit(title=r.get("title") or r["link"], url=r["link"], snippet=r.get("snippet"))
            for r in body.get("organic_results") or [] if r.get("link")
        ]
        return ProviderReply(SearchData(hits=hits[: req.limit]))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/account", params={"api_key": ctx.api_key})
        if "requestLimit" in body:
            left = Decimal(str(body["requestLimit"])) - Decimal(str(body.get("requestUsed", 0)))
        else:
            left = Decimal(str(body.get("remainingApiCredits", 0)))
        return QuotaSnapshot(remaining={"credits": max(left, Decimal(0))})
