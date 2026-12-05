from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.parallel import Parallel
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"search_id": "s", "session_id": "x", "results": [
        {"url": "https://a.com", "title": "A", "publish_date": "2024-01-15", "excerpts": ["one", "two"]},
    ]})
    reply = await Parallel().call(SearchRequest(query="q", limit=3, country="KR", freshness="month"), ctx_for(h))
    hit = reply.data.hits[0]
    assert hit.snippet == "one two" and hit.published_at.year == 2024
    req = h.calls[0]
    assert req.url == "https://api.parallel.ai/v1/search"
    assert req.headers["x-api-key"] == "test-key"
    body = body_of(req)
    assert body["search_queries"] == ["q"]
    assert body["advanced_settings"]["max_results"] == 3
    assert body["advanced_settings"]["location"] == "kr"
    assert "after_date" in body["advanced_settings"]["source_policy"]


async def test_extract_prefers_full_content() -> None:
    h = respond(200, {"extract_id": "e", "session_id": "x", "errors": [], "results": [
        {"url": "https://a.com/", "title": "A", "excerpts": ["x"], "full_content": "# Full"},
    ]})
    reply = await Parallel().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Full" and reply.data.format == "markdown"
    req = h.calls[0]
    assert req.url == "https://api.parallel.ai/v1/extract"
    assert body_of(req) == {"urls": ["https://a.com/"], "advanced_settings": {"full_content": True}}


async def test_extract_error_entry_maps_to_not_found() -> None:
    h = respond(200, {"extract_id": "e", "session_id": "x", "results": [], "errors": [
        {"url": "https://a.com", "error_type": "fetch_error", "http_status_code": 404, "content": None},
    ]})
    with pytest.raises(ProviderError) as e:
        await Parallel().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_validation_error_is_invalid() -> None:
    h = respond(422, {"type": "error", "error": {"ref_id": "r", "message": "Request validation error"}})
    with pytest.raises(ProviderError) as e:
        await Parallel().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "invalid"


def test_estimate_scales_with_results_beyond_ten() -> None:
    assert Parallel().estimate(SearchRequest(query="q", limit=10))[0].amount == Decimal("0.001")
    assert Parallel().estimate(SearchRequest(query="q", limit=25))[0].amount == Decimal("0.016")
    assert Parallel().estimate(ExtractRequest(url="https://a.com"))[0].amount == Decimal("0.001")
