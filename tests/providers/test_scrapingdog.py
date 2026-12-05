from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scrapingdog import Scrapingdog
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_params() -> None:
    h = respond(200, "# Hi")
    reply = await Scrapingdog().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    p = h.calls[0].url.params
    assert h.calls[0].url.host == "api.scrapingdog.com" and h.calls[0].url.path == "/scrape"
    assert p["api_key"] == "test-key" and p["formats"] == "markdown" and p["dynamic"] == "false"
    assert reply.data.content == "# Hi"


async def test_extract_unwraps_json_markdown_and_render_costs_five() -> None:
    h = respond(200, {"markdown": "# Wrapped"})
    req = ExtractRequest(url="https://a.com", render_js=True)
    reply = await Scrapingdog().call(req, ctx_for(h))
    assert h.calls[0].url.params["dynamic"] == "true"
    assert reply.data.content == "# Wrapped"
    assert Scrapingdog().estimate(req)[0].amount == Decimal(5)


async def test_extract_html_omits_formats() -> None:
    h = respond(200, "<html/>")
    await Scrapingdog().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert "formats" not in h.calls[0].url.params


async def test_search_maps_organic_results() -> None:
    body = {"organic_results": [{"title": "X", "link": "https://x.com", "displayed_link": "x.com", "snippet": "d", "rank": 1}]}
    h = respond(200, body)
    req = SearchRequest(query="football", country="GB")
    reply = await Scrapingdog().call(req, ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/google"
    assert r.url.params["query"] == "football" and r.url.params["country"] == "gb" and r.url.params["api_key"] == "test-key"
    assert reply.data.hits[0].title == "X" and reply.data.hits[0].snippet == "d"
    assert Scrapingdog().estimate(req)[0].amount == Decimal(5)


async def test_concurrency_429_is_rate_limited() -> None:
    with pytest.raises(ProviderError) as e:
        await Scrapingdog().call(ExtractRequest(url="https://a.com"), ctx_for(respond(429, {"message": "Too many concurrent requests"})))
    assert e.value.kind == "rate_limited"


async def test_fetch_quota() -> None:
    h = respond(200, {"threadCount": 0, "requestLimit": 100, "requestUsed": 12, "pack": "free"})
    snap = await Scrapingdog().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(88)
