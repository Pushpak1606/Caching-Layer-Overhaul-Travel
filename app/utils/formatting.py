"""Formatting and safe JSON serialization utilities."""

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any


class SafeJSONEncoder(json.JSONEncoder):
    """JSON encoder supporting Decimal, date, and timezone-aware datetime."""

    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return f"{o:.2f}"
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, date):
            return o.isoformat()
        return super().default(o)


def to_json(data: Any) -> str:
    """Serialize data safely to UTF-8 JSON without ASCII escaping."""
    return json.dumps(data, cls=SafeJSONEncoder, ensure_ascii=False, separators=(",", ":"))


def from_json(raw: str | bytes) -> Any:
    """Deserialize JSON safely."""
    return json.loads(raw)


def format_decimal(value: Decimal | float | int | None) -> str | None:
    """Normalize a numeric value to a two-decimal string for cache keys/output."""
    if value is None:
        return None
    return f"{Decimal(str(value)):.2f}"
