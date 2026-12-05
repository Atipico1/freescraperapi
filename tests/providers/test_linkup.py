from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.linkup import Linkup
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_search_request_and_hits() -> None:
    h = respond(200, {"results": [
        {"type": "text", "name": "T", "url": "https://a.com", "content": "snip", "publishedAt": "2026-11-14T00:00:00Z"},
        {"type": "image", "name": "I", "url": "https://a.com/i.png"}]})
    req = SearchRequest(query="q", limit=50, freshness="week")
    reply = await Linkup().call(req, ctx_for(h))
    sent = h.calls[0]
    assert sent.url == "https://api.linkup.so/v1/search" and sent.headers["authorization"] == "Bearer test-key"
    body = body_of(sent)
    assert body["q"] == "q" and body["outputType"] == "searchResults" and body["maxResults"] == 20
    assert len(body["fromDate"]) == 10
    assert [x.url for x in reply.data.hits] == ["https://a.com"] and reply.data.hits[0].snippet == "snip"
    assert Linkup().estimate(req)[0].amount == Decimal("0.005")


async def test_extract_fetch_markdown_and_js_cost() -> None:
    h = respond(200, {"markdown": "# Hi", "favicon": "x"})
    r = ExtractRequest(url="https://a.com", render_js=True)
    reply = await Linkup().call(r, ctx_for(h))
    assert reply.data.content == "# Hi" and h.calls[0].url.path == "/v1/fetch"
    assert body_of(h.calls[0])["renderJs"] is True
    assert Linkup().estimate(r)[0].amount == Decimal("0.005")
    assert Linkup().estimate(ExtractRequest(url="https://a.com"))[0].amount == Decimal("0.001")


async def test_extract_html_reads_raw_content() -> None:
    h = respond(200, {"markdown": "# Hi", "rawContent": "<h1>Hi</h1>", "contentType": "text/html"})
    reply = await Linkup().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert reply.data.content == "<h1>Hi</h1>" and body_of(h.calls[0])["includeRawContent"] is True


async def test_insufficient_balance_is_quota_exhausted() -> None:
    h = respond(429, {"error": {"code": "INSUFFICIENT_FUNDS_CREDITS", "message": "You have insufficient credits"}})
    with pytest.raises(ProviderError) as e:
        await Linkup().call(SearchRequest(query="q"), ctx_for(h))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_reads_balance() -> None:
    snap = await Linkup().fetch_quota(ctx_for(respond(200, {"balance": 19.5})))
    assert snap.remaining["usd"] == Decimal("19.5")
