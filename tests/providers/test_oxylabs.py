import base64

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.oxylabs import Oxylabs
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest

pytestmark = pytest.mark.anyio


async def test_extract_universal_markdown() -> None:
    h = respond(200, {"results": [{"content": "# Hi", "status_code": 200, "url": "https://a.com/"}]})
    reply = await Oxylabs().call(ExtractRequest(url="https://a.com"), ctx_for(h, api_key="user:pw"))
    assert reply.data.content == "# Hi"
    req = h.calls[0]
    assert str(req.url) == "https://realtime.oxylabs.io/v1/queries"
    assert req.headers["authorization"] == "Basic " + base64.b64encode(b"user:pw").decode()
    assert body_of(req) == {"source": "universal", "url": "https://a.com/", "markdown": True}


async def test_extract_html_rendered() -> None:
    h = respond(200, {"results": [{"content": "<p>x</p>", "status_code": 200}]})
    await Oxylabs().call(ExtractRequest(url="https://a.com", format="html", render_js=True), ctx_for(h))
    assert body_of(h.calls[0]) == {"source": "universal", "url": "https://a.com/", "render": "html"}


async def test_search_parses_google_organic() -> None:
    h = respond(200, {"results": [{"status_code": 200, "content": {"results": {"organic": [
        {"pos": 1, "url": "https://x.com", "title": "X", "desc": "d"},
        {"pos": 2, "url": "https://y.com", "title": "Y", "desc": "e"},
    ]}}}]})
    reply = await Oxylabs().call(SearchRequest(query="shoes", limit=1), ctx_for(h))
    assert [x.url for x in reply.data.hits] == ["https://x.com"]
    assert body_of(h.calls[0]) == {"source": "google_search", "query": "shoes", "parse": True, "limit": 1}


async def test_target_404_and_faulted_job() -> None:
    with pytest.raises(ProviderError) as e:
        await Oxylabs().call(ExtractRequest(url="https://a.com"), ctx_for(respond(200, {"results": [{"status_code": 404, "content": ""}]})))
    assert e.value.kind == "not_found"
    with pytest.raises(ProviderError) as e2:
        await Oxylabs().call(ExtractRequest(url="https://a.com"), ctx_for(respond(200, {"results": [{"status_code": 613, "content": ""}]})))
    assert e2.value.kind == "transient"


async def test_bad_credentials() -> None:
    with pytest.raises(ProviderError) as e:
        await Oxylabs().call(ExtractRequest(url="https://a.com"), ctx_for(respond(401, {"message": "Unauthorized"})))
    assert e.value.kind == "auth"
