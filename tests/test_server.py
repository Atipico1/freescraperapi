from __future__ import annotations

from pathlib import Path

import keyring
from fastapi.testclient import TestClient

from freescraperapi import keys
from freescraperapi.server import create_app
from test_engine import engine, search_provider


def client(tmp_path: Path, **cfg) -> TestClient:
    eng = engine(tmp_path, search_provider("alpha", 100, 0.9), search_provider("beta", 100, 0.5), **cfg)
    return TestClient(create_app(eng))


def test_dashboard_is_served_without_a_token(tmp_path: Path) -> None:
    with client(tmp_path, server_token="secret") as c:
        page = c.get("/")
        assert page.status_code == 200 and "FreeScraperAPI" in page.text
        assert c.get("/v1/providers").status_code == 401


def test_requests_are_logged_with_their_attempts(tmp_path: Path) -> None:
    with client(tmp_path) as c:
        assert c.post("/v1/search", json={"query": "q", "policy": {"use_cache": False}}).json()["ok"]
        c.post("/v1/search", json={"query": "q", "policy": {"provider": "nobody"}})
        rows = c.get("/v1/requests").json()
    assert [r["ok"] for r in rows] == [False, True]
    assert rows[0]["code"] == "no_route"
    assert rows[1]["provider"] == "alpha" and rows[1]["attempts"][0]["outcome"] == "ok"
    assert rows[1]["usage"][0]["amount"] == "1" and rows[1]["target"] == "q"


def test_keys_can_be_set_and_removed(tmp_path: Path, monkeypatch) -> None:
    saved: dict[tuple[str, str], str] = {}
    monkeypatch.delenv("FSA_NO_KEYCHAIN")
    monkeypatch.setattr(keyring, "set_password", lambda s, a, v: saved.__setitem__((s, a), v))
    monkeypatch.setattr(keyring, "delete_password", lambda s, a: saved.pop((s, a)))
    with client(tmp_path) as c:
        r = c.put("/v1/keys/alpha", json={"key": " abcdefghij "}).json()
        assert r["key"] == "abcd…ij" and saved[("freescraperapi", "alpha:default")] == "abcdefghij"
        assert c.put("/v1/keys/nobody", json={"key": "x"}).status_code == 404
        assert c.put("/v1/keys/alpha", json={"key": "  "}).status_code == 400
        assert c.delete("/v1/keys/alpha").json()["still_set_by"] is None
    assert not saved
    keys._keychain.clear()
