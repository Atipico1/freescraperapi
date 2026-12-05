from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.hasdata import HasData
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_request_and_output() -> None:
    h = respond(200, {"requestMetadata": {"id": "i", "status": "ok"}, "content": "<h1>x</h1>", "markdown": "# x"})
    reply = await HasData().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# x" and reply.data.format == "markdown"
    req = h.calls[0]
    assert req.url == "https://api.hasdata.com/scrape/web"
    assert req.headers["x-api-key"] == "test-key"
    assert body_of(req) == {"url": "https://a.com/", "outputFormat": ["markdown"], "jsRendering": False}


async def test_extract_html_reads_content_field() -> None:
    h = respond(200, {"requestMetadata": {"status": "ok"}, "content": "<h1>x</h1>"})
    reply = await HasData().call(ExtractRequest(url="https://a.com", format="html", render_js=True), ctx_for(h))
    assert reply.data.content == "<h1>x</h1>"
    assert body_of(h.calls[0])["jsRendering"] is True


async def test_search_params_and_hits() -> None:
    h = respond(200, {"requestMetadata": {"status": "ok"}, "organicResults": [
        {"position": 1, "title": "Coffee", "link": "https://en.wikipedia.org/wiki/Coffee", "snippet": "A beverage"},
    ]})
    reply = await HasData().call(SearchRequest(query="coffee", limit=5, country="US", freshness="week"), ctx_for(h))
    assert reply.data.hits[0].title == "Coffee" and reply.data.hits[0].snippet == "A beverage"
    req = h.calls[0]
    assert req.method == "GET" and req.url.path == "/scrape/google/serp"
    p = dict(req.url.params)
    assert p == {"q": "coffee", "num": "10", "gl": "us", "tbs": "qdr:w"}


def test_estimate_costs() -> None:
    assert HasData().estimate(ExtractRequest(url="https://a.com"))[0].amount == Decimal(1)
    assert HasData().estimate(ExtractRequest(url="https://a.com", render_js=True))[0].amount == Decimal(10)
    assert HasData().estimate(SearchRequest(query="q"))[0].amount == Decimal(10)


async def test_403_means_credits_used_up() -> None:
    with pytest.raises(ProviderError) as e:
        await HasData().call(SearchRequest(query="q"), ctx_for(respond(403, {"message": "denied"})))
    assert e.value.kind == "quota_exhausted"


async def test_400_is_transient_target_failure() -> None:
    with pytest.raises(ProviderError) as e:
        await HasData().call(ExtractRequest(url="https://a.com"), ctx_for(respond(400, {"message": "failed"})))
    assert e.value.kind == "transient"


async def test_fetch_quota() -> None:
    h = respond(200, {"totalCredits": 1000, "availableCredits": 940, "availableConcurrency": 1})
    snap = await HasData().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(940)
