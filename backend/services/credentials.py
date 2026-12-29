"""Secure local credential storage using OS keyring (Windows Credential Manager) with encrypted fallback."""

from __future__ import annotations

import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from backend.config import AppSettings

SERVICE_NAMESPACE = "LocalAIMarketingAgency"


class CredentialStore:
    """Stores API keys securely without ever exposing plaintext keys to React or Git."""

    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.vault_path = settings.data_dir / ".credentials.enc"
        self.key_path = settings.data_dir / ".vault.key"
        self._keyring = self._try_load_keyring()

    @staticmethod
    def _try_load_keyring():
        try:
            import keyring  # type: ignore

            backend = keyring.get_keyring()
            # Avoid broken/fail keyring backends on headless Linux
            if backend and "fail" not in backend.__class__.__name__.lower():
                return keyring
        except Exception:
            pass
        return None

    def _get_fernet(self) -> Fernet:
        self.settings.ensure_directories()
        if not self.key_path.exists():
            key = Fernet.generate_key()
            self.key_path.write_bytes(key)
            try:
                os.chmod(self.key_path, 0o600)
            except OSError:
                pass
        return Fernet(self.key_path.read_bytes().strip())

    def _read_vault(self) -> dict[str, str]:
        if not self.vault_path.exists():
            return {}
        try:
            decrypted = self._get_fernet().decrypt(self.vault_path.read_bytes())
            data = json.loads(decrypted.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except (InvalidToken, ValueError, OSError):
            return {}

    def _write_vault(self, data: dict[str, str]) -> None:
        self.settings.ensure_directories()
        encrypted = self._get_fernet().encrypt(json.dumps(data).encode("utf-8"))
        self.vault_path.write_bytes(encrypted)
        try:
            os.chmod(self.vault_path, 0o600)
        except OSError:
            pass

    def set_secret(self, key_name: str, secret_value: str) -> str:
        clean = secret_value.strip()
        if not clean:
            raise ValueError("Secret value cannot be empty.")

        if self._keyring is not None:
            try:
                self._keyring.set_password(SERVICE_NAMESPACE, key_name, clean)
                return "os_keyring"
            except Exception:
                pass

        vault = self._read_vault()
        vault[key_name] = clean
        self._write_vault(vault)
        return "encrypted_local_vault"

    def get_secret(self, key_name: str) -> str | None:
        if self._keyring is not None:
            try:
                val = self._keyring.get_password(SERVICE_NAMESPACE, key_name)
                if val:
                    return val
            except Exception:
                pass

        return self._read_vault().get(key_name)

    def delete_secret(self, key_name: str) -> bool:
        removed = False
        if self._keyring is not None:
            try:
                self._keyring.delete_password(SERVICE_NAMESPACE, key_name)
                removed = True
            except Exception:
                pass

        vault = self._read_vault()
        if key_name in vault:
            del vault[key_name]
            self._write_vault(vault)
            removed = True
        return removed

    def has_secret(self, key_name: str) -> bool:
        return bool(self.get_secret(key_name))

    def get_masked_hint(self, key_name: str) -> str | None:
        val = self.get_secret(key_name)
        if not val:
            return None
        if len(val) <= 8:
            return "****"
        return f"{val[:3]}...{val[-4:]}"
