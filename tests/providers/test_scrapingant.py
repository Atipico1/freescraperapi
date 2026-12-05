from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scrapingant import ScrapingAnt
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


async def test_extract_markdown_uses_markdown_endpoint_and_reads_cost() -> None:
    h = respond(200, {"url": "https://a.com/", "markdown": "# Hi"}, {"Ant-credits-cost": "1"})
    reply = await ScrapingAnt().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert reply.data.content == "# Hi"
    req = h.calls[0]
    assert req.url.path == "/v2/markdown"
    assert req.headers["x-api-key"] == "test-key"
    assert req.url.params["url"] == "https://a.com/" and req.url.params["browser"] == "false"
    assert reply.cost[0].amount == Decimal(1)


async def test_extract_html_with_render_js_costs_ten() -> None:
    h = respond(200, "<html>x</html>", {"Ant-credits-cost": "10"})
    req = ExtractRequest(url="https://a.com", format="html", render_js=True)
    reply = await ScrapingAnt().call(req, ctx_for(h))
    assert h.calls[0].url.path == "/v2/general" and h.calls[0].url.params["browser"] == "true"
    assert reply.data.content == "<html>x</html>"
    assert ScrapingAnt().estimate(req)[0].amount == Decimal(10)


async def test_concurrency_conflict_is_rate_limited() -> None:
    with pytest.raises(ProviderError) as e:
        await ScrapingAnt().call(ExtractRequest(url="https://a.com"), ctx_for(respond(409, {"detail": "Concurrent requests limit exceeded"})))
    assert e.value.kind == "rate_limited"


async def test_quota_403_is_quota_exhausted() -> None:
    body = {"detail": "Requests quota limit reached. Please upgrade your plan"}
    with pytest.raises(ProviderError) as e:
        await ScrapingAnt().call(ExtractRequest(url="https://a.com"), ctx_for(respond(403, body)))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    h = respond(200, {"plan_name": "Free", "start_date": "2026-12-02T00:00:00", "end_date": "2027-01-02T00:00:00", "plan_total_credits": 10000, "remained_credits": 9990})
    snap = await ScrapingAnt().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(9990) and snap.period_start.day == 2
    assert h.calls[0].url.path == "/v2/usage"
