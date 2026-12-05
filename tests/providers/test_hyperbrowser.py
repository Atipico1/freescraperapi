import httpx
import pytest

from freescraperapi.providers import hyperbrowser as hb
from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.hyperbrowser import Hyperbrowser
from freescraperapi.testing import body_of, ctx_for
from freescraperapi.types import ExtractRequest

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def fast_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hb, "POLL_S", 0)


def job_handler(statuses: list[dict]):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"jobId": "job-1"})
        return httpx.Response(200, json=statuses[min(len(calls) - 2, len(statuses) - 1)])

    handler.calls = calls  # type: ignore[attr-defined]
    return handler


async def test_start_poll_and_normalize() -> None:
    h = job_handler([
        {"jobId": "job-1", "status": "running"},
        {"jobId": "job-1", "status": "completed", "data": {"markdown": "# Hi", "metadata": {"title": "T"}}},
    ])
    reply = await Hyperbrowser().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    start, poll1, poll2 = h.calls
    assert str(start.url) == "https://api.hyperbrowser.ai/api/scrape"
    assert start.headers["x-api-key"] == "test-key"
    assert body_of(start)["scrapeOptions"]["formats"] == ["markdown"]
    assert str(poll1.url) == "https://api.hyperbrowser.ai/api/scrape/job-1"
    assert reply.data.content == "# Hi" and reply.data.title == "T"


async def test_failed_job_is_transient() -> None:
    h = job_handler([{"jobId": "job-1", "status": "failed", "error": "boom"}])
    with pytest.raises(ProviderError) as e:
        await Hyperbrowser().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "transient"


async def test_timeout_is_uncertain() -> None:
    h = job_handler([{"jobId": "job-1", "status": "running"}])
    ctx = ctx_for(h)
    ctx.timeout_s = 0
    with pytest.raises(ProviderError) as e:
        await Hyperbrowser().call(ExtractRequest(url="https://a.com"), ctx)
    assert e.value.kind == "uncertain"
