from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scraperapi import ScraperAPI
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_and_cost_header() -> None:
    h = respond(200, "# Hi", {"sa-credit-cost": "1"})
    reply = await ScraperAPI().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    p = h.calls[0].url.params
    assert h.calls[0].url.host == "api.scraperapi.com"
    assert p["api_key"] == "test-key" and p["output_format"] == "markdown" and "render" not in p
    assert reply.data.content == "# Hi" and reply.cost[0].amount == Decimal(1)


async def test_render_and_domain_multipliers_in_estimate() -> None:
    p = ScraperAPI()
    assert p.estimate(ExtractRequest(url="https://a.com", render_js=True))[0].amount == Decimal(10)
    assert p.estimate(ExtractRequest(url="https://www.amazon.com/dp/x"))[0].amount == Decimal(5)
    assert p.estimate(ExtractRequest(url="https://www.google.com/search?q=x"))[0].amount == Decimal(25)
    h = respond(200, "<html/>")
    await p.call(ExtractRequest(url="https://a.com", format="html", render_js=True), ctx_for(h))
    assert h.calls[0].url.params["render"] == "true" and "output_format" not in h.calls[0].url.params


async def test_search_maps_organic_results() -> None:
    body = {"organic_results": [{"position": 1, "title": "X", "link": "https://x.com", "snippet": "d", "displayed_link": "x.com"}]}
    h = respond(200, body)
    req = SearchRequest(query="best shoes", country="US", limit=5)
    reply = await ScraperAPI().call(req, ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/structured/google/search"
    assert r.url.params["query"] == "best shoes" and r.url.params["country_code"] == "us" and r.url.params["api_key"] == "test-key"
    assert reply.data.hits[0].url == "https://x.com" and reply.data.hits[0].snippet == "d"
    assert ScraperAPI().estimate(req)[0].amount == Decimal(25)


async def test_credit_exhausted_403() -> None:
    with pytest.raises(ProviderError) as e:
        await ScraperAPI().call(ExtractRequest(url="https://a.com"), ctx_for(respond(403, "You have exceeded your API credit limit")))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    h = respond(200, {"requestCount": 40, "requestLimit": 1000, "failedRequestCount": 2, "concurrentRequests": 0})
    snap = await ScraperAPI().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(960)
    assert h.calls[0].url.path == "/account"
