from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.webscraping_ai import WebScrapingAI
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_text_endpoint_without_js() -> None:
    h = respond(200, "# Example")
    req = ExtractRequest(url="https://a.com")
    reply = await WebScrapingAI().call(req, ctx_for(h))
    assert reply.data.content == "# Example"
    sent = h.calls[0]
    assert sent.url.path == "/text"
    assert dict(sent.url.params) == {"api_key": "test-key", "url": "https://a.com/", "js": "false"}
    assert WebScrapingAI().estimate(req)[0].amount == Decimal(1)


async def test_extract_html_with_js_costs_five() -> None:
    h = respond(200, "<html></html>")
    req = ExtractRequest(url="https://a.com", format="html", render_js=True)
    await WebScrapingAI().call(req, ctx_for(h))
    assert h.calls[0].url.path == "/html" and h.calls[0].url.params["js"] == "true"
    assert WebScrapingAI().estimate(req)[0].amount == Decimal(5)


async def test_search_maps_organic_and_costs_per_page() -> None:
    h = respond(200, {"organic_results": [
        {"position": 1, "title": "Best", "link": "https://x.com", "snippet": "s", "domain": "x.com"},
    ]})
    req = SearchRequest(query="coffee", limit=25, country="US")
    reply = await WebScrapingAI().call(req, ctx_for(h))
    assert reply.data.hits[0].snippet == "s"
    sent = h.calls[0]
    assert sent.url.path == "/serp"
    assert dict(sent.url.params) == {"api_key": "test-key", "q": "coffee", "gl": "us", "pages": "3"}
    assert WebScrapingAI().estimate(req)[0].amount == Decimal(45)


async def test_out_of_credits() -> None:
    with pytest.raises(ProviderError) as e:
        await WebScrapingAI().call(ExtractRequest(url="https://a.com"), ctx_for(respond(402, {"error": "Insufficient credits"})))
    assert e.value.kind == "quota_exhausted"
