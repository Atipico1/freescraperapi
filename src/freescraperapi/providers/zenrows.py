from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.zenrows.com/v1"


class ZenRows(Provider):
    spec = ProviderSpec(
        id="zenrows",
        name="ZenRows",
        tasks=frozenset({"extract"}),
        limits=(Limit("credits", "credit", Decimal(5000), "month", "anniversary", unit_usd=Decimal("0.000422")),),
        key_env=("ZENROWS_API_KEY",),
        quality={"extract": 0.85},
        signup_url="https://app.zenrows.com/register",
        key_url="https://app.zenrows.com/builder",
        docs_url="https://docs.zenrows.com",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, ExtractRequest)
        return one("credits", 5 if req.render_js else 1)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        params = {
            "apikey": ctx.api_key,
            "url": str(req.url),
            "js_render": "true" if req.render_js else None,
            "response_type": {"markdown": "markdown", "text": "plaintext", "html": None}[req.format],
        }
        try:
            resp = await send(ctx, "GET", f"{API}/", params=params)
        except ProviderError as exc:
            if exc.detail.startswith("HTTP 422"):
                raise ProviderError("transient", exc.detail, charged=False) from exc
            raise
        data = ExtractData(url=str(req.url), content=resp.text, format=req.format)
        return ProviderReply(data, cost=_cost(resp.headers.get("x-request-credits")))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/subscriptions/self/details", headers={"X-API-Key": ctx.api_key or ""})
        left = Decimal(str(body.get("credit_limit", 0))) - Decimal(str(body.get("usage_credits", 0)))
        start = body.get("period_starts_at")
        return QuotaSnapshot(
            remaining={"credits": max(left, Decimal(0))},
            period_start=datetime.fromisoformat(start.replace("Z", "+00:00")) if start else None,
        )


def _cost(value: str | None) -> list[Cost] | None:
    try:
        return one("credits", Decimal(value)) if value is not None else None
    except InvalidOperation:
        return None
