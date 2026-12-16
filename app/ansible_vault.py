"""Ansible Vault-compatible file encryption helpers.

Implements the AES256 vault format used by ``ansible-vault``:
PBKDF2-HMAC-SHA256 (10,000 iterations) deriving an AES-256 CTR key, an
HMAC-SHA256 key and a 16-byte IV, with PKCS7 padding and the standard
``$ANSIBLE_VAULT;...`` ASCII envelope.
"""

from __future__ import annotations

import binascii
import hashlib
import hmac
import os
from typing import Any

from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

VAULT_HEADER = b"$ANSIBLE_VAULT"
CIPHER_NAME = "AES256"
PBKDF2_ITERATIONS = 10000
KEY_LENGTH = 32
IV_LENGTH = 16
SALT_LENGTH = 32
BLOCK_BITS = 128


class VaultError(ValueError):
    """Raised when vault data is invalid or cannot be decrypted."""


def _derive_keys(password: bytes, salt: bytes) -> tuple[bytes, bytes, bytes]:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=2 * KEY_LENGTH + IV_LENGTH,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    derived = kdf.derive(password)
    return (
        derived[:KEY_LENGTH],
        derived[KEY_LENGTH : 2 * KEY_LENGTH],
        derived[2 * KEY_LENGTH : 2 * KEY_LENGTH + IV_LENGTH],
    )


def is_vault_data(data: bytes | str) -> bool:
    if isinstance(data, str):
        data = data.encode("utf-8", errors="strict")
    return data.startswith(VAULT_HEADER)


def vault_id_from_header(data: bytes | str) -> str:
    """Return the vault ID in a vault envelope header (default if absent)."""

    if isinstance(data, str):
        data = data.encode("utf-8", errors="replace")
    header = data.splitlines()[0] if data.splitlines() else b""
    parts = header.split(b";")
    if len(parts) >= 4:
        vault_id = parts[3].decode("utf-8", errors="replace").strip()
        return vault_id or "default"
    return "default"


def encrypt_vault_text(
    plaintext: str | bytes, password: str | bytes, vault_id: str | None = None
) -> str:
    """Encrypt plaintext into an Ansible Vault envelope string."""

    if isinstance(plaintext, str):
        plaintext = plaintext.encode("utf-8")
    if isinstance(password, str):
        password = password.encode("utf-8")
    if not password:
        raise VaultError("A vault password is required to encrypt data.")

    vault_id = (vault_id or "").strip().lower() or None
    if vault_id == "default":
        vault_id = None
    if vault_id is not None and (
        ";" in vault_id or "\n" in vault_id or "\r" in vault_id
    ):
        raise VaultError(
            "Vault ID cannot contain semicolons or line breaks."
        )

    salt = os.urandom(SALT_LENGTH)
    key1, key2, iv = _derive_keys(password, salt)

    padder = padding.PKCS7(BLOCK_BITS).padder()
    padded = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key1), modes.CTR(iv)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()

    digest = hmac.new(key2, ciphertext, hashlib.sha256).digest()
    inner = b"\n".join(
        [
            binascii.hexlify(salt),
            binascii.hexlify(digest),
            binascii.hexlify(ciphertext),
        ]
    )
    outer = binascii.hexlify(inner).decode("ascii")

    version = "1.2" if vault_id else "1.1"
    header = f"$ANSIBLE_VAULT;{version};{CIPHER_NAME}"
    if version == "1.2" and vault_id:
        header += f";{vault_id}"

    lines = [header]
    lines.extend(outer[index : index + 80] for index in range(0, len(outer), 80))
    return "\n".join(lines) + "\n"


def decrypt_vault_text(vault_text: str | bytes, password: str | bytes) -> str:
    """Decrypt an Ansible Vault envelope and return UTF-8 plaintext."""

    if isinstance(password, str):
        password = password.encode("utf-8")
    if not password:
        raise VaultError("A vault password is required to decrypt data.")
    if isinstance(vault_text, str):
        vault_bytes = vault_text.encode("utf-8")
    else:
        vault_bytes = bytes(vault_text)
    if not is_vault_data(vault_bytes):
        raise VaultError("File is not Ansible Vault encrypted data.")

    lines = vault_bytes.splitlines()
    if not lines:
        raise VaultError("Vault data is empty.")
    header_parts = lines[0].strip().split(b";")
    if len(header_parts) < 3 or header_parts[0] != VAULT_HEADER:
        raise VaultError("Invalid Ansible Vault header.")
    cipher_name = header_parts[2].decode("ascii", errors="replace")
    if cipher_name != CIPHER_NAME:
        raise VaultError(f"Unsupported Ansible Vault cipher: {cipher_name}")

    outer = b"".join(lines[1:]).strip()
    if not outer:
        raise VaultError("Vault payload is empty.")
    try:
        inner = binascii.unhexlify(outer)
        salt_hex, digest_hex, ciphertext_hex = inner.split(b"\n", 2)
        salt = binascii.unhexlify(salt_hex)
        expected_digest = binascii.unhexlify(digest_hex)
        ciphertext = binascii.unhexlify(ciphertext_hex)
    except (binascii.Error, ValueError) as exc:
        raise VaultError("Vault payload is malformed.") from exc

    if len(salt) != SALT_LENGTH:
        raise VaultError("Vault salt has an unexpected size.")

    key1, key2, iv = _derive_keys(password, salt)
    actual_digest = hmac.new(key2, ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(actual_digest, expected_digest):
        raise VaultError(
            "Could not decrypt the vault file. Check the vault password."
        )

    try:
        decryptor = Cipher(algorithms.AES(key1), modes.CTR(iv)).decryptor()
        padded = decryptor.update(ciphertext) + decryptor.finalize()
        unpadder = padding.PKCS7(BLOCK_BITS).unpadder()
        plaintext = unpadder.update(padded) + unpadder.finalize()
        return plaintext.decode("utf-8")
    except Exception as exc:
        raise VaultError(
            "Could not decrypt the vault file. Check the vault password."
        ) from exc


def vault_metadata(data: bytes) -> dict[str, Any]:
    return {
        "encrypted": is_vault_data(data),
        "vault_id": vault_id_from_header(data) if is_vault_data(data) else None,
    }
