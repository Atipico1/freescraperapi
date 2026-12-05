from __future__ import annotations

import asyncio
import time
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest

API = "https://api.hyperbrowser.ai/api"
POLL_S = 1.0


class Hyperbrowser(Provider):
    spec = ProviderSpec(
        id="hyperbrowser",
        name="Hyperbrowser",
        tasks=frozenset({"extract"}),
        limits=(
            Limit("credits", "credit", Decimal(5000), "once", spend="signup_credit", unit_usd=Decimal("0.001")),
        ),
        overage="unknown",
        key_env=("HYPERBROWSER_API_KEY",),
        quality={"extract": 0.7},
        signup_url="https://app.hyperbrowser.ai",
        key_url="https://app.hyperbrowser.ai/settings",
        docs_url="https://www.hyperbrowser.ai/docs/web-scraping/scrape",
        verified=False,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("credits")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        headers = {"x-api-key": ctx.api_key or ""}
        fmt = "html" if req.format == "html" else "markdown"
        started = await request_json(ctx, "POST", f"{API}/scrape", headers=headers, json={
            "url": str(req.url),
            "scrapeOptions": {"formats": [fmt], "onlyMainContent": fmt == "markdown"},
        })
        job = started.get("jobId")
        if not job:
            raise ProviderError("transient", "no jobId in response", charged=False)
        deadline = time.monotonic() + ctx.timeout_s
        while True:
            body = await request_json(ctx, "GET", f"{API}/scrape/{job}", headers=headers)
            status = body.get("status")
            if status == "completed":
                break
            if status in ("failed", "stopped"):
                raise ProviderError("transient", str(body.get("error"))[:200], charged=None)
            if time.monotonic() >= deadline:
                raise ProviderError("uncertain", f"scrape job {job} still {status}", charged=None)
            await asyncio.sleep(POLL_S)
        data = body.get("data") or {}
        meta = data.get("metadata") or {}
        title = meta.get("title")
        if isinstance(title, list):
            title = title[0] if title else None
        return ProviderReply(ExtractData(
            url=str(req.url), title=title, content=data.get(fmt) or "", format=req.format,
        ))
