from __future__ import annotations

from decimal import Decimal, InvalidOperation
from math import ceil

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderReply, ProviderSpec, QuotaSnapshot, Request, bearer,
    one, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://app.scrapingbee.com/api/v1"
_DATE_RANGE = {"day": "past_day", "week": "past_week", "month": "past_month", "year": "past_year"}


class ScrapingBee(Provider):
    spec = ProviderSpec(
        id="scrapingbee",
        name="ScrapingBee",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("credits", "credit", Decimal(1000), "once", spend="signup_credit", unit_usd=Decimal("0.000196")),),
        key_env=("SCRAPINGBEE_API_KEY",),
        quality={"extract": 0.8, "search": 0.8},
        signup_url="https://app.scrapingbee.com/account/register",
        key_url="https://app.scrapingbee.com/account/manage/api_key",
        docs_url="https://www.scrapingbee.com/documentation/",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return one("credits", 10 * ceil(req.limit / 10))
        assert isinstance(req, ExtractRequest)
        return one("credits", 5 if req.render_js else 1)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        params = {
            "url": str(req.url),
            "render_js": "true" if req.render_js else "false",
            "return_page_markdown": "true" if req.format == "markdown" else None,
            "return_page_text": "true" if req.format == "text" else None,
        }
        resp = await send(ctx, "GET", f"{API}/", headers=bearer(ctx), params=params)
        data = ExtractData(url=resp.headers.get("spb-resolved-url") or str(req.url), content=resp.text, format=req.format)
        return ProviderReply(data, cost=_cost(resp.headers.get("spb-cost")))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        pages = ceil(req.limit / 10)
        params = {
            "search": req.query,
            "country_code": req.country.lower() if req.country else None,
            "date_range": _DATE_RANGE.get(req.freshness) if req.freshness else None,
            "pages": pages if pages > 1 else None,
        }
        resp = await send(ctx, "GET", f"{API}/google", headers=bearer(ctx), params=params)
        body = resp.json()
        hits = []
        for r in body.get("organic_results") or []:
            url = r.get("url") or r.get("link")
            if url:
                hits.append(SearchHit(title=r.get("title") or url, url=url, snippet=r.get("description") or r.get("snippet")))
        return ProviderReply(SearchData(hits=hits[: req.limit]), cost=_cost(resp.headers.get("spb-cost")))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/usage", headers=bearer(ctx))
        left = Decimal(str(body.get("max_api_credit", 0))) - Decimal(str(body.get("used_api_credit", 0)))
        return QuotaSnapshot(remaining={"credits": max(left, Decimal(0))})


def _cost(value: str | None) -> list[Cost] | None:
    try:
        return one("credits", Decimal(value)) if value is not None else None
    except InvalidOperation:
        return None
