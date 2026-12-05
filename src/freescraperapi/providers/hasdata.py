from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.hasdata.com"
_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}
_FORMAT_KEY = {"markdown": "markdown", "text": "text", "html": "content"}


def _key(ctx: CallContext) -> dict[str, str]:
    return {"x-api-key": ctx.api_key} if ctx.api_key else {}


class HasData(Provider):
    spec = ProviderSpec(
        id="hasdata",
        name="HasData",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("credits", "credit", Decimal(1000), "month", "anniversary", unit_usd=Decimal("0.000245")),),
        key_env=("HASDATA_API_KEY",),
        quality={"extract": 0.75, "search": 0.85},
        signup_url="https://app.hasdata.com/sign-up",
        key_url="https://app.hasdata.com",
        docs_url="https://docs.hasdata.com",
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [Cost("credits", Decimal(10))]
        assert isinstance(req, ExtractRequest)
        return [Cost("credits", Decimal(10 if req.render_js else 1))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        try:
            if isinstance(req, SearchRequest):
                return await self._search(req, ctx)
            assert isinstance(req, ExtractRequest)
            return await self._extract(req, ctx)
        except ProviderError as exc:
            if exc.kind == "auth" and "403" in exc.detail:
                raise ProviderError("quota_exhausted", exc.detail, charged=False) from exc
            if exc.kind == "invalid" and "HTTP 400" in exc.detail:
                raise ProviderError("transient", exc.detail, charged=False) from exc
            raise

    async def _extract(self, req: ExtractRequest, ctx: CallContext) -> ProviderReply:
        body = await request_json(ctx, "POST", f"{API}/scrape/web", headers=_key(ctx), json={
            "url": str(req.url), "outputFormat": [req.format], "jsRendering": req.render_js,
        })
        self._check(body)
        return ProviderReply(ExtractData(
            url=str(req.url), content=body.get(_FORMAT_KEY[req.format]) or "", format=req.format,
        ))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        params = {
            "q": req.query,
            "num": min(100, max(10, -(-req.limit // 10) * 10)),
            "gl": req.country.lower() if req.country else None,
            "tbs": _TBS.get(req.freshness) if req.freshness else None,
        }
        body = await request_json(ctx, "GET", f"{API}/scrape/google/serp", headers=_key(ctx), params=params)
        self._check(body)
        hits = [
            SearchHit(title=h.get("title") or h["link"], url=h["link"], snippet=h.get("snippet"))
            for h in body.get("organicResults") or [] if h.get("link")
        ]
        return ProviderReply(SearchData(hits=hits[: req.limit]))

    @staticmethod
    def _check(body: dict) -> None:
        status = (body.get("requestMetadata") or {}).get("status")
        if body.get("error"):
            raise ProviderError("not_found", str(body["error"])[:200], charged=True)
        if status != "ok":
            raise ProviderError("transient", f"status {status}", charged=False)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot | None:
        body = await request_json(ctx, "GET", f"{API}/user/me/usage", headers=_key(ctx))
        available = body.get("availableCredits")
        if available is None:
            return None
        return QuotaSnapshot(remaining={"credits": Decimal(str(available))})
