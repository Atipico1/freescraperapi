from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.serper import Serper
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_hits_and_reported_credits() -> None:
    h = respond(200, {"searchParameters": {"q": "q"}, "organic": [
        {"title": "T", "link": "https://a.com", "snippet": "s", "position": 1, "date": "2026-11-14"}],
        "credits": 2})
    req = SearchRequest(query="q", limit=20, country="KR", freshness="week")
    reply = await Serper().call(req, ctx_for(h))
    sent = h.calls[0]
    assert sent.url == "https://google.serper.dev/search" and sent.headers["x-api-key"] == "test-key"
    assert body_of(sent) == {"q": "q", "num": 20, "gl": "kr", "tbs": "qdr:w"}
    assert reply.data.hits[0].snippet == "s" and reply.data.hits[0].published_at.day == 14
    assert reply.cost[0].amount == Decimal(2)
    assert Serper().estimate(SearchRequest(query="q"))[0].amount == Decimal(1)
    assert Serper().estimate(req)[0].amount == Decimal(2)


async def test_missing_credits_falls_back_to_estimate() -> None:
    reply = await Serper().call(SearchRequest(query="q"), ctx_for(respond(200, {"organic": []})))
    assert reply.cost is None and reply.data.hits == []


async def test_bad_key_is_auth() -> None:
    h = respond(403, {"message": "Unauthorized.", "statusCode": 403})
    with pytest.raises(ProviderError) as e:
        await Serper().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "auth"


async def test_out_of_credits_is_quota_exhausted() -> None:
    h = respond(400, {"message": "Not enough credits", "statusCode": 400})
    with pytest.raises(ProviderError) as e:
        await Serper().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"
