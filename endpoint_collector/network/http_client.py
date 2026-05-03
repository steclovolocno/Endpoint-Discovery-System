"""Асинхронный HTTP-клиент.

Тонкая обёртка над :mod:`httpx`: предоставляет согласованную структуру
:class:`FetchResult` со всеми сведениями, необходимыми для последующего анализа.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import httpx

from endpoint_collector.utils.logging_utils import get_logger

logger = get_logger(__name__)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status_code: Optional[int] = None
    headers: Dict[str, str] = field(default_factory=dict)
    content_type: Optional[str] = None
    body: bytes = b""
    text: str = ""
    redirect_chain: List[str] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 400 and not self.error


class HttpClient:
    """Async HTTP-клиент с лимитом параллелизма и ограничением размера ответа."""

    def __init__(
        self,
        *,
        timeout: float = 15.0,
        concurrency: int = 8,
        user_agent: str = "EndpointCollector/0.1",
        verify_tls: bool = True,
        follow_redirects: bool = True,
        max_response_bytes: int = 5 * 1024 * 1024,
    ) -> None:
        self._timeout = timeout
        self._max_response_bytes = max_response_bytes
        self._semaphore = asyncio.Semaphore(concurrency)
        self._client = httpx.AsyncClient(
            timeout=timeout,
            verify=verify_tls,
            follow_redirects=follow_redirects,
            headers={"User-Agent": user_agent, "Accept": "*/*"},
            http2=True,
        )

    async def __aenter__(self) -> "HttpClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch(self, url: str, *, method: str = "GET") -> FetchResult:
        """Загрузить ресурс и вернуть :class:`FetchResult`.

        Сетевые и парсинговые ошибки не пробрасываются наружу — они оседают
        в поле :attr:`FetchResult.error`.
        """
        result = FetchResult(url=url, final_url=url)
        async with self._semaphore:
            try:
                async with self._client.stream(method, url) as response:
                    chunks: List[bytes] = []
                    received = 0
                    async for chunk in response.aiter_bytes():
                        received += len(chunk)
                        if received > self._max_response_bytes:
                            result.error = "response_too_large"
                            break
                        chunks.append(chunk)

                    body = b"".join(chunks)
                    result.body = body
                    result.status_code = response.status_code
                    result.headers = {k.lower(): v for k, v in response.headers.items()}
                    result.content_type = result.headers.get("content-type", "").split(";")[0].strip().lower() or None
                    result.final_url = str(response.url)
                    result.redirect_chain = [str(r.url) for r in response.history]
                    try:
                        result.text = body.decode(response.encoding or "utf-8", errors="replace")
                    except Exception:
                        result.text = body.decode("utf-8", errors="replace")
            except httpx.TimeoutException:
                result.error = "timeout"
            except httpx.TooManyRedirects:
                result.error = "too_many_redirects"
            except httpx.RequestError as exc:
                result.error = f"request_error: {exc.__class__.__name__}"
            except Exception as exc:  # noqa: BLE001
                logger.exception("Unexpected fetch error for %s", url)
                result.error = f"unexpected: {exc.__class__.__name__}"

            if result.error and not result.redirect_chain:
                try:
                    nf = await self._client.head(url, follow_redirects=False)
                    if nf.status_code in (301, 302, 303, 307, 308):
                        location = nf.headers.get("location")
                        if location:
                            result.status_code = nf.status_code
                            result.headers = {k.lower(): v for k, v in nf.headers.items()}
                            result.redirect_chain = [url]
                            result.final_url = location
                except Exception:
                    pass
        return result
