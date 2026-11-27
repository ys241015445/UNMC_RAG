"""Keep one link per page inside a single chatbot response."""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

_MARKDOWN_OR_BARE_URL = re.compile(
    r"\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s<>)\]]+)",
    flags=re.IGNORECASE,
)
_TRAILING_PUNCTUATION = ".,;:!?\"'"
_EMPTY_ITEM = re.compile(r"\s*(?:[-*•]|\d+[.)])?\s*[.。]?\s*")
_DANGLING_CONNECTOR = re.compile(r"\b(?:and|or)\s+(?=[,.;:!?]|\n|$)")


def page_link_key(location: str) -> str | None:
    """Identity of an http(s) page, ignoring the chunk fragment and a trailing slash."""

    raw = location.strip()
    if not raw.lower().startswith(("http://", "https://")):
        return None
    parts = urlsplit(raw)
    if not parts.netloc:
        return None
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def display_url(location: str) -> str:
    """Page URL shown to the participant, without a chunk fragment."""

    base = location.strip().split("#", 1)[0].strip()
    parts = urlsplit(base)
    path = parts.path if parts.path in {"", "/"} else parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def collapse_duplicate_links(text: str) -> str:
    """Drop later copies of a page link, including `#chunk` variants of the same page."""

    seen: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        if match.group(2):
            label, url = match.group(1), match.group(2)
            key = page_link_key(url)
            if key is None or key not in seen:
                if key is not None:
                    seen.add(key)
                return match.group(0)
            return label
        url, trail = _split_trailing_punctuation(match.group(3))
        key = page_link_key(url)
        if key is None:
            return match.group(0)
        if key in seen:
            return trail
        seen.add(key)
        return url + trail

    lines: list[str] = []
    for line in text.splitlines():
        cleaned = _MARKDOWN_OR_BARE_URL.sub(replace, line)
        cleaned = _DANGLING_CONNECTOR.sub("", cleaned)
        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
        cleaned = re.sub(r" +([,.;:!?])", r"\1", cleaned)
        cleaned = re.sub(r"\(\s*\)", "", cleaned).rstrip()
        if line.strip() and _EMPTY_ITEM.fullmatch(cleaned):
            continue
        lines.append(cleaned)
    return "\n".join(lines).strip()


def _split_trailing_punctuation(url: str) -> tuple[str, str]:
    trail = ""
    while url and url[-1] in _TRAILING_PUNCTUATION:
        trail = url[-1] + trail
        url = url[:-1]
    return url, trail
