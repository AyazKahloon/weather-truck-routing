"""Short-lived cache of finished API responses.

A cached plan still costs real CPU: every route is decoded, measured and simplified again
(about 0.1 s each, and a trip with detours has up to nine). Identical requests (a shared link,
a demo trip, "Try again") get the finished answer instead. Ten minutes is well inside the one
hour that weather and plans are cached for, so a cached answer is never older than its inputs.
Like the other caches it fails open: if the cache is down the response is simply computed.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from typing import Any

from django.core.cache import BaseCache

logger = logging.getLogger(__name__)

RESPONSE_TTL_S = 10 * 60
KEY_VERSION = "v2"  # bump whenever a cached response changes shape


def response_key(kind: str, payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return f"resp:{KEY_VERSION}:{kind}:{digest}"


def cached_response(cache: BaseCache, key: str, build: Callable[[], Any]) -> Any:
    try:
        hit = cache.get(key)
    except Exception:  # a cache outage must not take the API down
        logger.warning("response cache read failed", exc_info=True)
        hit = None
    if hit is not None:
        return hit
    data = build()
    try:
        cache.set(key, data, RESPONSE_TTL_S)
    except Exception:
        logger.warning("response cache write failed", exc_info=True)
    return data
