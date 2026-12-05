"""Some providers answer a rejected API key with 400/422 instead of 401. Those must
classify as `auth` so the router cools that provider down and falls back; `invalid`
would end the whole request."""

import httpx
import pytest

from freescraperapi.providers.base import classify_http


@pytest.mark.parametrize(("status", "body"), [
    (422, '{"error":{"code":"SUBSCRIPTION_TOKEN_INVALID","detail":"The provided subscription token is invalid."}}'),
    (400, '{"error":{"code":400,"message":"API key not valid. Please pass a valid API key.","status":"INVALID_ARGUMENT"}}'),
    (400, '{"message":"Unauthorized request, please make sure your API key is valid.","success":false}'),
    (400, '{"message":"api_key is not valid","success":false}'),
], ids=["brave", "youtube", "scrapingdog-scrape", "scrapingdog-account"])
def test_rejected_key_is_auth(status: int, body: str) -> None:
    err = classify_http(httpx.Response(status, text=body))
    assert err.kind == "auth" and err.charged is False


def test_other_bad_requests_stay_invalid() -> None:
    assert classify_http(httpx.Response(400, text='{"message":"url is not valid"}')).kind == "invalid"
    assert classify_http(httpx.Response(422, text='{"detail":"query too long"}')).kind == "invalid"
