import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.browserbase import Browserbase
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio

HTML = "<html><head><title>Hi</title><style>p{}</style></head><body><p>Hello</p><script>x()</script></body></html>"


async def test_extract_html_and_text() -> None:
    h = respond(200, {"id": "a", "statusCode": 200, "headers": {}, "content": HTML, "contentType": "text/html", "encoding": "utf-8"})
    reply = await Browserbase().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert reply.data.content == HTML and reply.data.title == "Hi"
    req = h.calls[0]
    assert str(req.url) == "https://api.browserbase.com/v1/fetch"
    assert req.headers["x-bb-api-key"] == "test-key"
    assert body_of(req)["url"] == "https://a.com/"
    text = await Browserbase().call(ExtractRequest(url="https://a.com", format="text"), ctx_for(h))
    assert text.data.content == "Hello"


async def test_markdown_and_js_unsupported() -> None:
    assert not Browserbase().supports(ExtractRequest(url="https://a.com")).ok
    assert not Browserbase().supports(ExtractRequest(url="https://a.com", format="text", render_js=True)).ok
    assert Browserbase().supports(ExtractRequest(url="https://a.com", format="text")).ok


async def test_target_404_is_not_found() -> None:
    h = respond(200, {"statusCode": 404, "content": ""})
    with pytest.raises(ProviderError) as e:
        await Browserbase().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_search_maps_hits_and_caps_results() -> None:
    h = respond(200, {"requestId": "r", "query": "q", "results": [
        {"id": "1", "url": "https://x.com", "title": "X", "publishedDate": "2025-12-01"},
    ]})
    reply = await Browserbase().call(SearchRequest(query="q", limit=50), ctx_for(h))
    assert reply.data.hits[0].title == "X" and reply.data.hits[0].published_at.year == 2025
    assert str(h.calls[0].url) == "https://api.browserbase.com/v1/search"
    assert body_of(h.calls[0]) == {"query": "q", "numResults": 25}
    assert [c.limit_id for c in Browserbase().estimate(SearchRequest(query="q"))] == ["search", "rpm"]


async def test_rate_limit_maps() -> None:
    with pytest.raises(ProviderError) as e:
        await Browserbase().call(SearchRequest(query="q"), ctx_for(respond(429, {"message": "Too many requests"})))
    assert e.value.kind == "rate_limited"
