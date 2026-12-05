from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.exa import Exa
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_uses_lite_with_highlights_and_reports_cost() -> None:
    h = respond(200, {"results": [{"title": "T", "url": "https://a.com", "publishedDate": "2026-11-14",
                                   "highlights": ["one", "two"]}],
                      "costDollars": {"total": 0.005}})
    req = SearchRequest(query="q", limit=5)
    reply = await Exa().call(req, ctx_for(h))
    sent = h.calls[0]
    assert sent.url == "https://api.exa.ai/search" and sent.headers["authorization"] == "Bearer test-key"
    assert body_of(sent) == {"query": "q", "numResults": 5, "type": "lite", "contents": {"highlights": True}}
    assert reply.data.hits[0].snippet == "one two" and reply.data.hits[0].published_at.day == 14
    assert reply.cost[0].amount == Decimal("0.005")
    assert Exa().estimate(req)[0].amount == Decimal("0.009")


async def test_search_with_country_and_freshness_switches_to_auto() -> None:
    h = respond(200, {"results": []})
    await Exa().call(SearchRequest(query="q", country="kr", freshness="day"), ctx_for(h))
    body = body_of(h.calls[0])
    assert body["type"] == "auto" and body["userLocation"] == "KR" and "startPublishedDate" in body


async def test_extract_maps_text_and_cost() -> None:
    h = respond(200, {"results": [{"url": "https://a.com/", "title": "A", "text": "# Hi"}],
                      "statuses": [{"id": "https://a.com/", "status": "success"}],
                      "costDollars": {"total": 0.001}})
    reply = await Exa().call(ExtractRequest(url="https://a.com", render_js=True), ctx_for(h))
    assert reply.data.content == "# Hi" and reply.data.title == "A"
    assert h.calls[0].url.path == "/contents"
    assert body_of(h.calls[0]) == {"urls": ["https://a.com/"], "text": True, "maxAgeHours": 0}


async def test_extract_status_404_is_not_found() -> None:
    h = respond(200, {"results": [], "statuses": [{"id": "u", "status": "error",
                                                    "error": {"tag": "CRAWL_NOT_FOUND", "httpStatusCode": 404}}]})
    with pytest.raises(ProviderError) as e:
        await Exa().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_out_of_credits_is_quota_exhausted() -> None:
    h = respond(402, {"requestId": "r", "error": "Insufficient credits", "tag": "NO_MORE_CREDITS"})
    with pytest.raises(ProviderError) as e:
        await Exa().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"
