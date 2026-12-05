from __future__ import annotations

import base64
from decimal import Decimal
from urllib.parse import urlencode, urljoin

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.zyte.com/v1/extract"
HTTP_WORST_USD = Decimal("0.00127")
BROWSER_WORST_USD = Decimal("0.01598")
_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}


def _auth(ctx: CallContext) -> dict[str, str]:
    token = base64.b64encode(f"{ctx.api_key or ''}:".encode()).decode()
    return {"Authorization": f"Basic {token}"}


class Zyte(Provider):
    spec = ProviderSpec(
        id="zyte",
        name="Zyte API",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("usd", "usd", Decimal(5), "once", spend="signup_credit", unit_usd=Decimal(1)),
            Limit("rpm", "request", Decimal(3000), "minute"),
        ),
        key_env=("ZYTE_API_KEY",),
        quality={"extract": 0.9, "search": 0.7},
        signup_url="https://app.zyte.com/account/signup/zyteapi",
        key_url="https://app.zyte.com/o/zyte-api/api-access",
        docs_url="https://docs.zyte.com/zyte-api/usage/reference.html",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        browser = isinstance(req, ExtractRequest) and req.render_js
        return [Cost("usd", BROWSER_WORST_USD if browser else HTTP_WORST_USD), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        source = "browserHtml" if req.render_js else "httpResponseBody"
        payload: dict = {"url": str(req.url)}
        if req.format == "html":
            payload[source] = True
        else:
            payload["markdown"] = True
            payload["markdownOptions"] = {"extractFrom": source}
        body = await request_json(ctx, "POST", API, headers=_auth(ctx), json=payload)
        if req.format == "html":
            raw = body.get(source)
            content = base64.b64decode(raw).decode("utf-8", "replace") if raw and source == "httpResponseBody" else raw
        else:
            content = body.get("markdown")
        if not isinstance(content, str):
            raise ProviderError("transient", "no content in response", charged=None)
        return ProviderReply(ExtractData(url=body.get("url") or str(req.url), content=content, format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        query = {"q": req.query, "num": req.limit}
        if req.country:
            query["gl"] = req.country.lower()
        if req.freshness:
            query["tbs"] = _TBS[req.freshness]
        body = await request_json(ctx, "POST", API, headers=_auth(ctx), json={
            "url": f"https://www.google.com/search?{urlencode(query)}", "serp": True,
        })
        serp = body.get("serp") or body
        hits = [
            SearchHit(
                title=h.get("name") or h["url"], url=urljoin("https://www.google.com/", h["url"]),
                snippet=h.get("description"),
            )
            for h in serp.get("organicResults") or [] if h.get("url")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))
