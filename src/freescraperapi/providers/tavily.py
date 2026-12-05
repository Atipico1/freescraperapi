from __future__ import annotations

from decimal import Decimal
from email.utils import parsedate_to_datetime
from datetime import datetime

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, Support, bearer, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.tavily.com"
MAX_RESULTS = 20
EXTRACT_CREDITS = Decimal("0.2")


class Tavily(Provider):
    spec = ProviderSpec(
        id="tavily",
        name="Tavily",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("credits", "credit", Decimal(1000), "month", "calendar", unit_usd=Decimal("0.008")),
            Limit("rpm", "request", Decimal(100), "minute"),
        ),
        key_env=("TAVILY_API_KEY",),
        quality={"search": 0.8, "extract": 0.7},
        signup_url="https://app.tavily.com/",
        key_url="https://app.tavily.com/home",
        docs_url="https://docs.tavily.com/documentation/api-reference/introduction",
        verified=True,
    )

    def supports(self, req: Request) -> Support:
        if isinstance(req, ExtractRequest) and req.format == "html":
            return Support(False, "html output not offered")
        return super().supports(req)

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [*one("credits"), *one("rpm")]
        return [Cost("credits", EXTRACT_CREDITS), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        body = await request_json(ctx, "POST", f"{API}/extract", headers=bearer(ctx), json={
            "urls": str(req.url), "extract_depth": "advanced" if req.render_js else "basic",
            "format": "text" if req.format == "text" else "markdown",
        })
        results = body.get("results") or []
        if not results:
            failed = (body.get("failed_results") or [{}])[0].get("error") or "no content extracted"
            kind = "not_found" if "404" in failed or "not found" in failed.lower() else "transient"
            raise ProviderError(kind, str(failed)[:200], charged=False)
        item = results[0]
        return ProviderReply(ExtractData(
            url=item.get("url") or str(req.url), title=None,
            content=item.get("raw_content") or "", format=req.format,
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {
            "query": req.query, "max_results": min(req.limit, MAX_RESULTS),
            "search_depth": "basic", "include_usage": True,
        }
        if req.freshness:
            payload["time_range"] = req.freshness
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        hits = [
            SearchHit(title=r.get("title") or r["url"], url=r["url"], snippet=r.get("content"),
                      published_at=_when(r.get("published_date")))
            for r in body.get("results") or [] if r.get("url")
        ]
        credits = (body.get("usage") or {}).get("credits")
        cost = [Cost("credits", Decimal(str(credits))), *one("rpm")] if credits is not None else None
        return ProviderReply(SearchData(hits=hits), cost=cost)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot | None:
        body = await request_json(ctx, "GET", f"{API}/usage", headers=bearer(ctx))
        account = body.get("account") or {}
        limit, used = account.get("plan_limit"), account.get("plan_usage")
        if limit is None or used is None:
            return None
        return QuotaSnapshot(remaining={"credits": Decimal(str(limit)) - Decimal(str(used))})


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
