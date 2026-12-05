from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.steel import Steel
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


async def test_scrape_markdown() -> None:
    h = respond(200, {
        "content": {"markdown": "# Hi", "html": "<h1>Hi</h1>"},
        "metadata": {"title": "T", "statusCode": 200, "urlSource": "https://a.com/"},
        "links": [],
    })
    reply = await Steel().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    req = h.calls[0]
    assert str(req.url) == "https://api.steel.dev/v1/scrape"
    assert req.headers["steel-api-key"] == "test-key"
    assert body_of(req) == {"url": "https://a.com/", "format": ["markdown"]}
    assert reply.data.content == "# Hi" and reply.data.title == "T"
    assert Steel().estimate(ExtractRequest(url="https://a.com"))[0].amount == Decimal("0.006")


async def test_html_format_and_target_404() -> None:
    h = respond(200, {"content": {"html": "<p>x</p>"}, "metadata": {"statusCode": 200}})
    reply = await Steel().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert reply.data.content == "<p>x</p>" and body_of(h.calls[0])["format"] == ["html"]
    with pytest.raises(ProviderError) as e:
        await Steel().call(ExtractRequest(url="https://a.com"), ctx_for(respond(200, {"content": {}, "metadata": {"statusCode": 404}})))
    assert e.value.kind == "not_found"


async def test_payment_required_is_quota_exhausted() -> None:
    with pytest.raises(ProviderError) as e:
        await Steel().call(ExtractRequest(url="https://a.com"), ctx_for(respond(402, {"message": "Insufficient credits"})))
    assert e.value.kind == "quota_exhausted"
