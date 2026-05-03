"""Нормализация и базовая фильтрация endpoint."""

from __future__ import annotations

from typing import Iterable, List

from endpoint_collector.models import Endpoint
from endpoint_collector.utils.url_utils import (
    get_host,
    has_excluded_extension,
    has_invalid_scheme,
    is_endpoint_url,
    is_http_url,
    is_internal,
    normalize_url,
    split_query_keys,
    url_to_path_and_query,
)


def normalize_endpoint(
    endpoint: Endpoint,
    *,
    allowed_domains: Iterable[str],
) -> Endpoint:
    """Дописать у endpoint поля normalized_url/path/domain/is_internal."""
    if not endpoint.url:
        return endpoint
    if not is_endpoint_url(endpoint.url):
        return endpoint

    endpoint.normalized_url = normalize_url(endpoint.url)
    path, _ = url_to_path_and_query(endpoint.url)
    endpoint.path = path
    endpoint.domain = get_host(endpoint.url)
    if not endpoint.query_params:
        endpoint.query_params = split_query_keys(endpoint.url)
    endpoint.is_internal = is_internal(endpoint.url, list(allowed_domains))
    if endpoint.method:
        endpoint.method = endpoint.method.upper()
    return endpoint


def is_acceptable(
    endpoint: Endpoint,
    *,
    excluded_extensions: Iterable[str],
    drop_external: bool = False,
) -> bool:
    """Возвращает True, если endpoint следует сохранить в отчёт."""
    if not endpoint.url or has_invalid_scheme(endpoint.url):
        return False
    if not is_endpoint_url(endpoint.url):
        return False
    src = getattr(endpoint.source_type, "value", endpoint.source_type)
    if src == "fuzzing":
        return True
    if has_excluded_extension(endpoint.url, list(excluded_extensions)):
        return False
    if drop_external and not endpoint.is_internal:
        return False
    return True


def normalize_all(
    endpoints: List[Endpoint], *, allowed_domains: Iterable[str]
) -> List[Endpoint]:
    return [normalize_endpoint(e, allowed_domains=allowed_domains) for e in endpoints]
