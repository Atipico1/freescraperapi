import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def isolated_keys(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    """Tests never touch the developer's keychain, key file or state directory."""
    monkeypatch.setenv("FSA_NO_KEYCHAIN", "1")
    monkeypatch.setenv("FSA_HOME", str(tmp_path_factory.mktemp("fsa-home")))
