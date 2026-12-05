from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.brave import Brave
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"type": "search", "web": {"results": [
        {"title": "T", "url": "https://a.com", "description": "d", "page_age": "2026-11-14T00:00:00"}]}})
    reply = await Brave().call(SearchRequest(query="q r", limit=50, country="kr", freshness="week"), ctx_for(h))
    req = h.calls[0]
    assert req.method == "GET" and req.url.path == "/res/v1/web/search"
    assert req.headers["x-subscription-token"] == "test-key"
    assert dict(req.url.params) == {"q": "q r", "count": "20", "country": "KR", "freshness": "pw"}
    assert reply.data.hits[0].snippet == "d" and reply.data.hits[0].published_at.day == 14
    assert Brave().estimate(SearchRequest(query="q"))[0].amount == Decimal(1)


async def test_unsupported_country_is_omitted_and_no_web_block_is_empty() -> None:
    h = respond(200, {"type": "search"})
    reply = await Brave().call(SearchRequest(query="q", country="vn"), ctx_for(h))
    assert "country" not in h.calls[0].url.params and reply.data.hits == []


def test_results_are_not_cacheable() -> None:
    assert Brave.spec.cacheable is False and Brave.spec.overage == "billed"


async def test_rate_limit_maps() -> None:
    h = respond(429, {"error": {"code": "RATE_LIMITED"}}, headers={"retry-after": "1"})
    with pytest.raises(ProviderError) as e:
        await Brave().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "rate_limited" and e.value.retry_after_s == 1
