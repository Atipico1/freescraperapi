import pytest

from freescraperapi.providers.jina import Jina
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


async def test_keyless_extract() -> None:
    h = respond(200, {"code": 200, "data": {"title": "Ex", "url": "https://example.com/", "content": "Example Domain"}})
    reply = await Jina().call(ExtractRequest(url="https://example.com"), ctx_for(h, api_key=None))
    assert reply.data.content == "Example Domain"
    assert "authorization" not in h.calls[0].headers
    assert str(h.calls[0].url) == "https://r.jina.ai/https://example.com/"
