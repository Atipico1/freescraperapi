from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scrapfly import Scrapfly
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio

OK = {
    "config": {"url": "https://a.com"},
    "context": {"cost": {"total": 1}},
    "result": {"content": "# Hi", "status_code": 200, "url": "https://a.com/", "format": "TEXT", "error": None},
}


async def test_extract_markdown_reads_result_and_headers() -> None:
    h = respond(200, OK, {"X-Scrapfly-Api-Cost": "1", "X-Scrapfly-Remaining-Api-Credit": "999"})
    reply = await Scrapfly().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    p = h.calls[0].url.params
    assert h.calls[0].url.host == "api.scrapfly.io" and h.calls[0].url.path == "/scrape"
    assert p["key"] == "test-key" and p["format"] == "markdown" and "render_js" not in p
    assert reply.data.content == "# Hi" and reply.data.url == "https://a.com/"
    assert reply.cost[0].amount == Decimal(1) and reply.remaining["credits"] == Decimal(999)


async def test_render_js_costs_six() -> None:
    h = respond(200, OK, {"X-Scrapfly-Api-Cost": "6"})
    req = ExtractRequest(url="https://a.com", format="html", render_js=True)
    await Scrapfly().call(req, ctx_for(h))
    p = h.calls[0].url.params
    assert p["render_js"] == "true" and "format" not in p
    assert Scrapfly().estimate(req)[0].amount == Decimal(6)


async def test_target_404_is_not_found() -> None:
    body = {**OK, "result": {**OK["result"], "status_code": 404}}
    with pytest.raises(ProviderError) as e:
        await Scrapfly().call(ExtractRequest(url="https://a.com"), ctx_for(respond(200, body)))
    assert e.value.kind == "not_found"


async def test_quota_429_is_quota_exhausted() -> None:
    body = {"code": "ERR::ACCOUNT::QUOTA_REACHED", "message": "Your plan quota is reached", "http_code": 429}
    with pytest.raises(ProviderError) as e:
        await Scrapfly().call(ExtractRequest(url="https://a.com"), ctx_for(respond(429, body)))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    body = {"subscription": {"period": {"start": "2026-12-02T06:49:36Z", "end": "2027-01-02T06:49:36Z"},
                             "usage": {"scrape": {"current": 10, "limit": 1000, "remaining": 990}}}}
    h = respond(200, body)
    snap = await Scrapfly().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(990) and snap.period_start.day == 2
    assert h.calls[0].url.params["key"] == "test-key"
