from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.keenable import Keenable
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_maps_hits_and_sends_key_header() -> None:
    h = respond(200, {"query": "q", "mode": "pro", "results": [
        {"title": "T", "url": "https://a.com", "snippet": "s", "published_at": "2026-10-30T00:00:00Z"},
    ]})
    reply = await Keenable().call(SearchRequest(query="q", limit=5, freshness="week"), ctx_for(h))
    hit = reply.data.hits[0]
    assert hit.url == "https://a.com" and hit.snippet == "s" and hit.published_at.year == 2026
    req = h.calls[0]
    assert req.url == "https://api.keenable.ai/v1/search"
    assert req.headers["x-api-key"] == "test-key"
    body = body_of(req)
    assert body["query"] == "q" and body["max_results"] == 5 and "published_after" in body


async def test_extract_reads_first_result_as_markdown() -> None:
    h = respond(200, {"results": [{"url": "https://a.com/", "title": "A", "content": "# A", "truncated": False}]})
    reply = await Keenable().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# A" and reply.data.format == "markdown" and reply.data.title == "A"
    assert h.calls[0].url == "https://api.keenable.ai/v1/fetch"
    assert body_of(h.calls[0])["urls"] == ["https://a.com/"]


async def test_extract_entry_error_maps_to_not_found() -> None:
    h = respond(200, {"results": [{"url": "https://a.com", "error": {"status": 404, "code": "target_not_found", "message": "gone"}}]})
    with pytest.raises(ProviderError) as e:
        await Keenable().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_payment_required_is_quota_exhausted() -> None:
    with pytest.raises(ProviderError) as e:
        await Keenable().call(SearchRequest(query="q"), ctx_for(respond(402, {"error": {"code": "insufficient_credits"}})))
    assert e.value.kind == "quota_exhausted"


def test_estimate_and_html_unsupported() -> None:
    assert [(c.limit_id, c.amount) for c in Keenable().estimate(SearchRequest(query="q"))] == [("requests", Decimal(1)), ("rpm", Decimal(1))]
    assert not Keenable().supports(ExtractRequest(url="https://a.com", format="html")).ok
