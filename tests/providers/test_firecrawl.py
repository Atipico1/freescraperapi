from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.firecrawl import Firecrawl
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_normalizes_markdown() -> None:
    h = respond(200, {"success": True, "data": {"markdown": "# Hi", "metadata": {"title": "T", "url": "https://a.com/", "statusCode": 200}}})
    reply = await Firecrawl().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Hi" and reply.data.title == "T"
    req = h.calls[0]
    assert req.url == "https://api.firecrawl.dev/v2/scrape"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req)["formats"] == ["markdown"]


async def test_search_maps_hits_and_costs_two_credits_per_ten() -> None:
    h = respond(200, {"success": True, "data": {"web": [{"url": "https://x.com", "title": "X", "description": "d"}]}})
    req = SearchRequest(query="q", limit=15)
    reply = await Firecrawl().call(req, ctx_for(h))
    assert reply.data.hits[0].url == "https://x.com"
    assert Firecrawl().estimate(req)[0].amount == Decimal(4)


async def test_payment_required_is_quota_exhausted() -> None:
    with pytest.raises(ProviderError) as e:
        await Firecrawl().call(ExtractRequest(url="https://a.com"), ctx_for(respond(402, {"error": "Insufficient credits"})))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_reads_remaining_and_period() -> None:
    h = respond(200, {"success": True, "data": {"remainingCredits": 990, "planCredits": 1000, "billingPeriodStart": "2026-12-02T06:49:36.771Z"}})
    snap = await Firecrawl().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(990)
    assert snap.period_start.day == 2
