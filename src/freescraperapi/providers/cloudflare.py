from __future__ import annotations

import math
import os
import re
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, one, send,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.cloudflare.com/client/v4/accounts"
EST_SECONDS = 10
_TITLE = re.compile(r"\A---\n(?:.*\n)*?title:\s*(.+)\n(?:.*\n)*?---\n", re.IGNORECASE)


class Cloudflare(Provider):
    spec = ProviderSpec(
        id="cloudflare",
        name="Cloudflare Browser Rendering",
        tasks=frozenset({"extract"}),
        limits=(
            Limit("browser_seconds", "second", Decimal(600), "day", unit_usd=Decimal("0.000025")),
            Limit("rate", "request", Decimal(6), "minute"),
        ),
        overage="blocked",
        key_env=("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"),
        quality={"extract": 0.7},
        signup_url="https://dash.cloudflare.com/sign-up",
        key_url="https://dash.cloudflare.com/profile/api-tokens",
        docs_url="https://developers.cloudflare.com/browser-run/quick-actions/markdown-endpoint/",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return [Cost("browser_seconds", Decimal(EST_SECONDS)), *one("rate")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        account = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        if not account:
            raise ProviderError("auth", "CLOUDFLARE_ACCOUNT_ID is not set", charged=False)
        endpoint = "content" if req.format == "html" else "markdown"
        resp = await send(
            ctx, "POST", f"{API}/{account}/browser-rendering/{endpoint}",
            headers=bearer(ctx), json={"url": str(req.url)},
        )
        try:
            body = resp.json()
        except ValueError as exc:
            raise ProviderError("transient", "non-JSON response", charged=None) from exc
        if not body.get("success"):
            errors = body.get("errors") or []
            code = errors[0].get("code") if errors else None
            detail = str(errors[0].get("message") if errors else body)[:200]
            kind = "rate_limited" if code == 2001 else "transient"
            raise ProviderError(kind, detail, charged=None)
        content = body.get("result") or ""
        title = None
        if endpoint == "markdown" and (m := _TITLE.match(content)):
            title = m.group(1).strip().strip("\"'")
        used_ms = resp.headers.get("x-browser-ms-used")
        cost = None
        if used_ms and used_ms.isdigit():
            cost = [Cost("browser_seconds", Decimal(math.ceil(int(used_ms) / 1000))), *one("rate")]
        return ProviderReply(
            ExtractData(url=str(req.url), title=title, content=content, format=req.format),
            cost=cost,
        )
