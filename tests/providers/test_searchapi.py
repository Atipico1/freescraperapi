from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.searchapi import Searchapi
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"search_metadata": {"status": "Success"}, "organic_results": [
        {"position": 1, "title": "T", "link": "https://a.com", "snippet": "s", "date": "2026-11-14"},
        {"position": 2, "title": "U", "link": "https://b.com"}]})
    reply = await Searchapi().call(SearchRequest(query="q", limit=1, country="DE", freshness="day"), ctx_for(h))
    req = h.calls[0]
    assert req.url.path == "/api/v1/search" and req.headers["authorization"] == "Bearer test-key"
    assert dict(req.url.params) == {"engine": "google", "q": "q", "gl": "de", "time_period": "last_day"}
    assert [x.url for x in reply.data.hits] == ["https://a.com"]
    assert reply.data.hits[0].published_at.day == 14
    assert Searchapi().estimate(SearchRequest(query="q"))[0].amount == Decimal(1)


async def test_error_body_is_transient() -> None:
    with pytest.raises(ProviderError) as e:
        await Searchapi().call(SearchRequest(query="q"), ctx_for(respond(200, {"error": "Search failed"})))
    assert e.value.kind == "transient"


async def test_exhausted_balance_is_quota_exhausted() -> None:
    h = respond(429, {"error": "You have exceeded your monthly quota. Please upgrade your plan."})
    with pytest.raises(ProviderError) as e:
        await Searchapi().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_from_me() -> None:
    h = respond(200, {"account": {"remaining_searches": 87}, "api_usage": {"searches_this_hour": 1},
                      "subscription": {"period_start": "2026-12-01"}})
    snap = await Searchapi().fetch_quota(ctx_for(h))
    assert snap.remaining["searches"] == Decimal(87) and snap.period_start.day == 1
    assert h.calls[0].url.path == "/api/v1/me"
