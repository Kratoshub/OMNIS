"""OS-backed encrypted token vault for OMNIS sensitive credentials & OAuth tokens.

Uses Windows DPAPI (`CryptProtectData` / `CryptUnprotectData` bound to the current
Windows user profile) on Windows, and an authenticated per-user local key file
(`~/.omnis/vault.key` with 0600 permissions) on POSIX systems.

Guarantees:
- Refresh tokens, access tokens, and OAuth secrets are never stored in plaintext in SQLite.
- Zero hardcoded encryption keys in source code.
- Legacy plaintext rows decrypt transparently and upgrade to ciphertext on next write.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sys
from pathlib import Path

DPAPI_PREFIX = "enc:dpapi:v1:"
LOCAL_PREFIX = "enc:local:v1:"


def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _dpapi_protect(plaintext: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    blob_in = DATA_BLOB(len(plaintext), buf)
    blob_out = DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x01
    if not crypt32.CryptProtectData(
        ctypes.byref(blob_in),
        "OMNIS_TOKEN_VAULT",
        None,
        None,
        None,
        0x01,
        ctypes.byref(blob_out),
    ):
        raise OSError("Windows DPAPI CryptProtectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(ciphertext: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
    blob_in = DATA_BLOB(len(ciphertext), buf)
    blob_out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        0x01,
        ctypes.byref(blob_out),
    ):
        raise OSError("Windows DPAPI CryptUnprotectData failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _local_vault_key() -> bytes:
    key_path = Path(os.environ.get("OMNIS_VAULT_KEY_PATH") or (Path.home() / ".omnis" / "vault.key"))
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.is_file():
        raw = key_path.read_bytes().strip()
        if len(raw) >= 32:
            return hashlib.sha256(raw).digest()
    fresh = secrets.token_bytes(32)
    key_path.write_bytes(fresh)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return hashlib.sha256(fresh).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def _local_protect(plaintext: bytes) -> bytes:
    key = _local_vault_key()
    nonce = secrets.token_bytes(16)
    stream = _keystream(key, nonce, len(plaintext))
    cipher = bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))
    mac = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return nonce + mac + cipher


def _local_unprotect(blob: bytes) -> bytes:
    if len(blob) < 48:
        raise ValueError("Corrupted encrypted token payload")
    key = _local_vault_key()
    nonce = blob[:16]
    mac = blob[16:48]
    cipher = blob[48:]
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected):
        raise ValueError("Token MAC verification failed")
    stream = _keystream(key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream, strict=True))


def encryption_backend_label() -> str:
    """Human-readable label describing the active local token protection mechanism."""
    if _dpapi_available():
        return "Windows DPAPI (OS User-Bound Encryption)"
    if sys.platform == "darwin":
        return "macOS Authenticated Local Vault (0600 Key)"
    return "Authenticated Local Vault (0600 Key)"


def is_encrypted_secret(value: str | None) -> bool:
    raw = str(value or "")
    return raw.startswith((DPAPI_PREFIX, LOCAL_PREFIX))


def encrypt_secret(plaintext: str | None) -> str:
    """Encrypt a sensitive token or secret before persisting to SQLite."""
    raw = str(plaintext or "").strip()
    if not raw:
        return ""
    if is_encrypted_secret(raw):
        return raw
    data = raw.encode("utf-8")
    if _dpapi_available():
        try:
            protected = _dpapi_protect(data)
            return DPAPI_PREFIX + base64.urlsafe_b64encode(protected).decode("ascii")
        except OSError:
            pass
    protected = _local_protect(data)
    return LOCAL_PREFIX + base64.urlsafe_b64encode(protected).decode("ascii")


def decrypt_secret(stored: str | None) -> str:
    """Decrypt a stored token or pass through legacy plaintext transparently."""
    raw = str(stored or "").strip()
    if not raw:
        return ""
    try:
        if raw.startswith(DPAPI_PREFIX):
            blob = base64.urlsafe_b64decode(raw[len(DPAPI_PREFIX):].encode("ascii"))
            return _dpapi_unprotect(blob).decode("utf-8")
        if raw.startswith(LOCAL_PREFIX):
            blob = base64.urlsafe_b64decode(raw[len(LOCAL_PREFIX):].encode("ascii"))
            return _local_unprotect(blob).decode("utf-8")
    except Exception:  # noqa: BLE001
        # If vault key changed or blob corrupted, treat safely as missing token so user can re-auth cleanly.
        return ""
    return raw
