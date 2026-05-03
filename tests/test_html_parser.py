"""Тесты HTML-парсера."""

from pathlib import Path

from endpoint_collector.models import RequestType, SourceType
from endpoint_collector.parsers.html_parser import parse_html


FIX = Path(__file__).parent / "fixtures"


def _load() -> str:
    return (FIX / "sample.html").read_text(encoding="utf-8")


def test_extracts_links_and_static_resources():
    result = parse_html(_load(), base_url="https://example.com/", depth=0)
    paths = {e.path for e in result.endpoints}
    assert "/about" in paths
    assert "/embed/widget" in paths
    assert "/img/logo.png" in paths
    assert "/static/main.css" in paths
    assert "/static/main.js" in paths


def test_extracts_form_with_inputs():
    result = parse_html(_load(), base_url="https://example.com/", depth=0)
    forms = [e for e in result.endpoints if e.request_type == RequestType.FORM.value]
    by_path = {e.path: e for e in forms}
    assert "/api/login" in by_path
    login = by_path["/api/login"]
    assert login.method == "POST"
    assert "username" in login.body_params
    assert "password" in login.body_params

    assert "/search" in by_path
    search = by_path["/search"]
    assert search.method == "GET"


def test_collects_inline_and_external_js():
    result = parse_html(_load(), base_url="https://example.com/", depth=0)
    assert any("/static/main.js" in url for url in result.js_files)
    assert result.inline_scripts
    assert "/api/from-inline" in result.inline_scripts[0]


def test_skips_invalid_schemes():
    result = parse_html(_load(), base_url="https://example.com/", depth=0)
    for ep in result.endpoints:
        assert not ep.url.startswith("javascript:")
        assert not ep.url.startswith("mailto:")


def test_html_source_type_is_html():
    result = parse_html(_load(), base_url="https://example.com/", depth=0)
    for ep in result.endpoints:
        assert ep.source_type == SourceType.HTML.value
