"""Python-обёртка над Node.js анализатором JavaScript-кода.

Запускает Node.js скрипт `js_analyzer/analyzer.js`, передавая JS-код через stdin
и получая на stdout JSON со списком найденных сетевых вызовов.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.utils.logging_utils import get_logger
from endpoint_collector.utils.url_utils import (
    get_host,
    is_endpoint_url,
    is_http_url,
    normalize_url,
    safe_urljoin,
    split_query_keys,
    url_to_path_and_query,
)

logger = get_logger(__name__)


_REQUEST_TYPE_BY_KIND: Dict[str, RequestType] = {
    "fetch": RequestType.FETCH,
    "xhr": RequestType.XHR,
    "axios": RequestType.AXIOS,
    "axios_instance": RequestType.AXIOS_INSTANCE,
    "ky": RequestType.KY,
    "got": RequestType.GOT,
    "jquery": RequestType.JQUERY_AJAX,
    "angular": RequestType.ANGULAR_HTTP,
    "websocket": RequestType.WEBSOCKET,
    "eventsource": RequestType.EVENTSOURCE,
}


@dataclass
class JsAnalyzerResult:
    endpoints: List[Endpoint]
    error: Optional[str] = None


class JsAnalyzer:
    """Менеджер вызова Node.js-анализатора."""

    def __init__(
        self,
        cmd: Sequence[str] | None = None,
        *,
        timeout: float = 30.0,
    ) -> None:
        self._cmd: List[str] = list(cmd) if cmd else self._default_cmd()
        self._timeout = timeout
        self._lock = asyncio.Lock()
        self._available: Optional[bool] = None

    @staticmethod
    def _default_cmd() -> List[str]:
        analyzer = Path(__file__).resolve().parents[2] / "js_analyzer" / "analyzer.js"
        return ["node", str(analyzer)]

    async def is_available(self) -> bool:
        """Проверить, доступен ли Node.js и сам анализатор."""
        if self._available is not None:
            return self._available
        node_bin = self._cmd[0] if self._cmd else "node"
        if shutil.which(node_bin) is None:
            self._available = False
            return False
        if len(self._cmd) > 1:
            script = self._cmd[1]
            if not os.path.isfile(script):
                self._available = False
                return False
        self._available = True
        return True

    async def analyze(
        self,
        code: str,
        *,
        source: str,
        depth: int,
        base_url: str,
    ) -> JsAnalyzerResult:
        """Передать JS-код анализатору и собрать endpoint."""
        if not code or not code.strip():
            return JsAnalyzerResult(endpoints=[])

        if not await self.is_available():
            return JsAnalyzerResult(endpoints=[], error="js_analyzer_unavailable")

        try:
            async with self._lock:
                proc = await asyncio.create_subprocess_exec(
                    *self._cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(
                        proc.communicate(code.encode("utf-8", errors="replace")),
                        timeout=self._timeout,
                    )
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
                    return JsAnalyzerResult(endpoints=[], error="js_analyzer_timeout")
        except FileNotFoundError:
            return JsAnalyzerResult(endpoints=[], error="node_not_found")
        except Exception as exc:  # noqa: BLE001
            logger.exception("JS analyzer failed for %s", source)
            return JsAnalyzerResult(endpoints=[], error=f"js_analyzer_error: {exc.__class__.__name__}")

        if proc.returncode != 0:
            err_text = (stderr or b"").decode("utf-8", errors="replace").strip()
            logger.warning("js_analyzer rc=%s err=%s", proc.returncode, err_text[:200])
            return JsAnalyzerResult(endpoints=[], error=f"js_analyzer_rc_{proc.returncode}")

        try:
            payload = json.loads(stdout.decode("utf-8", errors="replace") or "{}")
        except json.JSONDecodeError:
            return JsAnalyzerResult(endpoints=[], error="js_analyzer_bad_json")

        items = payload.get("calls") or []
        endpoints: List[Endpoint] = []
        for item in items:
            ep = _to_endpoint(item, source=source, depth=depth, base_url=base_url)
            if ep is not None:
                endpoints.append(ep)
        return JsAnalyzerResult(endpoints=endpoints, error=None)


def _confidence_from_str(value: Optional[str]) -> Confidence:
    if value == "high":
        return Confidence.HIGH
    if value == "low":
        return Confidence.LOW
    return Confidence.MEDIUM


def _to_endpoint(
    item: Dict[str, object],
    *,
    source: str,
    depth: int,
    base_url: str,
) -> Optional[Endpoint]:
    raw_url = (item.get("url") or "").strip() if isinstance(item.get("url"), str) else ""
    if not raw_url:
        return None

    absolute = raw_url
    if not is_endpoint_url(absolute):
        absolute = safe_urljoin(base_url, raw_url)
    if not is_endpoint_url(absolute):
        return None

    method = str(item.get("method") or "GET").upper()
    kind = str(item.get("kind") or "").lower()
    request_type = _REQUEST_TYPE_BY_KIND.get(kind, RequestType.API_CALL)
    confidence = _confidence_from_str(str(item.get("confidence") or "medium"))

    query_params = list(item.get("query_params") or []) or split_query_keys(absolute)
    body_params = list(item.get("body_params") or [])
    headers = list(item.get("headers") or [])
    content_type = item.get("content_type")
    line = item.get("line")
    raw_value = item.get("raw") or raw_url

    path, _ = url_to_path_and_query(absolute)

    return Endpoint(
        url=absolute,
        normalized_url=normalize_url(absolute),
        path=path,
        domain=get_host(absolute),
        method=method,
        query_params=[str(x) for x in query_params],
        body_params=[str(x) for x in body_params],
        headers=[str(x) for x in headers],
        content_type=str(content_type) if content_type else None,
        source=source,
        source_type=SourceType.JAVASCRIPT,
        request_type=request_type,
        depth=depth,
        confidence=confidence,
        line=int(line) if isinstance(line, (int, float)) else None,
        raw_value=str(raw_value)[:500],
        extra={"unresolved_parts": item.get("unresolved_parts") or []},
    )
