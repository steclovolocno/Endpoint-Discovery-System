"""Утилиты работы с URL.

Содержит функции нормализации, объединения относительных и абсолютных адресов,
проверки принадлежности домену и фильтрации по схемам/расширениям.
"""

from __future__ import annotations

import os
from typing import Iterable, Optional, Tuple
from urllib.parse import (
    SplitResult,
    parse_qsl,
    quote,
    unquote,
    urlencode,
    urljoin,
    urlsplit,
    urlunsplit,
)

import tldextract


_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "mc_cid", "mc_eid",
}

_INVALID_SCHEMES = {"javascript", "mailto", "tel", "data", "about", "blob"}


def is_http_url(url: str) -> bool:
    """Возвращает True, если URL похож на http/https."""
    if not url:
        return False
    parts = urlsplit(url)
    return parts.scheme in {"http", "https"} and bool(parts.netloc)


def is_endpoint_url(url: str) -> bool:
    """True для всех схем, которые могут описывать сетевой endpoint
    (http/https/ws/wss). Используется при финальной фильтрации endpoint."""
    if not url:
        return False
    parts = urlsplit(url)
    return parts.scheme in {"http", "https", "ws", "wss"} and bool(parts.netloc)


def has_invalid_scheme(url: str) -> bool:
    """Проверка на схемы, которые нельзя использовать как endpoint."""
    if not url:
        return True
    head = url.strip().split(":", 1)[0].lower()
    return head in _INVALID_SCHEMES


def safe_urljoin(base: Optional[str], ref: str) -> str:
    """Аккуратный urljoin: не падает на None и пустых строках."""
    if not ref:
        return base or ""
    if not base:
        return ref
    try:
        return urljoin(base, ref)
    except Exception:
        return ref


def get_registered_domain(url: str) -> str:
    """Возвращает зарегистрированный домен (eTLD+1)."""
    if not url:
        return ""
    try:
        ext = tldextract.extract(url)
        if ext.domain and ext.suffix:
            return f"{ext.domain}.{ext.suffix}".lower()
        return (ext.domain or urlsplit(url).hostname or "").lower()
    except Exception:
        host = urlsplit(url).hostname or ""
        return host.lower()


def get_host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def get_path(url: str) -> str:
    return urlsplit(url).path or ""


def normalize_url(url: str, *, drop_tracking: bool = True) -> str:
    """Нормализация URL.

    Шаги:
      * нижний регистр для схемы и хоста;
      * удаление дефолтных портов;
      * удаление #fragment;
      * сортировка query-параметров;
      * единый percent-encoding;
      * аккуратное удаление повторяющихся слэшей в пути;
      * опционально — удаление маркетинговых параметров.
    """
    if not url:
        return ""
    try:
        parts = urlsplit(url.strip())
    except Exception:
        return url

    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    port = parts.port

    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None

    netloc = host
    if parts.username:
        userinfo = parts.username
        if parts.password:
            userinfo += f":{parts.password}"
        netloc = f"{userinfo}@{netloc}"
    if port:
        netloc += f":{port}"

    path = parts.path or ""
    if path:
        path = unquote(path)
        while "//" in path:
            path = path.replace("//", "/")
        path = quote(path, safe="/-._~%!$&'()*+,;=:@")
    if not path and netloc:
        path = "/"

    if parts.query:
        items = parse_qsl(parts.query, keep_blank_values=True)
        if drop_tracking:
            items = [(k, v) for k, v in items if k.lower() not in _TRACKING_PARAMS]
        items.sort(key=lambda kv: (kv[0], kv[1]))
        query = urlencode(items, doseq=True)
    else:
        query = ""

    return urlunsplit(SplitResult(scheme, netloc, path, query, ""))


def split_query_keys(url: str) -> list[str]:
    """Возвращает ключи query-параметров (для модели endpoint)."""
    parts = urlsplit(url)
    if not parts.query:
        return []
    keys = [k for k, _ in parse_qsl(parts.query, keep_blank_values=True)]
    seen, ordered = set(), []
    for k in keys:
        if k not in seen:
            seen.add(k)
            ordered.append(k)
    return ordered


def is_internal(url: str, allowed_domains: Iterable[str]) -> bool:
    """Принадлежит ли URL разрешённому домену (с учётом поддоменов)."""
    if not url or not allowed_domains:
        return False
    host = get_host(url)
    if not host:
        return False
    for d in allowed_domains:
        d = d.lower().lstrip(".")
        if host == d or host.endswith("." + d):
            return True
    return False


def has_excluded_extension(url: str, excluded: Iterable[str]) -> bool:
    """Заканчивается ли путь URL на одно из исключённых расширений."""
    path = get_path(url).lower()
    base = os.path.splitext(path)[1]
    if not base:
        return False
    return base in {e.lower() for e in excluded}


def url_to_path_and_query(url: str) -> Tuple[str, str]:
    parts = urlsplit(url)
    return parts.path or "/", parts.query or ""
