"""
Keeps keys out of logs and stored errors. Telegram and exchangerate-api take the
key in the URL, and httpx puts the URL in its error messages.

Every Settings object registers its keys here (config.py), so a key saved while
CheapTrip runs is known before it is first used, and the one it replaces stays masked.
"""
from __future__ import annotations

import json
import re
import threading
from typing import Iterable, Optional, Set
from urllib.parse import quote, quote_plus

MASK = "***"
# Shorter values aren't real keys, and masking them would blank out ordinary text
MIN_SECRET_CHARS = 8

_END = r"[^/\s\"'<>\\?#]+"
# Keys recognised by their shape or place, also when they aren't this install's
_PATTERNS = (
    (re.compile(rf"(api\.telegram\.org(?::\d+)?/(?:file/)?bot){_END}", re.IGNORECASE), rf"\1{MASK}"),
    (re.compile(rf"(/bot)\d+(?::|%3A){_END}", re.IGNORECASE), rf"\1{MASK}"),
    (re.compile(r"(?<!\d)\d{6,}(?::|%3A)[A-Za-z0-9_-]{30,}", re.IGNORECASE), MASK),
    (re.compile(rf"(exchangerate-api\.com/v\d+/){_END}", re.IGNORECASE), rf"\1{MASK}"),
)

_lock = threading.Lock()
_known: Set[str] = set()
_known_re: Optional[re.Pattern] = None


def _spellings(secret: str) -> Set[str]:
    """The key as written, in a URL, and inside JSON or a repr()."""
    return {secret, quote(secret), quote(secret, safe=""), quote_plus(secret),
            json.dumps(secret)[1:-1], repr(secret)[1:-1]}


def remember_secrets(secrets: Iterable[str]) -> None:
    """Mask these values from now on (until the process ends)."""
    global _known_re
    new = {s.strip() for s in secrets if len(s.strip()) >= MIN_SECRET_CHARS}
    with _lock:
        if new <= _known:
            return
        _known.update(new)
        # Longest first: a key that starts with another one is masked whole
        spellings = sorted({s for key in _known for s in _spellings(key)}, key=len, reverse=True)
        _known_re = re.compile("|".join(map(re.escape, spellings)), re.IGNORECASE)


def mask_secrets(text: str) -> str:
    """`text` with every known key, and anything placed like one, replaced by ***."""
    if _known_re is not None:
        text = _known_re.sub(MASK, text)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def describe_error(exc: BaseException) -> str:
    """The error's type and HTTP status, for requests whose URL or headers hold a key."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    name = type(exc).__name__
    return f"{name} (HTTP {status})" if status else name
