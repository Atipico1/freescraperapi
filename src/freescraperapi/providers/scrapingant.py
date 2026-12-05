from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.scrapingant.com/v2"


class ScrapingAnt(Provider):
    spec = ProviderSpec(
        id="scrapingant",
        name="ScrapingAnt",
        tasks=frozenset({"extract"}),
        limits=(Limit("credits", "credit", Decimal(10000), "month", "anniversary", unit_usd=Decimal("0.00019")),),
        key_env=("SCRAPINGANT_API_KEY",),
        quality={"extract": 0.7},
        signup_url="https://app.scrapingant.com/signup",
        key_url="https://app.scrapingant.com/dashboard",
        docs_url="https://docs.scrapingant.com",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, ExtractRequest)
        return one("credits", 10 if req.render_js else 1)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        markdown = req.format != "html"
        params = {"url": str(req.url), "browser": "true" if req.render_js else "false"}
        headers = {"x-api-key": ctx.api_key or ""}
        try:
            resp = await send(ctx, "GET", f"{API}/{'markdown' if markdown else 'general'}", headers=headers, params=params)
        except ProviderError as exc:
            if exc.detail == "HTTP 409":
                raise ProviderError("rate_limited", "concurrency limit", charged=False) from exc
            raise
        if markdown:
            try:
                body = resp.json()
            except ValueError as exc:
                raise ProviderError("transient", "non-JSON response", charged=None) from exc
            data = ExtractData(url=body.get("url") or str(req.url), content=body.get("markdown") or "", format=req.format)
        else:
            data = ExtractData(url=str(req.url), content=resp.text, format="html")
        return ProviderReply(data, cost=_cost(resp.headers.get("ant-credits-cost")))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/usage", headers={"x-api-key": ctx.api_key or ""})
        start = body.get("start_date")
        return QuotaSnapshot(
            remaining={"credits": Decimal(str(body.get("remained_credits", 0)))},
            period_start=datetime.fromisoformat(start).replace(tzinfo=timezone.utc) if start else None,
        )


def _cost(value: str | None) -> list[Cost] | None:
    try:
        return one("credits", Decimal(value)) if value is not None else None
    except InvalidOperation:
        return None
