"""Centralized translation loader and Accept-Language negotiation."""

import json
from pathlib import Path
from typing import Any

SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "hi", "gu")
DEFAULT_LANGUAGE: str = "en"
_LOCALES_DIR = Path(__file__).resolve().parent / "locales"


def _load_catalogs() -> dict[str, dict[str, str]]:
    catalogs: dict[str, dict[str, str]] = {}
    for lang in SUPPORTED_LANGUAGES:
        file_path = _LOCALES_DIR / f"{lang}.json"
        with file_path.open("r", encoding="utf-8") as fh:
            catalogs[lang] = json.load(fh)
    return catalogs


_CATALOGS: dict[str, dict[str, str]] = _load_catalogs()


def normalize_language(accept_language: str | None) -> str:
    """Resolve the best supported language from an Accept-Language header.

    Handles regional tags (e.g. ``hi-IN``, ``gu-IN``), quality weights (``q=``),
    and falls back to ``en`` when no supported language matches.
    """
    if not accept_language:
        return DEFAULT_LANGUAGE

    candidates: list[tuple[float, int, str]] = []
    for index, raw_part in enumerate(accept_language.split(",")):
        part = raw_part.strip()
        if not part:
            continue
        sections = [s.strip() for s in part.split(";")]
        tag = sections[0].lower()
        weight = 1.0
        for param in sections[1:]:
            if param.lower().startswith("q="):
                try:
                    weight = float(param[2:])
                except ValueError:
                    weight = 0.0
                break
        if weight <= 0:
            continue
        base_tag = tag.split("-", 1)[0]
        if base_tag in SUPPORTED_LANGUAGES:
            candidates.append((weight, -index, base_tag))

    if not candidates:
        return DEFAULT_LANGUAGE

    candidates.sort(reverse=True)
    return candidates[0][2]


def translate(key: str, lang: str = DEFAULT_LANGUAGE, **kwargs: Any) -> str:
    """Return a localised message for ``key`` with English fallback."""
    resolved_lang = lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
    template = _CATALOGS.get(resolved_lang, {}).get(key)
    if template is None:
        template = _CATALOGS[DEFAULT_LANGUAGE].get(key, key)
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, ValueError):
            return template
    return template


def localize_field(value: dict[str, Any] | str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Extract a localised string from a JSONB multilingual mapping."""
    if isinstance(value, str):
        return value
    resolved_lang = lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE
    return (
        value.get(resolved_lang)
        or value.get(DEFAULT_LANGUAGE)
        or next((str(v) for v in value.values() if v), "")
    )


def get_all_catalogs() -> dict[str, dict[str, str]]:
    """Return a copy of all loaded translation catalogs (used by tests)."""
    return {lang: dict(entries) for lang, entries in _CATALOGS.items()}
