"""Authentication & District/Role RBAC helpers using Python stdlib cryptography.

Implements:
- Salted scrypt password hashing (constant-time verification via hmac.compare_digest)
- Standard HS256 JWT encode/decode with expiry & tamper detection
- Role permissions & Jharkhand district-level row scoping

Zero extra C-extension dependencies required (works cleanly on Python 3.12-3.14+).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any


ROLES = {
    "SUPER_ADMIN": {"scope": "all", "can_write_po": True, "can_dispatch": True, "can_tickets": True, "can_import": True},
    "DATA_ANALYST": {"scope": "all", "can_write_po": False, "can_dispatch": False, "can_tickets": False, "can_import": True},
    "PROCUREMENT": {"scope": "all", "can_write_po": True, "can_dispatch": False, "can_tickets": False, "can_import": False},
    "RANCHI_STORE": {"scope": "all", "can_write_po": False, "can_dispatch": True, "can_tickets": False, "can_import": False},
    "DISTRICT_COORD": {"scope": "district", "can_write_po": False, "can_dispatch": False, "can_tickets": True, "can_import": False},
    "JREDA_VIEWER": {"scope": "all", "can_write_po": False, "can_dispatch": False, "can_tickets": False, "can_import": False},
}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Return formatted scrypt hash: scrypt$<salt_hex>$<digest_hex>."""
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored scrypt hash."""
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual, expected)


def create_access_token(
    subject: str,
    role: str,
    district_scope: str | None,
    secret_key: str,
    expires_seconds: int = 8 * 3600,
) -> str:
    """Create a standard HS256 JWT access token."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "district_scope": district_scope,
        "iat": now,
        "exp": now + expires_seconds,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    """Verify HS256 signature and expiration; raise ValueError on invalid token."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT token.")
    h_b64, p_b64, s_b64 = parts
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(s_b64)
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid JWT signature.")
    payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("JWT token expired.")
    return payload


def has_permission(role: str, perm: str) -> bool:
    return bool(ROLES.get(role, {}).get(perm, False))


def can_access_district(role: str, district_scope: str | None, target_district: str) -> bool:
    """Enforce row-level district isolation for District Coordinators."""
    meta = ROLES.get(role, {})
    if meta.get("scope") == "all":
        return True
    if not district_scope:
        return False
    allowed = {d.strip().lower() for d in district_scope.split(",") if d.strip()}
    return target_district.strip().lower() in allowed


def get_jwt_secret() -> str:
    return os.getenv("SECRET_KEY", "dev-only-aps-power-change-in-production")
