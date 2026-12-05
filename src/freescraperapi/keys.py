"""API keys: FSA_<ID>_API_KEY, then the provider's own env var, then the OS keychain, then
`keys.json` in the state directory (used where there is no keychain, readable only by its owner)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import keyring
import keyring.errors

from freescraperapi.config import default_home
from freescraperapi.providers.base import ProviderSpec

SERVICE = "freescraperapi"
_keychain: dict[str, str | None] = {}


def _account(provider: str) -> str:
    return f"{provider}:default"


def env_name(provider: str) -> str:
    return f"FSA_{provider.upper()}_API_KEY"


def lookup(spec: ProviderSpec) -> tuple[str, str] | None:
    """Return (key, source) or None. `FSA_NO_KEYCHAIN=1` skips the OS keychain."""
    for name in (env_name(spec.id), *spec.key_env):
        if value := os.environ.get(name):
            return value, f"env:{name}"
    if not os.environ.get("FSA_NO_KEYCHAIN") and (value := _from_keychain(spec.id)):
        return value, "keychain"
    if value := _read_file().get(spec.id):
        return value, "file"
    return None


def store(provider: str, key: str) -> str:
    """Save a key and return where it went, for the user to read."""
    if not os.environ.get("FSA_NO_KEYCHAIN"):
        try:
            keyring.set_password(SERVICE, _account(provider), key)
            _keychain[provider] = key
            return "the OS keychain"
        except keyring.errors.KeyringError:
            pass
    _write_file({**_read_file(), provider: key})
    return str(_file())


def delete(provider: str) -> None:
    if not os.environ.get("FSA_NO_KEYCHAIN"):
        try:
            keyring.delete_password(SERVICE, _account(provider))
        except keyring.errors.KeyringError:
            pass
        _keychain[provider] = None
    stored = _read_file()
    if stored.pop(provider, None) is not None:
        _write_file(stored)


def _from_keychain(provider: str) -> str | None:
    if provider not in _keychain:
        try:
            _keychain[provider] = keyring.get_password(SERVICE, _account(provider))
        except keyring.errors.KeyringError:
            _keychain[provider] = None
    return _keychain[provider]


def _file() -> Path:
    return default_home() / "keys.json"


def _read_file() -> dict[str, str]:
    try:
        return json.loads(_file().read_text())
    except FileNotFoundError:
        return {}


def _write_file(stored: dict[str, str]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(stored, f)
    os.replace(tmp, path)


def mask(key: str) -> str:
    return f"{key[:4]}…{key[-2:]}" if len(key) > 8 else "…"
