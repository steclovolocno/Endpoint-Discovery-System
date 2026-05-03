"""Парсер robots.txt.

Извлекает Allow, Disallow и Sitemap-директивы. Возвращает абсолютные URL.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.utils.url_utils import (
    get_host,
    is_http_url,
    normalize_url,
    safe_urljoin,
    split_query_keys,
    url_to_path_and_query,
)


@dataclass
class RobotsExtraction:
    new_urls: List[str] = field(default_factory=list)
    sitemaps: List[str] = field(default_factory=list)
    endpoints: List[Endpoint] = field(default_factory=list)


def parse_robots(text: str, *, base_url: str, depth: int) -> RobotsExtraction:
    """Парсинг robots.txt по строкам.

    Реализован по толерантному к регистру и пробелам сценарию.
    """
    extraction = RobotsExtraction()
    if not text:
        return extraction

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        if not value:
            continue

        if key in {"allow", "disallow"}:
            absolute = safe_urljoin(base_url, value)
            if not is_http_url(absolute):
                continue
            extraction.new_urls.append(absolute)
            path, _ = url_to_path_and_query(absolute)
            extraction.endpoints.append(
                Endpoint(
                    url=absolute,
                    normalized_url=normalize_url(absolute),
                    path=path,
                    domain=get_host(absolute),
                    method="GET",
                    query_params=split_query_keys(absolute),
                    source=base_url,
                    source_type=SourceType.ROBOTS,
                    request_type=RequestType.LINK,
                    depth=depth,
                    confidence=Confidence.MEDIUM,
                    raw_value=raw_line.strip(),
                    extra={"robots_directive": key},
                )
            )
        elif key == "sitemap":
            absolute = safe_urljoin(base_url, value)
            if is_http_url(absolute):
                extraction.sitemaps.append(absolute)
                extraction.new_urls.append(absolute)
                path, _ = url_to_path_and_query(absolute)
                extraction.endpoints.append(
                    Endpoint(
                        url=absolute,
                        normalized_url=normalize_url(absolute),
                        path=path,
                        domain=get_host(absolute),
                        method="GET",
                        query_params=split_query_keys(absolute),
                        source=base_url,
                        source_type=SourceType.ROBOTS,
                        request_type=RequestType.LINK,
                        depth=depth,
                        confidence=Confidence.HIGH,
                        raw_value=raw_line.strip(),
                        extra={"robots_directive": "sitemap"},
                    )
                )

    return extraction
