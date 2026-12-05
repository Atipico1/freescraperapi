from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.decodo import Decodo
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_requests_markdown() -> None:
    h = respond(200, {"results": [{"content": "# Hi", "status_code": 200, "headers": {}}]})
    reply = await Decodo().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Hi"
    req = h.calls[0]
    assert str(req.url) == "https://data.decodo.com/v1/scrape"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req) == {"url": "https://a.com/", "proxy_pool": "standard", "markdown": True}


async def test_extract_render_js_sets_headless_and_premium() -> None:
    h = respond(200, {"results": [{"content": "<p>x</p>", "status_code": 200}]})
    await Decodo().call(ExtractRequest(url="https://a.com", format="html", render_js=True), ctx_for(h))
    assert body_of(h.calls[0]) == {"url": "https://a.com/", "proxy_pool": "premium", "headless": "html"}


async def test_extract_target_404_is_not_found() -> None:
    h = respond(200, {"results": [{"content": "", "status_code": 404}]})
    with pytest.raises(ProviderError) as e:
        await Decodo().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_search_maps_organic() -> None:
    h = respond(200, {"status": "done", "organic": [
        {"link": "https://x.com", "title": "X", "description": "d", "rank": 1},
        {"link": "https://y.com", "title": "Y", "description": "e", "rank": 2},
    ]})
    req = SearchRequest(query="laptop", limit=1, country="de")
    reply = await Decodo().call(req, ctx_for(h))
    assert [x.url for x in reply.data.hits] == ["https://x.com"]
    assert str(h.calls[0].url) == "https://data.decodo.com/v1/search"
    assert body_of(h.calls[0]) == {"query": "laptop", "geo": "DE"}
    assert Decodo().estimate(req)[0].amount == Decimal(1)


async def test_rate_limit_maps() -> None:
    with pytest.raises(ProviderError) as e:
        await Decodo().call(SearchRequest(query="q"), ctx_for(respond(429, {"message": "Too many requests"})))
    assert e.value.kind == "rate_limited"
