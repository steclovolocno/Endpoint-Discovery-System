"""Парсер sitemap.xml и sitemapindex.

Поддерживает обычные карты сайта и индексы. На вход — XML, на выход —
плоский список URL. Глубина обхода вложенных sitemap ограничивается параметром.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List
from xml.etree import ElementTree as ET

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
    split_query_keys,
    url_to_path_and_query,
)


@dataclass
class SitemapExtraction:
    new_urls: List[str] = field(default_factory=list)
    nested_sitemaps: List[str] = field(default_factory=list)
    endpoints: List[Endpoint] = field(default_factory=list)


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_sitemap(xml_text: str, *, base_url: str, depth: int) -> SitemapExtraction:
    """Распарсить sitemap.xml или sitemapindex."""
    extraction = SitemapExtraction()
    if not xml_text or not xml_text.strip():
        return extraction
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return extraction

    root_tag = _strip_ns(root.tag)

    if root_tag == "sitemapindex":
        for sm in root:
            if _strip_ns(sm.tag) != "sitemap":
                continue
            for child in sm:
                if _strip_ns(child.tag) == "loc" and child.text:
                    url = child.text.strip()
                    if is_http_url(url):
                        extraction.nested_sitemaps.append(url)
                        extraction.new_urls.append(url)
                        path, _ = url_to_path_and_query(url)
                        extraction.endpoints.append(
                            Endpoint(
                                url=url,
                                normalized_url=normalize_url(url),
                                path=path,
                                domain=get_host(url),
                                method="GET",
                                query_params=split_query_keys(url),
                                source=base_url,
                                source_type=SourceType.SITEMAP,
                                request_type=RequestType.LINK,
                                depth=depth,
                                confidence=Confidence.HIGH,
                                raw_value=url,
                                extra={"sitemap_kind": "nested_sitemap"},
                            )
                        )
        return extraction

    if root_tag == "urlset":
        for url_node in root:
            if _strip_ns(url_node.tag) != "url":
                continue
            for child in url_node:
                if _strip_ns(child.tag) == "loc" and child.text:
                    url = child.text.strip()
                    if not is_http_url(url):
                        continue
                    extraction.new_urls.append(url)
                    path, _ = url_to_path_and_query(url)
                    extraction.endpoints.append(
                        Endpoint(
                            url=url,
                            normalized_url=normalize_url(url),
                            path=path,
                            domain=get_host(url),
                            method="GET",
                            query_params=split_query_keys(url),
                            source=base_url,
                            source_type=SourceType.SITEMAP,
                            request_type=RequestType.LINK,
                            depth=depth,
                            confidence=Confidence.HIGH,
                            raw_value=url,
                        )
                    )
    return extraction
