from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scrapingbee import ScrapingBee
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_disables_js_by_default() -> None:
    h = respond(200, "# Hi", {"Spb-cost": "1", "Spb-resolved-url": "https://a.com/x"})
    reply = await ScrapingBee().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    r = h.calls[0]
    assert r.url.host == "app.scrapingbee.com" and r.url.path == "/api/v1/"
    assert r.headers["authorization"] == "Bearer test-key"
    assert r.url.params["render_js"] == "false" and r.url.params["return_page_markdown"] == "true"
    assert reply.data.content == "# Hi" and reply.data.url == "https://a.com/x"
    assert reply.cost[0].amount == Decimal(1)


async def test_render_js_costs_five_and_text_format() -> None:
    h = respond(200, "plain", {"Spb-cost": "5"})
    req = ExtractRequest(url="https://a.com", format="text", render_js=True)
    await ScrapingBee().call(req, ctx_for(h))
    p = h.calls[0].url.params
    assert p["render_js"] == "true" and p["return_page_text"] == "true" and "return_page_markdown" not in p
    assert ScrapingBee().estimate(req)[0].amount == Decimal(5)


async def test_search_maps_organic_results_and_costs_ten_per_page() -> None:
    body = {"organic_results": [{"position": 1, "title": "X", "url": "https://x.com", "description": "d"}]}
    h = respond(200, body, {"Spb-cost": "10"})
    req = SearchRequest(query="q", limit=10, country="de", freshness="week")
    reply = await ScrapingBee().call(req, ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/api/v1/google" and r.headers["authorization"] == "Bearer test-key"
    assert r.url.params["search"] == "q" and r.url.params["country_code"] == "de" and r.url.params["date_range"] == "past_week"
    assert reply.data.hits[0].url == "https://x.com" and reply.data.hits[0].snippet == "d"
    assert ScrapingBee().estimate(req)[0].amount == Decimal(10)
    assert ScrapingBee().estimate(SearchRequest(query="q", limit=25))[0].amount == Decimal(30)


async def test_401_no_credit_is_quota_exhausted() -> None:
    with pytest.raises(ProviderError) as e:
        await ScrapingBee().call(ExtractRequest(url="https://a.com"), ctx_for(respond(401, "No more credit available")))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    h = respond(200, {"max_api_credit": 1000, "used_api_credit": 15, "max_concurrency": 5, "current_concurrency": 0, "renewal_subscription_date": "2027-01-02T00:00:00"})
    snap = await ScrapingBee().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(985)
    assert h.calls[0].url.path == "/api/v1/usage"
