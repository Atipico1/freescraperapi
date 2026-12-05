from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    Support, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.keenable.ai/v1"
_FRESH_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}


def _key(ctx: CallContext) -> dict[str, str]:
    return {"X-API-Key": ctx.api_key} if ctx.api_key else {}


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


class Keenable(Provider):
    spec = ProviderSpec(
        id="keenable",
        name="Keenable",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("requests", "request", Decimal(100_000), "month", "anniversary", unit_usd=Decimal("0.004")),
            Limit("rpm", "request", Decimal(600), "minute"),
        ),
        key_env=("KEENABLE_API_KEY",),
        quality={"extract": 0.6, "search": 0.65},
        signup_url="https://app.keenable.ai",
        key_url="https://docs.keenable.ai/api-keys",
        docs_url="https://docs.keenable.ai",
        verified=True,
    )

    def supports(self, req: Request) -> Support:
        sup = super().supports(req)
        if sup.ok and isinstance(req, ExtractRequest) and req.format == "html":
            return Support(False, "html output not offered")
        return sup

    def estimate(self, req: Request) -> list[Cost]:
        return [*one("requests"), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        try:
            body = await request_json(
                ctx, "POST", f"{API}/fetch", headers=_key(ctx), json={"urls": [str(req.url)]},
            )
        except ProviderError as exc:
            if exc.kind == "auth" and "403" in exc.detail:
                raise ProviderError("transient", "target blocked the fetch", charged=False) from exc
            raise
        results = body.get("results") or []
        if not results:
            raise ProviderError("transient", "empty results", charged=None)
        page = results[0]
        err = page.get("error")
        if err:
            status = err.get("status")
            kind = "not_found" if status in (404, 410) else "transient"
            raise ProviderError(kind, f"{err.get('code')}: {err.get('message', '')}"[:200], charged=False)
        return ProviderReply(ExtractData(
            url=page.get("url") or str(req.url),
            title=page.get("title"),
            content=page.get("content") or "",
            format="markdown",
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        payload: dict = {"query": req.query, "max_results": req.limit}
        if req.freshness:
            since = datetime.now(UTC) - timedelta(days=_FRESH_DAYS[req.freshness])
            payload["published_after"] = since.strftime("%Y-%m-%dT%H:%M:%SZ")
        body = await request_json(ctx, "POST", f"{API}/search", headers=_key(ctx), json=payload)
        hits = [
            SearchHit(
                title=h.get("title") or h["url"], url=h["url"], snippet=h.get("snippet"),
                published_at=_when(h.get("published_at")),
            )
            for h in body.get("results") or [] if h.get("url")
        ]
        return ProviderReply(SearchData(hits=hits))
