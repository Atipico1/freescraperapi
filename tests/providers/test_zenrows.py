from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.zenrows import ZenRows
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_params_and_cost_header() -> None:
    h = respond(200, "# Hi", {"X-Request-Credits": "1"})
    reply = await ZenRows().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    p = h.calls[0].url.params
    assert h.calls[0].url.host == "api.zenrows.com" and h.calls[0].url.path == "/v1/"
    assert p["apikey"] == "test-key" and p["response_type"] == "markdown" and "js_render" not in p
    assert reply.data.content == "# Hi" and reply.cost[0].amount == Decimal(1)


async def test_js_render_costs_five_and_html_has_no_response_type() -> None:
    h = respond(200, "<html/>", {"X-Request-Credits": "5"})
    req = ExtractRequest(url="https://a.com", format="html", render_js=True)
    await ZenRows().call(req, ctx_for(h))
    p = h.calls[0].url.params
    assert p["js_render"] == "true" and "response_type" not in p
    assert ZenRows().estimate(req)[0].amount == Decimal(5)


async def test_text_maps_to_plaintext() -> None:
    h = respond(200, "hello")
    await ZenRows().call(ExtractRequest(url="https://a.com", format="text"), ctx_for(h))
    assert h.calls[0].url.params["response_type"] == "plaintext"


async def test_out_of_credits_402() -> None:
    with pytest.raises(ProviderError) as e:
        await ZenRows().call(ExtractRequest(url="https://a.com"), ctx_for(respond(402, {"code": "AUTH004", "title": "Out of credits"})))
    assert e.value.kind == "quota_exhausted"


async def test_concurrency_429_is_rate_limited() -> None:
    with pytest.raises(ProviderError) as e:
        await ZenRows().call(ExtractRequest(url="https://a.com"), ctx_for(respond(429, {"code": "AUTH008", "title": "Too many requests"})))
    assert e.value.kind == "rate_limited"


async def test_fetch_quota() -> None:
    h = respond(200, {"status": "ACTIVE", "period_starts_at": "2026-12-02T06:49:36Z", "credit_limit": 5000, "usage_credits": 120})
    snap = await ZenRows().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(4880) and snap.period_start.day == 2
    assert h.calls[0].headers["x-api-key"] == "test-key"
