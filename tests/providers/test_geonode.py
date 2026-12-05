from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.geonode import Geonode
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_and_charged_tokens() -> None:
    h = respond(200, {"data": {"markdown": "# Hi"}, "metadata": {"url": "https://a.com/", "http_status": 200}, "tokens_charged": 1})
    reply = await Geonode().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Hi"
    assert reply.cost[0].limit_id == "requests" and reply.cost[0].amount == Decimal(1)
    req = h.calls[0]
    assert str(req.url) == "https://scraper.geonode.io/v1/extract"
    assert req.headers["x-api-key"] == "test-key"
    assert body_of(req) == {"url": "https://a.com/", "formats": ["markdown"], "render_js": False, "processing_mode": "sync"}


async def test_extract_html_format() -> None:
    h = respond(200, {"data": {"html": "<p>x</p>"}, "metadata": {"http_status": 200}})
    reply = await Geonode().call(ExtractRequest(url="https://a.com", format="html", render_js=True), ctx_for(h))
    assert reply.data.content == "<p>x</p>"
    assert body_of(h.calls[0])["formats"] == ["html"] and body_of(h.calls[0])["render_js"] is True


async def test_search_maps_results() -> None:
    h = respond(200, {"job_id": "j", "results": [
        {"position": 1, "title": "T", "url": "https://x.com", "snippet": "s"},
        {"position": 2, "title": "U", "url": "https://y.com", "snippet": "t"},
    ]})
    reply = await Geonode().call(SearchRequest(query="best practice", limit=5, freshness="week"), ctx_for(h))
    assert [x.url for x in reply.data.hits] == ["https://x.com", "https://y.com"]
    assert str(h.calls[0].url) == "https://scraper.geonode.io/v1/search"
    assert body_of(h.calls[0]) == {"query": "best practice", "time_range": "week"}


async def test_empty_search_is_not_charged() -> None:
    reply = await Geonode().call(SearchRequest(query="zzz"), ctx_for(respond(200, {"results": []})))
    assert reply.cost == []


async def test_payment_required_is_quota_exhausted() -> None:
    with pytest.raises(ProviderError) as e:
        await Geonode().call(ExtractRequest(url="https://a.com"), ctx_for(respond(402, {"code": "NO_TOKENS"})))
    assert e.value.kind == "quota_exhausted"
