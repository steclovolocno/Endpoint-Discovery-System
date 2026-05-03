"""Дедубликация и схлопывание шаблонных endpoint.

Сначала :func:`deduplicate` сливает одинаковые конечные точки (по
нормализованному URL и методу). Затем :func:`collapse_templates` группирует
родственные пути с подстановками и числовыми идентификаторами в один
endpoint с шаблоном (`/api/posts/:id/comments`), сохраняя список исходных
URL в `extra.matched_urls`.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List
from urllib.parse import urlsplit, urlunsplit

from endpoint_collector.models import Confidence, Endpoint


_CONFIDENCE_RANK = {
    Confidence.LOW.value: 0,
    Confidence.MEDIUM.value: 1,
    Confidence.HIGH.value: 2,
}


def _rank(c: str) -> int:
    return _CONFIDENCE_RANK.get(c, 0)


def _merge_lists(a: Iterable[str], b: Iterable[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for x in list(a) + list(b):
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def deduplicate(endpoints: Iterable[Endpoint]) -> List[Endpoint]:
    """Слить дубликаты, сохранив максимум информации."""
    bucket: Dict[str, Endpoint] = {}

    for ep in endpoints:
        key = ep.dedup_key()
        if key not in bucket:
            bucket[key] = ep
            continue

        existing = bucket[key]
        existing.query_params = _merge_lists(existing.query_params, ep.query_params)
        existing.body_params = _merge_lists(existing.body_params, ep.body_params)
        existing.headers = _merge_lists(existing.headers, ep.headers)

        if not existing.content_type and ep.content_type:
            existing.content_type = ep.content_type

        if _rank(ep.confidence) > _rank(existing.confidence):
            existing.confidence = ep.confidence

        if ep.depth < existing.depth:
            existing.depth = ep.depth

        existing.extra.setdefault("sources", [])
        for src_obj in (existing, ep):
            tag = f"{src_obj.source_type}:{src_obj.source}"
            if tag not in existing.extra["sources"]:
                existing.extra["sources"].append(tag)

    return list(bucket.values())


_TEMPLATE_RE = re.compile(r"\$\{[^}]*\}")
_NUMERIC_RE = re.compile(r"^\d+$")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_HEX_LONG_RE = re.compile(r"^[0-9a-f]{16,}$", re.IGNORECASE)


def _segment_to_template(segment: str) -> tuple[str, bool]:
    """Преобразовать один сегмент пути в его шаблон.

    Возвращает (template_segment, is_placeholder).
    """
    if not segment:
        return segment, False
    if _TEMPLATE_RE.search(segment):
        return ":id", True
    if _NUMERIC_RE.match(segment):
        return ":id", True
    if _UUID_RE.match(segment):
        return ":uuid", True
    if _HEX_LONG_RE.match(segment):
        return ":hash", True
    return segment, False


def _path_to_template(url: str) -> tuple[str, bool]:
    """Привести URL к шаблону. Возвращает (template_url, has_placeholder)."""
    parts = urlsplit(url)
    if not parts.path:
        return url, False
    segments = parts.path.split("/")
    new_segments: List[str] = []
    has_placeholder = False
    for seg in segments:
        new_seg, is_ph = _segment_to_template(seg)
        if is_ph:
            has_placeholder = True
        new_segments.append(new_seg)
    new_path = "/".join(new_segments)
    template_url = urlunsplit((parts.scheme, parts.netloc, new_path, parts.query, ""))
    return template_url, has_placeholder


def collapse_templates(endpoints: Iterable[Endpoint]) -> List[Endpoint]:
    """Сгруппировать endpoint c одинаковыми шаблонами путей.

    Группа собирается по ключу `(method, template_url)`.
    Если в группе ≥2 элемента или хотя бы один уже содержит плейсхолдер,
    то все они сжимаются в один endpoint с `path_template` в `extra` и
    списком исходных URL в `extra.matched_urls`.
    """
    groups: Dict[str, List[Endpoint]] = {}
    placeholder_groups: set[str] = set()

    for ep in endpoints:
        url = ep.normalized_url or ep.url
        template_url, has_ph = _path_to_template(url)
        key = f"{ep.method.upper()} {template_url}"
        groups.setdefault(key, []).append(ep)
        if has_ph:
            placeholder_groups.add(key)

    out: List[Endpoint] = []
    for key, group in groups.items():
        if len(group) == 1 and key not in placeholder_groups:
            out.append(group[0])
            continue

        primary = max(group, key=lambda e: _rank(e.confidence))
        merged = primary.model_copy(deep=True)
        for other in group:
            if other is primary:
                continue
            merged.query_params = _merge_lists(merged.query_params, other.query_params)
            merged.body_params = _merge_lists(merged.body_params, other.body_params)
            merged.headers = _merge_lists(merged.headers, other.headers)
            if not merged.content_type and other.content_type:
                merged.content_type = other.content_type
            if other.depth < merged.depth:
                merged.depth = other.depth

        template_path = _path_to_template(merged.normalized_url or merged.url)[0]
        merged.extra = dict(merged.extra) if merged.extra else {}
        merged.extra["path_template"] = urlsplit(template_path).path
        merged.extra["matched_urls"] = sorted({e.normalized_url or e.url for e in group})
        merged.extra["matched_count"] = len(group)
        out.append(merged)
    return out
