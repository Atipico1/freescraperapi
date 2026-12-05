from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.tavily import Tavily
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"results": [{"title": "T", "url": "https://a.com", "content": "snip", "score": 0.9,
                                   "published_date": "Mon, 14 Nov 2026 10:00:00 GMT"}],
                      "usage": {"credits": 1}})
    reply = await Tavily().call(SearchRequest(query="q", limit=30, freshness="week"), ctx_for(h))
    req = h.calls[0]
    assert req.url == "https://api.tavily.com/search"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req)["max_results"] == 20 and body_of(req)["time_range"] == "week"
    assert reply.data.hits[0].snippet == "snip" and reply.data.hits[0].published_at.year == 2026
    assert [(c.limit_id, c.amount) for c in reply.cost] == [("credits", Decimal(1)), ("rpm", Decimal(1))]


async def test_extract_single_url_costs_a_fifth_credit() -> None:
    h = respond(200, {"results": [{"url": "https://a.com", "raw_content": "# Hi"}], "failed_results": []})
    r = ExtractRequest(url="https://a.com")
    reply = await Tavily().call(r, ctx_for(h))
    assert reply.data.content == "# Hi"
    assert body_of(h.calls[0])["urls"] == "https://a.com/" and h.calls[0].url.path == "/extract"
    assert Tavily().estimate(r)[0].amount == Decimal("0.2")
    assert not Tavily().supports(ExtractRequest(url="https://a.com", format="html")).ok


async def test_extract_failed_result_404_is_not_found() -> None:
    h = respond(200, {"results": [], "failed_results": [{"url": "https://a.com", "error": "404 Not Found"}]})
    with pytest.raises(ProviderError) as e:
        await Tavily().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_plan_limit_exceeded_is_quota_exhausted() -> None:
    h = respond(429, {"detail": {"error": "Your request has been blocked due to excessive requests. Plan limit exceeded; upgrade"}})
    with pytest.raises(ProviderError) as e:
        await Tavily().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_from_usage() -> None:
    h = respond(200, {"key": {"usage": 5, "limit": None}, "account": {"plan_usage": 150, "plan_limit": 1000}})
    snap = await Tavily().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(850) and h.calls[0].url.path == "/usage"
