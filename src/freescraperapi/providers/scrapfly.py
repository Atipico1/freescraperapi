from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.scrapfly.io"


class Scrapfly(Provider):
    spec = ProviderSpec(
        id="scrapfly",
        name="Scrapfly",
        tasks=frozenset({"extract"}),
        limits=(Limit("credits", "credit", Decimal(1000), "month", "anniversary", unit_usd=Decimal("0.0001")),),
        key_env=("SCRAPFLY_API_KEY",),
        quality={"extract": 0.85},
        signup_url="https://scrapfly.io/register",
        key_url="https://scrapfly.io/dashboard",
        docs_url="https://scrapfly.io/docs",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, ExtractRequest)
        return one("credits", 6 if req.render_js else 1)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        params = {
            "key": ctx.api_key,
            "url": str(req.url),
            "render_js": "true" if req.render_js else None,
            "format": {"markdown": "markdown", "text": "text", "html": None}[req.format],
        }
        try:
            resp = await send(ctx, "GET", f"{API}/scrape", params=params)
        except ProviderError as exc:
            if exc.kind == "invalid" and exc.detail.startswith("HTTP 422"):
                raise ProviderError("transient", exc.detail, charged=False) from exc
            raise
        try:
            body = resp.json()
        except ValueError as exc:
            raise ProviderError("transient", "non-JSON response", charged=None) from exc
        result = body.get("result") or {}
        error = result.get("error")
        if error:
            raise ProviderError("transient", str(error.get("code") or error)[:200], charged=None)
        if result.get("status_code") in (404, 410):
            raise ProviderError("not_found", "target returned 404", charged=True)
        data = ExtractData(url=result.get("url") or str(req.url), content=result.get("content") or "", format=req.format)
        remaining = _decimal(resp.headers.get("x-scrapfly-remaining-api-credit"))
        cost = _decimal(resp.headers.get("x-scrapfly-api-cost"))
        return ProviderReply(
            data,
            cost=one("credits", cost) if cost is not None else None,
            remaining={"credits": remaining} if remaining is not None else {},
        )

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/account", params={"key": ctx.api_key})
        sub = body.get("subscription") or {}
        scrape = (sub.get("usage") or {}).get("scrape") or {}
        left = scrape.get("remaining")
        if left is None:
            left = Decimal(str(scrape.get("limit", 0))) - Decimal(str(scrape.get("current", 0)))
        start = (sub.get("period") or {}).get("start")
        return QuotaSnapshot(
            remaining={"credits": max(Decimal(str(left)), Decimal(0))},
            period_start=datetime.fromisoformat(start.replace("Z", "+00:00")) if start else None,
        )


def _decimal(value: str | None) -> Decimal | None:
    try:
        return Decimal(value) if value is not None else None
    except InvalidOperation:
        return None
