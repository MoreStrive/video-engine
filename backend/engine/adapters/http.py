from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping

from engine.workers.base import TransientError

Fetch = Callable[[str, Mapping[str, str]], dict]


class HttpStatusError(Exception):
    """An HTTP error status. Deliberately carries no URL (URLs may hold API keys)."""

    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


def get_json(url: str, headers: Mapping[str, str] | None = None, timeout: float = 30,
             opener: Callable = urllib.request.urlopen) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    try:
        with opener(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:2000] if exc.fp is not None else ""
        raise HttpStatusError(exc.code, body) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
        raise TransientError(f"network error: {type(exc).__name__}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise TransientError("response was not JSON") from None
