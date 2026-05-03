"""Фаззинг скрытых путей по словарю.

Аккуратно проверяет наличие путей по словарю (по умолчанию выключен).
Управляется через CLI-флаги.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.network.http_client import HttpClient
from endpoint_collector.utils.logging_utils import get_logger
from endpoint_collector.utils.url_utils import (
    get_host,
    is_http_url,
    normalize_url,
    safe_urljoin,
    split_query_keys,
    url_to_path_and_query,
)

logger = get_logger(__name__)


@dataclass
class FuzzingResult:
    endpoints: List[Endpoint] = field(default_factory=list)
    new_urls: List[str] = field(default_factory=list)


def load_wordlist(path: Path | None) -> List[str]:
    """Загрузить словарь путей из текстового файла."""
    if not path or not Path(path).is_file():
        return _DEFAULT_WORDLIST
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            words = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        return words or _DEFAULT_WORDLIST
    except OSError:
        return _DEFAULT_WORDLIST


_DEFAULT_WORDLIST = [
    "robots.txt", "sitemap.xml", ".env", ".git/HEAD",
    "admin", "admin/", "administrator", "login", "logout",
    "register", "user", "users", "account", "profile",
    "api", "api/", "api/v1", "api/v2", "graphql",
    "config", "config.json", "package.json", "swagger.json",
    "openapi.json", "openapi.yaml", "docs", "health",
    "status", "metrics", "phpinfo.php", "server-status",
    "wp-admin", "wp-login.php", "backup", "backup.zip",
    "uploads", "static", "assets", "_next", "_nuxt",
]


async def fuzz_paths(
    base_urls: Iterable[str],
    wordlist: List[str],
    *,
    client: HttpClient,
    depth: int,
    max_requests: int = 200,
    accepted_statuses: Iterable[int] = (200, 201, 202, 204, 301, 302, 401, 403),
) -> FuzzingResult:
    """Перебрать слова, отметить успешные ответы как endpoint."""
    accepted = set(accepted_statuses)
    result = FuzzingResult()
    if not wordlist:
        return result

    seen_norm: set[str] = set()
    requests_made = 0

    for base in base_urls:
        if not is_http_url(base):
            continue
        for word in wordlist:
            if requests_made >= max_requests:
                logger.info("fuzzing: достигнут лимит запросов %s", max_requests)
                return result
            requests_made += 1

            target = safe_urljoin(_ensure_trailing_slash(base), word.lstrip("/"))
            if not is_http_url(target):
                continue

            norm = normalize_url(target)
            if norm in seen_norm:
                continue
            seen_norm.add(norm)

            fr = await client.fetch(target, method="HEAD")
            if fr.status_code is None or fr.status_code == 405:
                fr = await client.fetch(target, method="GET")

            if fr.status_code is None or fr.status_code not in accepted:
                continue

            path, _ = url_to_path_and_query(target)
            result.new_urls.append(target)
            result.endpoints.append(
                Endpoint(
                    url=target,
                    normalized_url=norm,
                    path=path,
                    domain=get_host(target),
                    method="GET",
                    query_params=split_query_keys(target),
                    source=base,
                    source_type=SourceType.FUZZING,
                    request_type=RequestType.LINK,
                    depth=depth,
                    confidence=Confidence.MEDIUM,
                    raw_value=word,
                    extra={"http_status": fr.status_code},
                )
            )
    return result


def _ensure_trailing_slash(url: str) -> str:
    if not url.endswith("/"):
        return url + "/"
    return url
