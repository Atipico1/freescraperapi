from __future__ import annotations

from decimal import Decimal, InvalidOperation

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, QuotaSnapshot, Request, one,
    request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.scraperapi.com"

_DOMAIN_COST = (
    (("google.", "bing."), 25),
    (("linkedin.",), 30),
    (("amazon.", "walmart.", "ebay."), 5),
)


class ScraperAPI(Provider):
    spec = ProviderSpec(
        id="scraperapi",
        name="ScraperAPI",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("credits", "credit", Decimal(1000), "month", "anniversary", unit_usd=Decimal("0.00049")),),
        key_env=("SCRAPERAPI_API_KEY", "SCRAPERAPI_KEY"),
        quality={"extract": 0.75, "search": 0.8},
        signup_url="https://dashboard.scraperapi.com/signup",
        key_url="https://dashboard.scraperapi.com",
        docs_url="https://docs.scraperapi.com",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return one("credits", 25)
        assert isinstance(req, ExtractRequest)
        host = (req.url.host or "").lower()
        base = next((c for needles, c in _DOMAIN_COST if any(n in host for n in needles)), 1)
        return one("credits", max(base, 10) if req.render_js else base)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        params = {
            "api_key": ctx.api_key,
            "url": str(req.url),
            "render": "true" if req.render_js else None,
            "output_format": {"markdown": "markdown", "text": "text", "html": None}[req.format],
        }
        resp = await send(ctx, "GET", f"{API}/", params=params)
        data = ExtractData(url=str(req.url), content=resp.text, format=req.format)
        return ProviderReply(data, cost=_cost(resp.headers.get("sa-credit-cost")))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        params = {
            "api_key": ctx.api_key,
            "query": req.query,
            "country_code": req.country.lower() if req.country else None,
            "num": req.limit,
        }
        body = await request_json(ctx, "GET", f"{API}/structured/google/search", params=params)
        hits = [
            SearchHit(title=r.get("title") or r["link"], url=r["link"], snippet=r.get("snippet"))
            for r in body.get("organic_results") or [] if r.get("link")
        ]
        return ProviderReply(SearchData(hits=hits[: req.limit]))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/account", params={"api_key": ctx.api_key})
        left = Decimal(str(body.get("requestLimit", 0))) - Decimal(str(body.get("requestCount", 0)))
        return QuotaSnapshot(remaining={"credits": max(left, Decimal(0))})


def _cost(value: str | None) -> list[Cost] | None:
    try:
        return one("credits", Decimal(value)) if value is not None else None
    except InvalidOperation:
        return None
