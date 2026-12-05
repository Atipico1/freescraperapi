"""What someone who just installed the package, with no keys and maybe no keychain, runs into."""

import os
import stat
from decimal import Decimal
from pathlib import Path

import keyring
import keyring.errors
import pytest

from freescraperapi import cli, keys, registry
from freescraperapi.config import Config
from freescraperapi.engine import Engine
from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request, one,
)
from freescraperapi.types import ExtractData, ExtractRequest, RoutePolicy


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FSA_HOME", str(tmp_path))
    for name in list(os.environ):
        if name.endswith(("_API_KEY", "_TOKEN")):
            monkeypatch.delenv(name)
    return tmp_path


class RefusesOneSite(Provider):
    spec = ProviderSpec(id="open", name="open", tasks=frozenset({"extract"}), needs_key=False,
                        limits=(Limit("rpm", "request", Decimal(100), "minute"),))

    def estimate(self, req: Request) -> list[Cost]:
        return one("rpm")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if "blocked" in str(req.url):
            raise ProviderError("auth", "HTTP 403", charged=False)
        return ProviderReply(ExtractData(url=str(req.url), content="page", format="markdown"))


@pytest.mark.anyio
async def test_a_refused_site_does_not_disable_a_keyless_provider(home: Path) -> None:
    eng = Engine(Config(home=home), providers={"open": RefusesOneSite()})
    policy = RoutePolicy(use_cache=False)
    refused = await eng.run(ExtractRequest(url="https://1.1.1.1/blocked"), policy)
    assert not refused.ok and "refused without a key" in refused.meta.attempts[0].detail
    assert (await eng.run(ExtractRequest(url="https://1.1.1.1/page"), policy)).ok


def test_keys_go_to_a_private_file_without_a_keychain(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise keyring.errors.NoKeyringError("none")
    monkeypatch.delenv("FSA_NO_KEYCHAIN")
    monkeypatch.setattr(keys, "_keychain", {})
    for name in ("get_password", "set_password", "delete_password"):
        monkeypatch.setattr(keyring, name, broken)
    spec = registry.load()["tavily"].spec

    assert keys.store("tavily", "tvly-abcdefgh") == str(home / "keys.json")
    assert keys.lookup(spec) == ("tvly-abcdefgh", "file")
    assert stat.S_IMODE((home / "keys.json").stat().st_mode) == 0o600
    keys.delete("tavily")
    assert keys.lookup(spec) is None


def test_running_with_no_command_explains_how_to_start(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "fsa init" in out and "claude mcp add" in out


def test_init_saves_a_pasted_key_and_skips_the_rest(home: Path, monkeypatch: pytest.MonkeyPatch,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    answers = iter(["", "", "kn-abcdefghij", "", ""])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: next(answers))
    assert cli.main(["init", "--no-open"]) == 0
    assert keys.lookup(registry.load()["keenable"].spec) == ("kn-abcdefghij", "file")
    assert "claude mcp add" in capsys.readouterr().out


def test_every_starter_key_is_usable_without_changing_the_spend_policy() -> None:
    providers = registry.load()
    for pid in cli.STARTERS:
        assert any(lim.spend == "free" for lim in providers[pid].spec.limits), pid
        assert providers[pid].spec.overage != "unknown" and providers[pid].spec.verified, pid


def test_search_without_any_key_says_what_to_do(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["search", "anything"]) == 1
    err = capsys.readouterr().err
    assert "no API key: " in err and "fsa init" in err
