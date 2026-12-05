from __future__ import annotations

import base64
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://realtime.oxylabs.io/v1/queries"


def _auth(ctx: CallContext) -> dict[str, str]:
    """The key is `username:password` of the Web Scraper API user."""
    return {"Authorization": "Basic " + base64.b64encode((ctx.api_key or "").encode()).decode()}


class Oxylabs(Provider):
    spec = ProviderSpec(
        id="oxylabs",
        name="Oxylabs Web Scraper API",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("results", "request", Decimal(2000), "once", spend="signup_credit", unit_usd=Decimal("0.0005")),
            Limit("rpm", "request", Decimal(600), "minute"),
        ),
        # a new account gets no allowance by itself: a trial is on request, otherwise a paid plan
        overage="unknown",
        key_env=("OXYLABS_API_KEY",),
        quality={"extract": 0.85, "search": 0.85},
        signup_url="https://dashboard.oxylabs.io/en/registration",
        key_url="https://dashboard.oxylabs.io/en/api-users",
        docs_url="https://developers.oxylabs.io/products/web-api/scrape",
    )

    def estimate(self, req: Request) -> list[Cost]:
        rendered = isinstance(req, ExtractRequest) and req.render_js
        return [Cost("results", Decimal(2 if rendered else 1)), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            payload: dict = {"source": "google_search", "query": req.query, "parse": True, "limit": req.limit}
        else:
            assert isinstance(req, ExtractRequest)
            payload = {"source": "universal", "url": str(req.url)}
            if req.format != "html":
                payload["markdown"] = True
            if req.render_js:
                payload["render"] = "html"
        body = await request_json(ctx, "POST", API, headers=_auth(ctx), json=payload)
        results = body.get("results") or []
        if not results:
            raise ProviderError("transient", "empty results", charged=None)
        first = results[0]
        status = first.get("status_code")
        if status == 404:
            raise ProviderError("not_found", "target returned 404", charged=True)
        if status in (613, 614) or (isinstance(status, int) and status >= 500):
            raise ProviderError("transient", f"job status {status}", charged=False)
        content = first.get("content")
        if isinstance(req, SearchRequest):
            organic = ((content or {}).get("results") or {}).get("organic") if isinstance(content, dict) else None
            hits = [
                SearchHit(title=h.get("title") or h["url"], url=h["url"], snippet=h.get("desc"))
                for h in organic or [] if h.get("url")
            ][: req.limit]
            return ProviderReply(SearchData(hits=hits))
        if not isinstance(content, str):
            raise ProviderError("transient", "no content in response", charged=None)
        return ProviderReply(ExtractData(url=first.get("url") or str(req.url), content=content, format=req.format))
