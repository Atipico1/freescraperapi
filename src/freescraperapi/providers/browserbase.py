from __future__ import annotations

from decimal import Decimal
from html.parser import HTMLParser

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    SUPPORTED, Support, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.browserbase.com/v1"


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        self._in_title = tag == "title"

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._skip and data.strip():
            self.parts.append(data.strip())


class Browserbase(Provider):
    spec = ProviderSpec(
        id="browserbase",
        name="Browserbase",
        tasks=frozenset({"extract", "search"}),
        limits=(
            Limit("fetch", "request", Decimal(1000), "month", "anniversary", unit_usd=Decimal("0.001")),
            Limit("search", "request", Decimal(1000), "month", "anniversary"),
            Limit("rpm", "request", Decimal(300), "minute"),
        ),
        overage="blocked",
        key_env=("BROWSERBASE_API_KEY",),
        quality={"extract": 0.4, "search": 0.7},
        signup_url="https://www.browserbase.com/sign-up",
        key_url="https://www.browserbase.com/settings",
        docs_url="https://docs.browserbase.com/platform/fetch/overview",
        verified=False,
    )

    def supports(self, req: Request):
        base = super().supports(req)
        if not base.ok:
            return base
        if isinstance(req, ExtractRequest):
            if req.format == "markdown":
                return Support(False, "fetch returns raw HTML only")
            if req.render_js:
                return Support(False, "fetch does not execute JavaScript")
        return SUPPORTED

    def estimate(self, req: Request) -> list[Cost]:
        bucket = "search" if isinstance(req, SearchRequest) else "fetch"
        return [*one(bucket), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        headers = {"X-BB-API-Key": ctx.api_key or ""}
        if isinstance(req, SearchRequest):
            body = await request_json(ctx, "POST", f"{API}/search", headers=headers, json={
                "query": req.query[:200], "numResults": min(req.limit, 25),
            })
            hits = [SearchHit(title=h.get("title") or h["url"], url=h["url"], published_at=h.get("publishedDate") or None)
                    for h in body.get("results") or [] if h.get("url")]
            return ProviderReply(SearchData(hits=hits))
        assert isinstance(req, ExtractRequest)
        body = await request_json(ctx, "POST", f"{API}/fetch", headers=headers, json={
            "url": str(req.url), "allowRedirects": True,
        })
        status = body.get("statusCode") or 200
        if status in (404, 410):
            raise ProviderError("not_found", f"target returned {status}", charged=True)
        if status >= 400:
            raise ProviderError("transient", f"target returned {status}", charged=True)
        content = body.get("content") or ""
        parsed = _Text()
        parsed.feed(content)
        text = "\n".join(parsed.parts)
        return ProviderReply(ExtractData(
            url=str(req.url),
            title=parsed.title.strip() or None,
            content=content if req.format == "html" else text,
            format=req.format,
        ))
