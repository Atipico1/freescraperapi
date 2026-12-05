from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.nimble import Nimble
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_with_render() -> None:
    h = respond(200, {"task_id": "t", "url": "https://a.com/", "status": "success", "status_code": 200,
                      "data": {"markdown": "# Hi", "html": "<h1>Hi</h1>"}, "metadata": {}})
    reply = await Nimble().call(ExtractRequest(url="https://a.com", render_js=True), ctx_for(h))
    assert reply.data.content == "# Hi" and reply.data.format == "markdown"
    req = h.calls[0]
    assert req.url == "https://sdk.nimbleway.com/v2/extract"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req) == {"url": "https://a.com/", "formats": ["markdown"], "render": True, "driver": "vx8"}


async def test_extract_html_format() -> None:
    h = respond(200, {"task_id": "t", "url": "https://a.com/", "status": "success", "data": {"html": "<p>x</p>"}, "metadata": {}})
    reply = await Nimble().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert reply.data.content == "<p>x</p>" and reply.data.format == "html"
    assert body_of(h.calls[0])["formats"] == ["html"]


async def test_extract_failed_task_in_200_body() -> None:
    h = respond(200, {"task_id": "t", "url": "https://a.com", "status": "error", "status_code": 404, "data": {}, "metadata": {}})
    with pytest.raises(ProviderError) as e:
        await Nimble().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_search_request_and_hits() -> None:
    h = respond(200, {"request_id": "r", "total_results": 1, "results": [
        {"title": "T", "url": "https://a.com", "description": "d", "content": "", "additional_data": {"publish_date": "2026-11-02"}},
    ]})
    reply = await Nimble().call(SearchRequest(query="q", limit=7, country="gb", freshness="week"), ctx_for(h))
    assert reply.data.hits[0].snippet == "d" and reply.data.hits[0].published_at.month == 11
    req = h.calls[0]
    assert req.url == "https://sdk.nimbleway.com/v2/search"
    assert body_of(req) == {"query": "q", "search_depth": "lite", "max_results": 7, "country": "GB", "time_range": "week"}


async def test_free_plan_exhausted_is_402() -> None:
    with pytest.raises(ProviderError) as e:
        await Nimble().call(SearchRequest(query="q"), ctx_for(respond(402, {"error": "Payment Required"})))
    assert e.value.kind == "quota_exhausted"


def test_estimate_is_one_call() -> None:
    assert Nimble().estimate(SearchRequest(query="q"))[0].amount == Decimal(1)
