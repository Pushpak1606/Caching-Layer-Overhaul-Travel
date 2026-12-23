"""Deterministic, namespaced Redis cache key builders."""

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.config import get_settings

SCHEMA_VERSION = "v1"


def _normalize_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, float):
        return f"{Decimal(str(value)):.2f}"
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, list | tuple):
        return [_normalize_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _normalize_value(v) for k, v in sorted(value.items())}
    return value


def _fingerprint(params: dict[str, Any]) -> str:
    """Return a short SHA-256 hash of canonically sorted non-null parameters."""
    cleaned = {str(k): _normalize_value(v) for k, v in sorted(params.items()) if v is not None}
    serialized = json.dumps(cleaned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]


def build_cache_key(
    resource: str,
    *,
    lang: str,
    revision: int,
    identifier: int | str | None = None,
    params: dict[str, Any] | None = None,
    namespace: str | None = None,
) -> str:
    """Build a deterministic versioned Redis key.

    Examples:
      travel:v1:package:101:rev:5:lang:en
      travel:v1:packages:rev:12:lang:hi:filters:a1b2c3d4e5f60718
    """
    ns = namespace or get_settings().cache_namespace
    parts = [ns, SCHEMA_VERSION, resource]
    if identifier is not None:
        parts.append(str(identifier))
    parts.extend(["rev", str(revision), "lang", lang])
    if params is not None:
        parts.extend(["filters", _fingerprint(params)])
    return ":".join(parts)


def build_lock_key(cache_key: str) -> str:
    """Return the stampede-protection lock key for a given cache key."""
    return f"lock:{cache_key}"
