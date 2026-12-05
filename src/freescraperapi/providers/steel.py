from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.steel.dev/v1"
EST_USD = Decimal("0.006")


class Steel(Provider):
    spec = ProviderSpec(
        id="steel",
        name="Steel",
        tasks=frozenset({"extract"}),
        limits=(
            Limit("usd", "usd", Decimal(30), "once", spend="signup_credit", unit_usd=Decimal(1)),
            Limit("rpm", "request", Decimal(20), "minute"),
        ),
        overage="blocked",
        key_env=("STEEL_API_KEY",),
        quality={"extract": 0.7},
        signup_url="https://app.steel.dev",
        key_url="https://app.steel.dev/settings/api-keys",
        docs_url="https://docs.steel.dev/api-reference",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return [Cost("usd", EST_USD), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        fmt = "html" if req.format == "html" else "markdown"
        body = await request_json(ctx, "POST", f"{API}/scrape", headers={"steel-api-key": ctx.api_key or ""}, json={
            "url": str(req.url), "format": [fmt],
        })
        meta = body.get("metadata") or {}
        status = meta.get("statusCode") or meta.get("status_code")
        if status in (404, 410):
            raise ProviderError("not_found", f"target returned {status}", charged=True)
        return ProviderReply(ExtractData(
            url=meta.get("urlSource") or meta.get("url_source") or str(req.url),
            title=meta.get("title"),
            content=(body.get("content") or {}).get(fmt) or "",
            format=req.format,
        ))
