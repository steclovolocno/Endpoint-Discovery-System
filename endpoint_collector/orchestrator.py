"""Оркестратор сканирования.

Управляет очередью ресурсов, обходит её с учётом ограничений и передаёт
содержимое в соответствующие парсеры/анализаторы. Все обнаруженные
endpoint и ресурсы сохраняются в общем :class:`Storage`.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
from typing import Deque, List, Optional, Set, Tuple

from endpoint_collector.analysis.deduplicator import collapse_templates, deduplicate
from endpoint_collector.analysis.dynamic_analyzer import analyze_dynamic
from endpoint_collector.analysis.fuzzing import fuzz_paths, load_wordlist
from endpoint_collector.analysis.js_analyzer import JsAnalyzer
from endpoint_collector.analysis.normalizer import (
    is_acceptable,
    normalize_endpoint,
)
from endpoint_collector.config import ScanConfig
from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    Resource,
    ResourceStatus,
    SourceType,
)
from endpoint_collector.network.http_client import FetchResult, HttpClient
from endpoint_collector.network.redirects import endpoints_from_redirects
from endpoint_collector.parsers.html_parser import parse_html
from endpoint_collector.parsers.regex_extractor import (
    extension_supports_regex,
    extract_urls_via_regex,
    supports_content_type,
)
from endpoint_collector.parsers.robots_parser import parse_robots
from endpoint_collector.parsers.sitemap_parser import parse_sitemap
from endpoint_collector.storage import Storage
from endpoint_collector.utils.hashing import sha256_bytes
from endpoint_collector.utils.logging_utils import get_logger
from endpoint_collector.utils.url_utils import (
    get_host,
    has_excluded_extension,
    has_invalid_scheme,
    is_http_url,
    is_internal,
    normalize_url,
    safe_urljoin,
    split_query_keys,
    url_to_path_and_query,
)

logger = get_logger(__name__)


class Orchestrator:
    """Центральный управляющий компонент."""

    def __init__(self, config: ScanConfig) -> None:
        self.config = config.normalize()
        self.storage = Storage()
        self._queue: Deque[Tuple[str, int, SourceType, Optional[str]]] = deque()
        self._seen: Set[str] = set()
        self._js_analyzer = JsAnalyzer(cmd=config.js_analyzer_cmd)

        self._allowed_domains = list(self.config.allowed_domains)
        if not self._allowed_domains:
            for url in self.config.start_urls:
                host = get_host(url)
                if host:
                    self._allowed_domains.append(host)

    async def run(self) -> Tuple[datetime, datetime]:
        """Выполнить сканирование. Возвращает (started_at, finished_at)."""
        started_at = datetime.now(timezone.utc)

        from urllib.parse import urlsplit, urlunsplit

        for url in self.config.start_urls:
            self._enqueue(url, depth=0, source_type=SourceType.HTML, source=None)
            parts = urlsplit(url)
            if parts.scheme and parts.netloc:
                root = urlunsplit((parts.scheme, parts.netloc, "/", "", ""))
                self._enqueue(safe_urljoin(root, "/robots.txt"), depth=0,
                              source_type=SourceType.ROBOTS, source=url)
                self._enqueue(safe_urljoin(root, "/sitemap.xml"), depth=0,
                              source_type=SourceType.SITEMAP, source=url)

        async with HttpClient(
            timeout=self.config.timeout,
            concurrency=self.config.concurrency,
            user_agent=self.config.user_agent,
            verify_tls=self.config.verify_tls,
            follow_redirects=self.config.follow_redirects,
            max_response_bytes=self.config.max_response_bytes,
        ) as client:
            await self._main_loop(client)

            if self.config.enable_fuzzing:
                await self._do_fuzzing(client)

        if self.config.enable_dynamic:
            await self._do_dynamic_for_start_urls()

        self._finalize_endpoints()

        finished_at = datetime.now(timezone.utc)
        logger.info(
            "Скан завершён: ресурсов=%s, endpoint=%s, ошибок=%s",
            len(self.storage.resources),
            len(self.storage.endpoints),
            len(self.storage.errors),
        )
        return started_at, finished_at

    async def _main_loop(self, client: HttpClient) -> None:
        in_flight: List[asyncio.Task] = []
        while self._queue or in_flight:
            while self._queue and len(in_flight) < self.config.concurrency:
                url, depth, src_type, src = self._queue.popleft()
                resource = Resource(
                    url=url,
                    normalized_url=normalize_url(url),
                    depth=depth,
                    status=ResourceStatus.PROCESSING,
                    source_url=src,
                    discovered_by=src_type,
                )
                self.storage.upsert_resource(resource)
                in_flight.append(asyncio.create_task(
                    self._process_one(client, resource, src_type)
                ))

            if not in_flight:
                break

            done, pending = await asyncio.wait(
                in_flight, return_when=asyncio.FIRST_COMPLETED
            )
            in_flight = list(pending)
            for task in done:
                exc = task.exception()
                if exc is not None:
                    logger.exception("worker task failed: %s", exc)

    async def _process_one(
        self,
        client: HttpClient,
        resource: Resource,
        src_type: SourceType,
    ) -> None:
        url = resource.url
        depth = resource.depth
        logger.debug("Загрузка ресурса (depth=%s, src=%s): %s", depth, src_type, url)

        fetch = await client.fetch(url)
        resource.http_status = fetch.status_code
        resource.headers = fetch.headers
        resource.content_type = fetch.content_type
        resource.redirect_chain = fetch.redirect_chain
        resource.processed_at = datetime.now(timezone.utc)
        if fetch.body:
            resource.body_hash = sha256_bytes(fetch.body)

        if fetch.redirect_chain:
            self.storage.add_endpoints(
                endpoints_from_redirects(
                    fetch.redirect_chain, fetch.final_url,
                    depth=depth, source=url,
                )
            )

        if fetch.error:
            resource.status = ResourceStatus.ERROR
            resource.error = fetch.error
            self.storage.add_error("http_client", fetch.error, url=url)
            return

        try:
            await self._dispatch(fetch, depth=depth, src_type=src_type)
        except Exception as exc:  # noqa: BLE001
            logger.exception("dispatch error for %s", url)
            self.storage.add_error("dispatch", f"{exc.__class__.__name__}: {exc}", url=url)
            resource.status = ResourceStatus.ERROR
            resource.error = f"dispatch_error: {exc.__class__.__name__}"
            return

        resource.status = ResourceStatus.PROCESSED

    async def _dispatch(
        self,
        fetch: FetchResult,
        *,
        depth: int,
        src_type: SourceType,
    ) -> None:
        url = fetch.final_url or fetch.url
        ct = (fetch.content_type or "").lower()
        path = url_to_path_and_query(url)[0].lower()

        if src_type == SourceType.ROBOTS or path.endswith("/robots.txt"):
            self._handle_robots(fetch.text, base_url=url, depth=depth)
            return

        if src_type == SourceType.SITEMAP or path.endswith(".xml") and "sitemap" in path:
            self._handle_sitemap(fetch.text, base_url=url, depth=depth)
            return

        if "html" in ct or path.endswith((".html", ".htm")) or (not ct and "<html" in fetch.text[:2048].lower()):
            await self._handle_html(fetch.text, base_url=url, depth=depth)
            return

        if "javascript" in ct or path.endswith((".js", ".mjs")):
            await self._handle_js(fetch.text, source=url, depth=depth, base_url=url)
            return

        if supports_content_type(ct) or extension_supports_regex(path):
            self._handle_regex(fetch.text, base_url=url, depth=depth)
            return

        logger.debug("Неизвестный content-type %s для %s — пропуск", ct, url)

    def _handle_robots(self, text: str, *, base_url: str, depth: int) -> None:
        result = parse_robots(text, base_url=base_url, depth=depth)
        self.storage.add_endpoints(result.endpoints)
        for sm in result.sitemaps:
            self._enqueue(sm, depth=depth, source_type=SourceType.SITEMAP, source=base_url)
        for u in result.new_urls:
            self._enqueue(u, depth=depth + 1, source_type=SourceType.ROBOTS, source=base_url)

    def _handle_sitemap(self, text: str, *, base_url: str, depth: int) -> None:
        result = parse_sitemap(text, base_url=base_url, depth=depth)
        self.storage.add_endpoints(result.endpoints)
        for sm in result.nested_sitemaps:
            self._enqueue(sm, depth=depth, source_type=SourceType.SITEMAP, source=base_url)
        for u in result.new_urls:
            self._enqueue(u, depth=depth + 1, source_type=SourceType.SITEMAP, source=base_url)

    async def _handle_html(self, html: str, *, base_url: str, depth: int) -> None:
        result = parse_html(html, base_url=base_url, depth=depth, source=base_url)
        self.storage.add_endpoints(result.endpoints)

        for u in result.new_urls:
            self._enqueue(u, depth=depth + 1, source_type=SourceType.HTML, source=base_url)

        for js_url in result.js_files:
            self._enqueue(js_url, depth=depth + 1, source_type=SourceType.JAVASCRIPT, source=base_url)

        for inline in result.inline_scripts:
            await self._handle_js(inline, source=base_url, depth=depth, base_url=base_url, inline=True)

    async def _handle_js(
        self,
        code: str,
        *,
        source: str,
        depth: int,
        base_url: str,
        inline: bool = False,
    ) -> None:
        if not code:
            return

        ast_result = await self._js_analyzer.analyze(
            code, source=source, depth=depth, base_url=base_url,
        )
        if ast_result.error and ast_result.error not in {"js_analyzer_unavailable"}:
            self.storage.add_error(
                "js_analyzer", ast_result.error, url=source if not inline else None
            )
        if ast_result.endpoints:
            self.storage.add_endpoints(ast_result.endpoints)
            for ep in ast_result.endpoints:
                self._enqueue(ep.url, depth=depth + 1,
                              source_type=SourceType.JAVASCRIPT, source=source)

        regex_result = extract_urls_via_regex(
            code, base_url=base_url, depth=depth, source=source,
        )
        self.storage.add_endpoints(regex_result.endpoints)
        for u in regex_result.new_urls:
            self._enqueue(u, depth=depth + 1, source_type=SourceType.JAVASCRIPT, source=source)

    def _handle_regex(self, text: str, *, base_url: str, depth: int) -> None:
        result = extract_urls_via_regex(
            text, base_url=base_url, depth=depth, source=base_url,
        )
        self.storage.add_endpoints(result.endpoints)
        for u in result.new_urls:
            self._enqueue(u, depth=depth + 1, source_type=SourceType.REGEX, source=base_url)

    async def _do_fuzzing(self, client) -> None:
        wordlist = load_wordlist(self.config.fuzzing_wordlist)
        try:
            result = await fuzz_paths(
                self.config.start_urls,
                wordlist,
                client=client,
                depth=0,
                max_requests=self.config.fuzzing_max_requests,
            )
            self.storage.add_endpoints(result.endpoints)
        except Exception as exc:  # noqa: BLE001
            logger.exception("fuzzing failed")
            self.storage.add_error("fuzzing", f"{exc.__class__.__name__}: {exc}")

    async def _do_dynamic_for_start_urls(self) -> None:
        for url in self.config.start_urls:
            try:
                result = await analyze_dynamic(url, depth=0, timeout=self.config.timeout)
                if result.error:
                    self.storage.add_error("dynamic", result.error, url=url)
                    continue
                self.storage.add_endpoints(result.endpoints)
            except Exception as exc:  # noqa: BLE001
                logger.exception("dynamic failed for %s", url)
                self.storage.add_error("dynamic", f"{exc.__class__.__name__}: {exc}", url=url)

    def _finalize_endpoints(self) -> None:
        normalized = []
        for ep in self.storage.endpoints:
            ep = normalize_endpoint(ep, allowed_domains=self._allowed_domains)
            if is_acceptable(
                ep,
                excluded_extensions=self.config.excluded_extensions,
                drop_external=False,
            ):
                normalized.append(ep)
        deduped = deduplicate(normalized)
        self.storage.endpoints = collapse_templates(deduped)

    def _enqueue(
        self,
        url: str,
        *,
        depth: int,
        source_type: SourceType,
        source: Optional[str],
    ) -> None:
        if not url or has_invalid_scheme(url) or not is_http_url(url):
            return
        if depth > self.config.max_depth:
            return
        if has_excluded_extension(url, self.config.excluded_extensions):
            return
        if not is_internal(url, self._allowed_domains):
            return

        norm = normalize_url(url)
        if norm in self._seen:
            return
        if len(self._seen) >= self.config.max_urls:
            return
        self._seen.add(norm)
        self._queue.append((url, depth, source_type, source))
