"""Тесты regex-поиска URL."""

from pathlib import Path

from endpoint_collector.parsers.regex_extractor import (
    extension_supports_regex,
    extract_urls_via_regex,
    supports_content_type,
)


FIX = Path(__file__).parent / "fixtures"


def test_finds_absolute_and_relative_urls_in_json():
    text = (FIX / "sample.json").read_text(encoding="utf-8")
    result = extract_urls_via_regex(text, base_url="https://example.com/", depth=0)
    paths = {e.path for e in result.endpoints}
    assert "/api/orders" in paths
    assert "/api/items" in paths
    assert "/api/v1/next" in paths
    assert "/api/details/info" in paths


def test_finds_urls_in_text_file():
    text = (FIX / "sample.txt").read_text(encoding="utf-8")
    result = extract_urls_via_regex(text, base_url="https://example.com/", depth=0)
    paths = {e.path for e in result.endpoints}
    assert "/api/v1/health" in paths
    assert "/admin/login" in paths
    assert "/upload/file" in paths
    assert "/api/notes/list" in paths


def test_supports_content_type():
    assert supports_content_type("application/json")
    assert supports_content_type("text/plain")
    assert supports_content_type("application/javascript")
    assert not supports_content_type("image/png")


def test_extension_supports_regex():
    assert extension_supports_regex("/path/file.js")
    assert extension_supports_regex("/path/file.json")
    assert not extension_supports_regex("/path/image.png")
