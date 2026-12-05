from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    Support, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.parallel.ai/v1"
_FRESH_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _key(ctx: CallContext) -> dict[str, str]:
    return {"x-api-key": ctx.api_key} if ctx.api_key else {}


def _day(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


class Parallel(Provider):
    spec = ProviderSpec(
        id="parallel",
        name="Parallel",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("usd", "usd", Decimal(5), "month", unit_usd=Decimal(1)),
            Limit("rpm", "request", Decimal(600), "minute"),
        ),
        overage="billed",
        key_env=("PARALLEL_API_KEY",),
        quality={"extract": 0.75, "search": 0.8},
        signup_url="https://platform.parallel.ai",
        key_url="https://platform.parallel.ai",
        docs_url="https://docs.parallel.ai",
        verified=True,
    )

    def supports(self, req: Request) -> Support:
        sup = super().supports(req)
        if sup.ok and isinstance(req, ExtractRequest) and req.format == "html":
            return Support(False, "html output not offered")
        return sup

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            usd = Decimal("0.001") + Decimal("0.001") * max(0, req.limit - 10)
        else:
            usd = Decimal("0.001")
        return [Cost("usd", usd), Cost("rpm", Decimal(1))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        body = await request_json(ctx, "POST", f"{API}/extract", headers=_key(ctx), json={
            "urls": [str(req.url)], "advanced_settings": {"full_content": True},
        })
        results = body.get("results") or []
        if not results:
            errors = body.get("errors") or [{}]
            err = errors[0]
            kind = "not_found" if err.get("http_status_code") in (404, 410) else "transient"
            raise ProviderError(kind, str(err.get("error_type", "no result"))[:200], charged=False)
        page = results[0]
        content = page.get("full_content") or "\n\n".join(page.get("excerpts") or [])
        return ProviderReply(ExtractData(
            url=page.get("url") or str(req.url), title=page.get("title"), content=content, format="markdown",
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        settings: dict = {"max_results": req.limit}
        if req.country:
            settings["location"] = req.country.lower()
        if req.freshness:
            since = datetime.now(UTC) - timedelta(days=_FRESH_DAYS[req.freshness])
            settings["source_policy"] = {"after_date": since.date().isoformat()}
        body = await request_json(ctx, "POST", f"{API}/search", headers=_key(ctx), json={
            "search_queries": [req.query], "mode": "fast", "advanced_settings": settings,
        })
        hits = [
            SearchHit(
                title=h.get("title") or h["url"], url=h["url"],
                snippet=" ".join(h.get("excerpts") or [])[:500] or None,
                published_at=_day(h.get("publish_date")),
            )
            for h in body.get("results") or [] if h.get("url")
        ]
        return ProviderReply(SearchData(hits=hits[: req.limit]))
