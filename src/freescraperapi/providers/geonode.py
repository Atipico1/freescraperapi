from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://scraper.geonode.io/v1"


class Geonode(Provider):
    spec = ProviderSpec(
        id="geonode",
        name="Geonode Scraper API",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("requests", "request", Decimal(1500), "month", "anniversary", unit_usd=Decimal("0.0002")),),
        key_env=("GEONODE_SCRAPER_API_KEY", "GEONODE_API_KEY"),
        quality={"extract": 0.7, "search": 0.6},
        signup_url="https://geonode.com/free-trial",
        key_url="https://geonode.com/scraper-api",
        docs_url="https://docs.geonode.com/docs/scraper-api/v1/authentication",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("requests")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        headers = {"X-Api-Key": ctx.api_key or ""}
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx, headers)
        assert isinstance(req, ExtractRequest)
        fmt = "html" if req.format == "html" else "markdown"
        body = await request_json(ctx, "POST", f"{API}/extract", headers=headers, json={
            "url": str(req.url), "formats": [fmt], "render_js": req.render_js, "processing_mode": "sync",
        })
        meta = body.get("metadata") or {}
        if meta.get("http_status") == 404:
            raise ProviderError("not_found", "target returned 404", charged=True)
        content = (body.get("data") or {}).get(fmt)
        if not isinstance(content, str):
            raise ProviderError("transient", "no content in response", charged=None)
        charged = body.get("tokens_charged")
        cost = one("requests", charged) if isinstance(charged, int) and charged > 0 else None
        return ProviderReply(ExtractData(url=meta.get("url") or str(req.url), content=content, format=req.format), cost=cost)

    async def _search(self, req: SearchRequest, ctx: CallContext, headers: dict[str, str]) -> ProviderReply:
        payload: dict = {"query": req.query}
        if req.freshness:
            payload["time_range"] = req.freshness
        body = await request_json(ctx, "POST", f"{API}/search", headers=headers, json=payload)
        results = body.get("results") or []
        hits = [
            SearchHit(title=h.get("title") or h["url"], url=h["url"], snippet=h.get("snippet"))
            for h in results if h.get("url")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits), cost=one("requests") if hits else [])
