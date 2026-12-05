"""API keys: FSA_<ID>_API_KEY, then the provider's own env var, then the OS keychain."""

from __future__ import annotations

import os

import keyring
import keyring.errors

from freescraperapi.providers.base import ProviderSpec

SERVICE = "freescraperapi"
_keychain: dict[str, str | None] = {}


def _account(provider: str) -> str:
    return f"{provider}:default"


def env_name(provider: str) -> str:
    return f"FSA_{provider.upper()}_API_KEY"


def lookup(spec: ProviderSpec) -> tuple[str, str] | None:
    """Return (key, source) or None."""
    for name in (env_name(spec.id), *spec.key_env):
        if value := os.environ.get(name):
            return value, f"env:{name}"
    if os.environ.get("FSA_NO_KEYCHAIN"):
        return None
    if spec.id not in _keychain:
        try:
            _keychain[spec.id] = keyring.get_password(SERVICE, _account(spec.id))
        except keyring.errors.KeyringError:
            _keychain[spec.id] = None
    value = _keychain[spec.id]
    return (value, "keychain") if value else None


def store(provider: str, key: str) -> None:
    keyring.set_password(SERVICE, _account(provider), key)
    _keychain[provider] = key


def delete(provider: str) -> None:
    try:
        keyring.delete_password(SERVICE, _account(provider))
    except keyring.errors.PasswordDeleteError:
        pass
    _keychain[provider] = None


def mask(key: str) -> str:
    return f"{key[:4]}…{key[-2:]}" if len(key) > 8 else "…"
