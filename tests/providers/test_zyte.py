import base64
from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.zyte import Zyte
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_with_basic_auth() -> None:
    h = respond(200, {"url": "https://a.com/", "statusCode": 200, "markdown": "# Hi"})
    reply = await Zyte().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Hi"
    req = h.calls[0]
    assert str(req.url) == "https://api.zyte.com/v1/extract"
    assert req.headers["authorization"] == "Basic " + base64.b64encode(b"test-key:").decode()
    assert body_of(req) == {"url": "https://a.com/", "markdown": True, "markdownOptions": {"extractFrom": "httpResponseBody"}}


async def test_extract_html_decodes_http_body() -> None:
    h = respond(200, {"url": "https://a.com/", "httpResponseBody": base64.b64encode(b"<p>x</p>").decode()})
    reply = await Zyte().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert reply.data.content == "<p>x</p>"
    assert body_of(h.calls[0]) == {"url": "https://a.com/", "httpResponseBody": True}


async def test_extract_html_rendered_uses_browser_html() -> None:
    h = respond(200, {"browserHtml": "<p>y</p>"})
    req = ExtractRequest(url="https://a.com", format="html", render_js=True)
    reply = await Zyte().call(req, ctx_for(h))
    assert reply.data.content == "<p>y</p>"
    assert Zyte().estimate(req)[0].amount > Zyte().estimate(ExtractRequest(url="https://a.com"))[0].amount


async def test_search_uses_serp_extraction() -> None:
    h = respond(200, {"url": "u", "serp": {"organicResults": [
        {"url": "https://x.com", "name": "X", "description": "d", "rank": 1},
    ]}})
    reply = await Zyte().call(SearchRequest(query="q r", country="gb"), ctx_for(h))
    assert reply.data.hits[0].title == "X"
    sent = body_of(h.calls[0])
    assert sent["serp"] is True and sent["url"].startswith("https://www.google.com/search?q=q+r")


async def test_search_makes_relative_google_links_absolute() -> None:
    h = respond(200, {"url": "u", "serp": {"organicResults": [{"url": "/goto?url=abc", "name": "X"}]}})
    reply = await Zyte().call(SearchRequest(query="q"), ctx_for(h))
    assert reply.data.hits[0].url == "https://www.google.com/goto?url=abc"


async def test_estimate_includes_usd_and_rpm() -> None:
    cost = Zyte().estimate(ExtractRequest(url="https://a.com"))
    assert {c.limit_id for c in cost} == {"usd", "rpm"}
    assert next(c for c in cost if c.limit_id == "usd").amount == Decimal("0.00127")


async def test_rate_limited() -> None:
    body = {"status": 429, "type": "/limits/over-user-limit", "title": "Rate limit exceeded"}
    with pytest.raises(ProviderError) as e:
        await Zyte().call(ExtractRequest(url="https://a.com"), ctx_for(respond(429, body, {"retry-after": "3"})))
    assert e.value.kind == "rate_limited" and e.value.retry_after_s == 3
