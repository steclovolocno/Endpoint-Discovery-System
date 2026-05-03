"""Поиск URL и относительных путей в текстовых ресурсах при помощи регулярок.

Применяется к JS, JSON, XML, CSV, TXT и любому text/* контенту.
Цель: быстро вытащить кандидатов на endpoint, которые мог пропустить AST.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Set

from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)
from endpoint_collector.utils.url_utils import (
    get_host,
    has_invalid_scheme,
    is_http_url,
    normalize_url,
    safe_urljoin,
    split_query_keys,
    url_to_path_and_query,
)


_ABSOLUTE_RE = re.compile(
    r"""(?<![A-Za-z0-9])
        (?P<url>https?://
            [A-Za-z0-9\-._~%]+
            (?::\d+)?
            (?:/[^\s'"<>`)\]}]*)?
        )
    """,
    re.VERBOSE,
)

_INTERESTING_SEGMENT = (
    r"(?:api|v\d+|admin|user|users|account|accounts|auth|login|logout|"
    r"register|signup|signin|signout|profile|settings|search|"
    r"upload|uploads|download|downloads|static|assets|media|"
    r"files?|images?|public|internal|service|services|graphql|"
    r"rest|rpc|gateway|backend|panel|dashboard|console|cms|"
    r"cabinet|admincp|wp-admin|wp-json|wp-content)"
)

_RELATIVE_QUOTED_RE = re.compile(
    r"""(?P<quote>['"`])
        (?P<path>/""" + _INTERESTING_SEGMENT + r"""
            (?:/[A-Za-z0-9\-._~%/]*)?
            (?:\?[A-Za-z0-9\-._~%=&+]*)?
        )
        (?P=quote)
    """,
    re.VERBOSE | re.IGNORECASE,
)

_RELATIVE_BARE_RE = re.compile(
    r"""(?<![A-Za-z0-9_\-./])
        (?P<path>/""" + _INTERESTING_SEGMENT + r"""
            (?:/[A-Za-z0-9\-._~%/]*)?
            (?:\?[A-Za-z0-9\-._~%=&+]*)?
        )
        (?=$|[\s'"`<>)\],}])
    """,
    re.VERBOSE | re.IGNORECASE | re.MULTILINE,
)


@dataclass
class RegexExtraction:
    new_urls: List[str] = field(default_factory=list)
    endpoints: List[Endpoint] = field(default_factory=list)


def extract_urls_via_regex(
    text: str,
    *,
    base_url: str,
    depth: int,
    source: Optional[str] = None,
    request_type: RequestType = RequestType.LINK,
) -> RegexExtraction:
    """Извлечь абсолютные и интересные относительные URL из текста."""
    extraction = RegexExtraction()
    if not text:
        return extraction

    seen: Set[str] = set()

    for match in _ABSOLUTE_RE.finditer(text):
        candidate = _trim(match.group("url"))
        if not candidate or has_invalid_scheme(candidate) or not is_http_url(candidate):
            continue
        _push(extraction, candidate, base_url=base_url, depth=depth,
              source=source, request_type=request_type, seen=seen)

    for match in _RELATIVE_QUOTED_RE.finditer(text):
        path = match.group("path")
        absolute = safe_urljoin(base_url, path)
        if not is_http_url(absolute):
            continue
        _push(extraction, absolute, base_url=base_url, depth=depth,
              source=source, request_type=request_type, seen=seen,
              raw=path, confidence=Confidence.MEDIUM)

    for match in _RELATIVE_BARE_RE.finditer(text):
        path = match.group("path")
        absolute = safe_urljoin(base_url, path)
        if not is_http_url(absolute):
            continue
        _push(extraction, absolute, base_url=base_url, depth=depth,
              source=source, request_type=request_type, seen=seen,
              raw=path, confidence=Confidence.LOW)

    return extraction


def _trim(value: str) -> str:
    return value.rstrip(".,);:'\"`")


def _push(
    extraction: RegexExtraction,
    url: str,
    *,
    base_url: str,
    depth: int,
    source: Optional[str],
    request_type: RequestType,
    seen: Set[str],
    raw: Optional[str] = None,
    confidence: Confidence = Confidence.MEDIUM,
) -> None:
    norm = normalize_url(url)
    if norm in seen:
        return
    seen.add(norm)
    extraction.new_urls.append(url)
    path, _ = url_to_path_and_query(url)
    extraction.endpoints.append(
        Endpoint(
            url=url,
            normalized_url=norm,
            path=path,
            domain=get_host(url),
            method="GET",
            query_params=split_query_keys(url),
            source=source or base_url,
            source_type=SourceType.REGEX,
            request_type=request_type,
            depth=depth,
            confidence=confidence,
            raw_value=raw or url,
        )
    )


def supports_content_type(content_type: Optional[str]) -> bool:
    """Подходит ли content-type для regex-поиска URL."""
    if not content_type:
        return False
    ct = content_type.lower()
    return (
        ct.startswith("text/")
        or ct.startswith("application/json")
        or ct.startswith("application/xml")
        or ct.startswith("application/javascript")
        or ct.startswith("application/x-javascript")
        or ct.startswith("application/csv")
        or "json" in ct
        or "javascript" in ct
        or "xml" in ct
    )


def extension_supports_regex(path: str) -> bool:
    p = path.lower()
    for ext in (".js", ".mjs", ".json", ".xml", ".csv", ".txt", ".map"):
        if p.endswith(ext):
            return True
    return False


def aggregate_keys(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    for it in items:
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out
