from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.cloro import Cloro
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio

SERP = {"success": True, "result": {"organicResults": [
    {"position": 1, "title": "Rust", "link": "https://a.com", "snippet": "s", "date": "Aug 2, 2026"},
    {"position": 2, "title": "B", "link": "https://b.com", "snippet": None},
]}}


async def test_search_request_and_hits_and_charged_header() -> None:
    h = respond(200, SERP, headers={"X-Credits-Charged": "7"})
    reply = await Cloro().call(SearchRequest(query="q", limit=15, country="kr"), ctx_for(h))
    assert [x.url for x in reply.data.hits] == ["https://a.com", "https://b.com"]
    assert reply.data.hits[0].published_at.year == 2026
    assert reply.cost[0].amount == Decimal(7)
    req = h.calls[0]
    assert req.url == "https://api.cloro.dev/v1/monitor/google"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req) == {"query": "q", "country": "KR", "pages": 2}


def test_estimate_is_five_plus_two_per_extra_page() -> None:
    assert Cloro().estimate(SearchRequest(query="q", limit=10))[0].amount == Decimal(5)
    assert Cloro().estimate(SearchRequest(query="q", limit=30))[0].amount == Decimal(9)
    assert not Cloro().supports(SearchRequest(query="q", freshness="day")).ok


async def test_insufficient_credits_is_quota_exhausted() -> None:
    h = respond(403, {"error": {"code": "INSUFFICIENT_CREDITS", "message": "no credits"}})
    with pytest.raises(ProviderError) as e:
        await Cloro().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_reads_remaining() -> None:
    h = respond(200, {"remaining": 480, "perCycle": None, "cycleResetsAt": None})
    snap = await Cloro().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(480)
    assert h.calls[0].url == "https://api.cloro.dev/v1/credits"
