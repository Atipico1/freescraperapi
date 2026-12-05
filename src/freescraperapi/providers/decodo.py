from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://data.decodo.com/v1"


class Decodo(Provider):
    spec = ProviderSpec(
        id="decodo",
        name="Decodo Web Data API",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("requests", "request", Decimal(10000), "month", "anniversary", unit_usd=Decimal("0.0005")),),
        key_env=("DECODO_API_KEY",),
        quality={"extract": 0.8, "search": 0.75},
        signup_url="https://dashboard.decodo.com/register?planId=922406",
        key_url="https://dashboard.decodo.com/web-data/playground",
        docs_url="https://help.decodo.com/docs/web-data-api-introduction",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("requests")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        payload: dict = {"url": str(req.url), "proxy_pool": "standard" if not req.render_js else "premium"}
        if req.format != "html":
            payload["markdown"] = True
        if req.render_js:
            payload["headless"] = "html"
        body = await request_json(ctx, "POST", f"{API}/scrape", headers=bearer(ctx), json=payload)
        results = body.get("results") or []
        if not results:
            raise ProviderError("transient", "empty results", charged=None)
        first = results[0]
        if first.get("status_code") == 404:
            raise ProviderError("not_found", "target returned 404", charged=True)
        content = first.get("content")
        if not isinstance(content, str):
            raise ProviderError("transient", f"no content (status {first.get('status_code')})", charged=None)
        return ProviderReply(ExtractData(url=str(req.url), content=content, format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {"query": req.query}
        if req.country:
            payload["geo"] = req.country.upper()
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        if body.get("status") == "faulted":
            raise ProviderError("transient", "search job faulted", charged=False)
        hits = [
            SearchHit(title=h.get("title") or h["link"], url=h["link"], snippet=h.get("description"))
            for h in body.get("organic") or [] if h.get("link")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))
