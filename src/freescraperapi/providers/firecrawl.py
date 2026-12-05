from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, bearer, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.firecrawl.dev/v2"


class Firecrawl(Provider):
    spec = ProviderSpec(
        id="firecrawl",
        name="Firecrawl",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("credits", "credit", Decimal(1000), "month", "anniversary", unit_usd=Decimal("0.0038")),
            Limit("rpm", "request", Decimal(10), "minute"),
        ),
        key_env=("FIRECRAWL_API_KEY",),
        quality={"extract": 0.9, "search": 0.75},
        signup_url="https://www.firecrawl.dev/signin?view=signup",
        key_url="https://www.firecrawl.dev/app/api-keys",
        docs_url="https://docs.firecrawl.dev",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [Cost("credits", Decimal(2 * -(-req.limit // 10))), *one("rpm")]
        return [*one("credits"), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        fmt = "rawHtml" if req.format == "html" else "markdown"
        body = await request_json(ctx, "POST", f"{API}/scrape", headers=bearer(ctx), json={
            "url": str(req.url), "formats": [fmt], "onlyMainContent": req.format != "html",
        })
        if not body.get("success"):
            raise ProviderError("transient", str(body.get("error"))[:200], charged=None)
        data = body.get("data") or {}
        meta = data.get("metadata") or {}
        if meta.get("statusCode") == 404:
            raise ProviderError("not_found", "target returned 404", charged=True)
        content = data.get("rawHtml") if fmt == "rawHtml" else data.get("markdown")
        return ProviderReply(ExtractData(
            url=meta.get("url") or meta.get("sourceURL") or str(req.url),
            title=meta.get("title"),
            content=content or "",
            format=req.format,
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {"query": req.query, "limit": req.limit}
        if req.country:
            payload["country"] = req.country.upper()
        if req.freshness:
            payload["tbs"] = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}[req.freshness]
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        web = (body.get("data") or {}).get("web") or []
        hits = [SearchHit(title=h.get("title") or h.get("url", ""), url=h["url"], snippet=h.get("description"))
                for h in web if h.get("url")]
        return ProviderReply(SearchData(hits=hits))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/team/credit-usage", headers=bearer(ctx))
        data = body.get("data") or {}
        start = data.get("billingPeriodStart")
        return QuotaSnapshot(
            remaining={"credits": Decimal(str(data.get("remainingCredits", 0)))},
            period_start=datetime.fromisoformat(start.replace("Z", "+00:00")) if start else None,
        )
