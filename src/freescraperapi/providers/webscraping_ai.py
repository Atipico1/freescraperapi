from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, Request, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.webscraping.ai"
SERP_CREDITS_PER_PAGE = 15


def _pages(req: SearchRequest) -> int:
    return min(5, -(-req.limit // 10))


class WebScrapingAI(Provider):
    spec = ProviderSpec(
        id="webscraping_ai",
        name="WebScraping.AI",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("credits", "credit", Decimal(2000), "month", unit_usd=Decimal("0.0002")),),
        key_env=("WEBSCRAPING_AI_API_KEY",),
        quality={"extract": 0.7, "search": 0.7},
        signup_url="https://webscraping.ai/",
        key_url="https://webscraping.ai/dashboard",
        docs_url="https://webscraping.ai/docs",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [Cost("credits", Decimal(SERP_CREDITS_PER_PAGE * _pages(req)))]
        assert isinstance(req, ExtractRequest)
        return [Cost("credits", Decimal(5 if req.render_js else 1))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        endpoint = "html" if req.format == "html" else "text"
        resp = await send(ctx, "GET", f"{API}/{endpoint}", params={
            "api_key": ctx.api_key, "url": str(req.url), "js": "true" if req.render_js else "false",
        })
        return ProviderReply(ExtractData(url=str(req.url), content=resp.text, format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        pages = _pages(req)
        body = await request_json(ctx, "GET", f"{API}/serp", params={
            "api_key": ctx.api_key, "q": req.query, "gl": req.country.lower() if req.country else None,
            "pages": pages if pages > 1 else None,
        })
        hits = [
            SearchHit(title=h.get("title") or h["link"], url=h["link"], snippet=h.get("snippet"))
            for h in body.get("organic_results") or [] if h.get("link")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))
