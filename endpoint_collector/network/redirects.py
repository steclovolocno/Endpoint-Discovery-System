"""Извлечение endpoint из цепочки перенаправлений."""

from __future__ import annotations

from typing import Iterable, List

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.utils.url_utils import (
    is_http_url,
    normalize_url,
    split_query_keys,
    url_to_path_and_query,
    get_host,
)


def endpoints_from_redirects(
    chain: Iterable[str], final_url: str, *, depth: int, source: str
) -> List[Endpoint]:
    """По цепочке редиректов сформировать список endpoint."""
    endpoints: List[Endpoint] = []
    seen: set[str] = set()
    for url in list(chain) + [final_url]:
        if not url or not is_http_url(url) or url in seen:
            continue
        seen.add(url)
        path, _ = url_to_path_and_query(url)
        endpoints.append(
            Endpoint(
                url=url,
                normalized_url=normalize_url(url),
                path=path,
                domain=get_host(url),
                method="GET",
                query_params=split_query_keys(url),
                source=source,
                source_type=SourceType.REDIRECT,
                request_type=RequestType.LINK,
                depth=depth,
                confidence=Confidence.HIGH,
                raw_value=url,
            )
        )
    return endpoints
