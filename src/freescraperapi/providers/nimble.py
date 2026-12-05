from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://sdk.nimbleway.com/v2"


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except (ValueError, AttributeError):
        return None


class Nimble(Provider):
    spec = ProviderSpec(
        id="nimble",
        name="Nimble",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("calls", "request", Decimal(5000), "month", unit_usd=Decimal("0.001")),),
        key_env=("NIMBLE_API_KEY",),
        quality={"extract": 0.8, "search": 0.7},
        signup_url="https://online.nimbleway.com/signup",
        key_url="https://online.nimbleway.com",
        docs_url="https://docs.nimbleway.com",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("calls")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        fmt = "html" if req.format == "html" else "markdown"
        payload: dict = {"url": str(req.url), "formats": [fmt]}
        if req.render_js:
            payload.update(render=True, driver="vx8")
        body = await request_json(ctx, "POST", f"{API}/extract", headers=bearer(ctx), json=payload)
        status = body.get("status")
        if status != "success":
            code = body.get("status_code")
            kind = "not_found" if code in (404, 410) else "transient"
            raise ProviderError(kind, f"{status} {code}", charged=False)
        data = body.get("data") or {}
        return ProviderReply(ExtractData(
            url=body.get("url") or str(req.url),
            content=data.get(fmt) or "",
            format=fmt,
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {"query": req.query, "search_depth": "lite", "max_results": req.limit}
        if req.country:
            payload["country"] = req.country.upper()
        if req.freshness:
            payload["time_range"] = req.freshness
        body = await request_json(ctx, "POST", f"{API}/search", headers=bearer(ctx), json=payload)
        hits = [
            SearchHit(
                title=h.get("title") or h["url"], url=h["url"], snippet=h.get("description") or None,
                published_at=_when((h.get("additional_data") or {}).get("publish_date")),
            )
            for h in body.get("results") or [] if h.get("url")
        ]
        return ProviderReply(SearchData(hits=hits))
