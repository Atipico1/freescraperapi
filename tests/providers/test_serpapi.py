from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.serpapi import Serpapi
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"search_metadata": {"status": "Success"}, "organic_results": [
        {"position": 1, "title": "T", "link": "https://a.com", "snippet": "s", "date": "3 days ago"},
        {"position": 2, "title": "U", "link": "https://b.com", "snippet": "t"}]})
    reply = await Serpapi().call(SearchRequest(query="q", limit=1, country="US", freshness="month"), ctx_for(h))
    req = h.calls[0]
    assert req.url.path == "/search.json"
    assert dict(req.url.params) == {"api_key": "test-key", "engine": "google", "q": "q", "gl": "us", "tbs": "qdr:m"}
    assert [x.url for x in reply.data.hits] == ["https://a.com"]
    assert reply.data.hits[0].published_at is None
    assert [(c.limit_id, c.amount) for c in Serpapi().estimate(SearchRequest(query="q"))] == [
        ("searches", Decimal(1)), ("hourly", Decimal(1))]


async def test_no_results_error_body_is_empty_hits() -> None:
    h = respond(200, {"error": "Google hasn't returned any results for this query."})
    reply = await Serpapi().call(SearchRequest(query="q"), ctx_for(h))
    assert reply.data.hits == []


async def test_out_of_searches_is_quota_exhausted() -> None:
    h = respond(429, {"error": "Your account has run out of searches."})
    with pytest.raises(ProviderError) as e:
        await Serpapi().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"


async def test_invalid_key_is_auth() -> None:
    h = respond(401, {"error": "Invalid API key. Your API key should be here: https://serpapi.com/manage-api-key"})
    with pytest.raises(ProviderError) as e:
        await Serpapi().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "auth"


async def test_fetch_quota_from_account_api() -> None:
    h = respond(200, {"total_searches_left": 240, "account_rate_limit_per_hour": 50, "this_hour_searches": 3})
    snap = await Serpapi().fetch_quota(ctx_for(h))
    assert snap.remaining == {"searches": Decimal(240), "hourly": Decimal(47)}
    assert h.calls[0].url.path == "/account.json"
