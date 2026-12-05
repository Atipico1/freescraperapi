from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.exa.ai"
LITE_MAX_RESULTS = 10
PAGE_USD = Decimal("0.001")


class Exa(Provider):
    spec = ProviderSpec(
        id="exa",
        name="Exa",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("usd", "usd", Decimal(10), "month", "calendar", unit_usd=Decimal(1)),),
        key_env=("EXA_API_KEY",),
        quality={"search": 0.85, "extract": 0.7},
        signup_url="https://dashboard.exa.ai/",
        key_url="https://dashboard.exa.ai/api-keys",
        docs_url="https://exa.ai/docs/reference/search",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            if _is_lite(req):
                usd = Decimal("0.004") + PAGE_USD * req.limit
            else:
                usd = Decimal("0.007") + PAGE_USD * (req.limit + max(0, req.limit - 10))
            return [Cost("usd", usd)]
        return [Cost("usd", PAGE_USD)]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        payload: dict = {
            "urls": [str(req.url)],
            "text": {"includeHtmlTags": True} if req.format == "html" else True,
        }
        if req.render_js:
            payload["maxAgeHours"] = 0
        body = await request_json(ctx, "POST", f"{API}/contents", headers=bearer(ctx), json=payload)
        for status in body.get("statuses") or []:
            if status.get("status") == "error":
                err = status.get("error") or {}
                kind = "not_found" if err.get("httpStatusCode") in (404, 410) else "transient"
                raise ProviderError(kind, str(err.get("tag") or "crawl failed"), charged=False)
        results = body.get("results") or []
        if not results:
            raise ProviderError("transient", "no results", charged=None)
        item = results[0]
        return ProviderReply(
            ExtractData(url=item.get("url") or str(req.url), title=item.get("title"),
                        content=item.get("text") or "", format=req.format),
            cost=_cost(body),
        )

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {
            "query": req.query, "numResults": req.limit,
            "type": "lite" if _is_lite(req) else "auto",
            "contents": {"highlights": True},
        }
        if req.country:
            payload["userLocation"] = req.country.upper()
        if req.freshness:
            days = {"day": 1, "week": 7, "month": 31, "year": 366}[req.freshness]
            payload["startPublishedDate"] = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        hits = [
            SearchHit(title=r.get("title") or r["url"], url=r["url"],
                      snippet=" ".join(r.get("highlights") or []) or r.get("text"),
                      published_at=_when(r.get("publishedDate")))
            for r in body.get("results") or [] if r.get("url")
        ]
        return ProviderReply(SearchData(hits=hits), cost=_cost(body))


def _is_lite(req: SearchRequest) -> bool:
    return req.limit <= LITE_MAX_RESULTS and req.country is None and req.freshness is None


def _cost(body: dict) -> list[Cost] | None:
    total = (body.get("costDollars") or {}).get("total")
    return [Cost("usd", Decimal(str(total)))] if total is not None else None


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None
