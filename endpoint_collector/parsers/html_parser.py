"""Парсер HTML-страниц.

Извлекает ссылки, статические ресурсы, формы и inline JS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from bs4 import BeautifulSoup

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


@dataclass
class HtmlExtraction:
    """Результат разбора HTML-страницы."""

    new_urls: List[str] = field(default_factory=list)
    js_files: List[str] = field(default_factory=list)
    inline_scripts: List[str] = field(default_factory=list)
    endpoints: List[Endpoint] = field(default_factory=list)


_LINK_TAGS = (
    ("a", "href", RequestType.LINK),
    ("link", "href", RequestType.STATIC_RESOURCE),
    ("img", "src", RequestType.STATIC_RESOURCE),
    ("iframe", "src", RequestType.LINK),
    ("source", "src", RequestType.STATIC_RESOURCE),
    ("video", "src", RequestType.STATIC_RESOURCE),
    ("audio", "src", RequestType.STATIC_RESOURCE),
    ("embed", "src", RequestType.STATIC_RESOURCE),
    ("object", "data", RequestType.STATIC_RESOURCE),
)


def parse_html(
    html: str,
    *,
    base_url: str,
    depth: int,
    source: Optional[str] = None,
) -> HtmlExtraction:
    """Разобрать HTML и вернуть набор URL/endpoint/JS."""
    extraction = HtmlExtraction()
    if not html:
        return extraction

    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")

    for tag_name, attr, request_type in _LINK_TAGS:
        for tag in soup.find_all(tag_name):
            value = tag.get(attr)
            if not value or has_invalid_scheme(value):
                continue
            absolute = safe_urljoin(base_url, value.strip())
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
                    source=source or base_url,
                    source_type=SourceType.HTML,
                    request_type=request_type,
                    depth=depth,
                    confidence=Confidence.HIGH,
                    raw_value=value,
                )
            )

    for script in soup.find_all("script"):
        src = script.get("src")
        if src and not has_invalid_scheme(src):
            absolute = safe_urljoin(base_url, src.strip())
            if is_http_url(absolute):
                extraction.js_files.append(absolute)
                extraction.new_urls.append(absolute)
                extraction.endpoints.append(
                    Endpoint(
                        url=absolute,
                        normalized_url=normalize_url(absolute),
                        path=url_to_path_and_query(absolute)[0],
                        domain=get_host(absolute),
                        method="GET",
                        source=source or base_url,
                        source_type=SourceType.HTML,
                        request_type=RequestType.STATIC_RESOURCE,
                        depth=depth,
                        confidence=Confidence.HIGH,
                        raw_value=src,
                    )
                )
        else:
            text = script.string or script.get_text() or ""
            if text and text.strip():
                extraction.inline_scripts.append(text)

    for meta in soup.find_all("meta"):
        equiv = (meta.get("http-equiv") or "").strip().lower()
        if equiv != "refresh":
            continue
        content = (meta.get("content") or "").strip()
        if not content:
            continue
        target = ""
        for part in content.split(";"):
            part = part.strip()
            if part.lower().startswith("url="):
                target = part[4:].strip().strip("'\"")
                break
        if not target or has_invalid_scheme(target):
            continue
        absolute = safe_urljoin(base_url, target)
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
                source=source or base_url,
                source_type=SourceType.HTML,
                request_type=RequestType.LINK,
                depth=depth,
                confidence=Confidence.HIGH,
                raw_value=target,
                extra={"html_kind": "meta_refresh"},
            )
        )

    for form in soup.find_all("form"):
        action = (form.get("action") or "").strip()
        method = (form.get("method") or "GET").upper()
        absolute = safe_urljoin(base_url, action) if action else base_url
        if not is_http_url(absolute):
            continue

        body_params: list[str] = []
        for inp in form.find_all(["input", "textarea", "select"]):
            name = inp.get("name")
            if name and name not in body_params:
                body_params.append(name)

        path, _ = url_to_path_and_query(absolute)
        endpoint = Endpoint(
            url=absolute,
            normalized_url=normalize_url(absolute),
            path=path,
            domain=get_host(absolute),
            method=method,
            query_params=split_query_keys(absolute) if method == "GET" else [],
            body_params=body_params if method != "GET" else [],
            content_type=(form.get("enctype") or None),
            source=source or base_url,
            source_type=SourceType.HTML,
            request_type=RequestType.FORM,
            depth=depth,
            confidence=Confidence.HIGH,
            raw_value=action or None,
        )
        extraction.endpoints.append(endpoint)
        extraction.new_urls.append(absolute)

    return extraction
