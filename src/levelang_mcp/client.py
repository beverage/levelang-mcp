"""Async HTTP client for the Levelang translation API."""

from __future__ import annotations

from typing import Any, Self

import httpx

from .config import get_settings


class LevelangClient:
    """Async HTTP client wrapping the Levelang backend API.

    Uses a shared httpx.AsyncClient for connection reuse across requests.
    Supports async context manager protocol for clean shutdown::

        async with LevelangClient() as client:
            result = await client.translate(...)
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.api_base_url
        self._api_key = settings.api_key
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                connect=5.0,
                read=30.0,
                write=10.0,
                pool=5.0,
            ),
            limits=httpx.Limits(
                max_connections=10,
                max_keepalive_connections=2,
                keepalive_expiry=5,
            ),
            transport=httpx.AsyncHTTPTransport(retries=1),
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()

    def _headers(self) -> dict[str, str]:
        """Build request headers, conditionally including auth."""
        headers: dict[str, str] = {
            "Content-Type": "application/json",
        }
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def translate(
        self,
        text: str,
        target_language_code: str,
        level: str,
        mood: str,
        source_language_code: str | None = None,
        mode: str | None = None,
        model: str | None = None,
        include_groups: bool | None = None,
    ) -> dict[str, Any]:
        """Call POST /translate and return the response dict.

        ``include_groups`` asks for the French sentence breakdown. A service key
        has no plan, so asking is enough; it is left out of the body when None,
        so the request matches a client that shows no breakdown.
        """
        body: dict[str, Any] = {
            "text": text,
            "target_language_code": target_language_code,
            "level": level,
            "mood": mood,
        }
        if source_language_code is not None:
            body["source_language_code"] = source_language_code
        if mode is not None:
            body["mode"] = mode
        if model is not None:
            body["model"] = model
        if include_groups is not None:
            body["include_groups"] = include_groups
        response = await self._client.post(
            f"{self.base_url}/translate",
            headers=self._headers(),
            json=body,
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json()
        return result

    async def lookup_word(
        self,
        text: str,
        span: tuple[int, int],
        level: str,
        mood: str,
        mode: str,
        english: str | None = None,
        group: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        """Call POST /words/lookup: the word card for one tapped chunk of French.

        Returns the card and the response's Server-Timing header (each stage's
        milliseconds), or None when the backend sent none.
        """
        body: dict[str, Any] = {
            "language": "fra",
            "text": text,
            "chunk": {"span": list(span)},
            "level": level,
            "mood": mood,
            "mode": mode,
        }
        if english:
            body["english"] = english
        if group is not None:
            body["group"] = group
        response = await self._client.post(
            f"{self.base_url}/words/lookup",
            headers=self._headers(),
            json=body,
        )
        response.raise_for_status()
        card: dict[str, Any] = response.json()
        return card, response.headers.get("server-timing")

    async def get_languages(self) -> dict[str, Any]:
        """Call GET /languages/details and return full language configs."""
        response = await self._client.get(
            f"{self.base_url}/languages/details",
            headers=self._headers(),
            timeout=10.0,
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json()
        return result

    async def get_language(self, code: str) -> dict[str, Any]:
        """Call GET /languages/{code} and return single language config."""
        response = await self._client.get(
            f"{self.base_url}/languages/{code}",
            headers=self._headers(),
            timeout=10.0,
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json()
        return result

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()
