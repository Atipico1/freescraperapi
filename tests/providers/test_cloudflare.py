from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.cloudflare import Cloudflare
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc123")


async def test_markdown_uses_account_path_bearer_and_reported_time() -> None:
    h = respond(200, {"success": True, "result": "---\ntitle: Example\n---\n# Example"}, headers={"X-Browser-Ms-Used": "2300"})
    reply = await Cloudflare().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    req = h.calls[0]
    assert str(req.url) == "https://api.cloudflare.com/client/v4/accounts/acc123/browser-rendering/markdown"
    assert req.headers["authorization"] == "Bearer test-key"
    assert body_of(req) == {"url": "https://a.com/"}
    assert reply.data.title == "Example"
    assert reply.cost[0].limit_id == "browser_seconds" and reply.cost[0].amount == Decimal(3)


async def test_html_uses_content_endpoint() -> None:
    h = respond(200, {"success": True, "result": "<html></html>"})
    reply = await Cloudflare().call(ExtractRequest(url="https://a.com", format="html"), ctx_for(h))
    assert h.calls[0].url.path.endswith("/browser-rendering/content")
    assert reply.data.content == "<html></html>" and reply.cost is None


async def test_missing_account_id_is_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID")
    with pytest.raises(ProviderError) as e:
        await Cloudflare().call(ExtractRequest(url="https://a.com"), ctx_for(respond(200, {})))
    assert e.value.kind == "auth"


async def test_rate_limit_error_code() -> None:
    h = respond(200, {"success": False, "errors": [{"code": 2001, "message": "Rate limit exceeded"}]})
    with pytest.raises(ProviderError) as e:
        await Cloudflare().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "rate_limited"
    h = respond(429, {"errors": [{"code": 2001, "message": "Rate limit exceeded"}]})
    with pytest.raises(ProviderError) as e:
        await Cloudflare().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "rate_limited"
