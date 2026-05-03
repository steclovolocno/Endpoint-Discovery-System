"""Динамический анализ страниц через Playwright (опционально).

Если Playwright не установлен или браузер не настроен, модуль возвращает
ошибку без падения. Перехватывает сетевые запросы, возникающие при загрузке
страницы, и преобразует их в endpoint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.utils.logging_utils import get_logger
from endpoint_collector.utils.url_utils import (
    get_host,
    is_http_url,
    normalize_url,
    split_query_keys,
    url_to_path_and_query,
)

logger = get_logger(__name__)


@dataclass
class DynamicResult:
    endpoints: List[Endpoint] = field(default_factory=list)
    new_urls: List[str] = field(default_factory=list)
    error: Optional[str] = None


_RT_TO_REQUEST_TYPE = {
    "fetch": RequestType.FETCH,
    "xhr": RequestType.XHR,
    "script": RequestType.STATIC_RESOURCE,
    "image": RequestType.STATIC_RESOURCE,
    "stylesheet": RequestType.STATIC_RESOURCE,
    "document": RequestType.LINK,
    "media": RequestType.STATIC_RESOURCE,
    "font": RequestType.STATIC_RESOURCE,
    "websocket": RequestType.API_CALL,
}


async def analyze_dynamic(
    url: str,
    *,
    depth: int,
    timeout: float = 20.0,
) -> DynamicResult:
    """Запустить страницу в headless-браузере и собрать сетевые запросы."""
    try:
        from playwright.async_api import async_playwright  # type: ignore
    except Exception:
        return DynamicResult(error="playwright_not_installed")

    result = DynamicResult()
    captured: list[dict] = []

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()

            def on_request(req) -> None:
                try:
                    captured.append(
                        {
                            "url": req.url,
                            "method": req.method,
                            "headers": list((req.headers or {}).keys()),
                            "post_data": req.post_data,
                            "resource_type": req.resource_type,
                        }
                    )
                except Exception:
                    pass

            page.on("request", on_request)

            try:
                await page.goto(url, timeout=int(timeout * 1000), wait_until="networkidle")
            except Exception as exc:  # noqa: BLE001
                result.error = f"navigation_error: {exc.__class__.__name__}"

            await context.close()
            await browser.close()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Dynamic analysis failed for %s", url)
        return DynamicResult(error=f"dynamic_error: {exc.__class__.__name__}")

    seen: set[str] = set()
    for item in captured:
        captured_url = item["url"]
        if not is_http_url(captured_url):
            continue
        norm = normalize_url(captured_url)
        if norm in seen:
            continue
        seen.add(norm)
        path, _ = url_to_path_and_query(captured_url)
        rtype = _RT_TO_REQUEST_TYPE.get(item.get("resource_type") or "", RequestType.UNKNOWN)
        result.new_urls.append(captured_url)
        result.endpoints.append(
            Endpoint(
                url=captured_url,
                normalized_url=norm,
                path=path,
                domain=get_host(captured_url),
                method=item.get("method") or "GET",
                query_params=split_query_keys(captured_url),
                body_params=[],
                headers=item.get("headers") or [],
                source=url,
                source_type=SourceType.DYNAMIC,
                request_type=rtype,
                depth=depth,
                confidence=Confidence.HIGH,
                raw_value=captured_url,
                extra={
                    "resource_type": item.get("resource_type"),
                    "post_data_present": bool(item.get("post_data")),
                },
            )
        )
    return result
