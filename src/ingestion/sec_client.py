"""SEC EDGAR client with a named User-Agent, disk cache, and a request cap."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

import httpx


class SecClientError(RuntimeError):
    pass


class RateLimiter:
    """Space requests so the client stays under the SEC published cap."""

    def __init__(self, min_interval_seconds: float) -> None:
        self.min_interval_seconds = min_interval_seconds
        self._lock = threading.Lock()
        self._next_at = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_at:
                time.sleep(self._next_at - now)
            self._next_at = time.monotonic() + self.min_interval_seconds


class SecClient:
    def __init__(
        self,
        user_agent: str,
        cache_dir: Path,
        min_interval_seconds: float = 0.15,
        max_retries: int = 5,
        timeout_seconds: float = 60.0,
    ) -> None:
        if not user_agent or " " not in user_agent:
            raise SecClientError(
                "SEC_USER_AGENT must identify this project and include contact text."
            )
        self.user_agent = user_agent
        self.cache_dir = cache_dir
        self.max_retries = max_retries
        self.limiter = RateLimiter(min_interval_seconds)
        self._client = httpx.Client(
            headers={
                "User-Agent": user_agent,
                "Accept": "application/json,text/html,*/*",
            },
            timeout=timeout_seconds,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def get_json(self, url: str, cache_key: str, refresh: bool = False) -> dict:
        path = self.cache_dir / f"{cache_key}.json"
        if path.exists() and not refresh:
            return json.loads(path.read_text(encoding="utf-8"))
        body = self._get_bytes(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        return json.loads(body.decode("utf-8"))

    def get_file(self, url: str, relative_path: str, refresh: bool = False) -> tuple[Path, str]:
        path = self.cache_dir / relative_path
        if path.exists() and path.stat().st_size > 0 and not refresh:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            return path, digest
        body = self._get_bytes(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        return path, hashlib.sha256(body).hexdigest()

    def _get_bytes(self, url: str) -> bytes:
        last_error = "no response"
        for attempt in range(self.max_retries):
            self.limiter.wait()
            try:
                response = self._client.get(url)
            except httpx.HTTPError as exc:
                last_error = str(exc)
                time.sleep(min(2**attempt, 30))
                continue
            if response.status_code == 200 and response.content:
                return response.content
            last_error = f"HTTP {response.status_code} for {url}"
            if response.status_code in {429, 500, 502, 503, 504}:
                time.sleep(min(2**attempt, 30))
                continue
            break
        raise SecClientError(last_error)
