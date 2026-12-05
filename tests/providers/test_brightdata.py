import json

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.brightdata import BrightData
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_posts_zone_and_markdown(monkeypatch) -> None:
    monkeypatch.setenv("BRIGHTDATA_UNLOCKER_ZONE", "my_unlocker")
    h = respond(200, "# Welcome")
    reply = await BrightData().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Welcome"
    req = h.calls[0]
    assert str(req.url) == "https://api.brightdata.com/request"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req) == {"zone": "my_unlocker", "url": "https://a.com/", "format": "raw", "data_format": "markdown"}


async def test_extract_html_omits_data_format_and_defaults_zone(monkeypatch) -> None:
    monkeypatch.delenv("BRIGHTDATA_UNLOCKER_ZONE", raising=False)
    h = respond(200, "<html></html>")
    await BrightData().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert body_of(h.calls[0]) == {"zone": "web_unlocker1", "url": "https://a.com/", "format": "raw"}


async def test_search_uses_serp_zone_and_parses_organic(monkeypatch) -> None:
    monkeypatch.delenv("BRIGHTDATA_SERP_ZONE", raising=False)
    h = respond(200, {"general": {}, "organic": [
        {"link": "https://x.com", "title": "X", "description": "d", "rank": 1},
        {"link": "https://y.com", "title": "Y", "rank": 2},
    ]})
    reply = await BrightData().call(SearchRequest(query="pizza", limit=1, country="us", freshness="week"), ctx_for(h))
    assert [x.url for x in reply.data.hits] == ["https://x.com"]
    sent = body_of(h.calls[0])
    assert sent["zone"] == "mcp_serp"
    assert sent["url"] == "https://www.google.com/search?q=pizza&brd_json=1&gl=us&tbs=qdr%3Aw"


async def test_search_unwraps_json_format_body() -> None:
    inner = json.dumps({"organic": [{"link": "https://x.com", "title": "X"}]})
    reply = await BrightData().call(SearchRequest(query="q"), ctx_for(respond(200, {"status_code": 200, "body": inner})))
    assert reply.data.hits[0].title == "X"


async def test_unauthorized_is_auth_error() -> None:
    with pytest.raises(ProviderError) as e:
        await BrightData().call(ExtractRequest(url="https://a.com"), ctx_for(respond(401, "Invalid token")))
    assert e.value.kind == "auth"
