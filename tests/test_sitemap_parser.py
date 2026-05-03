"""Тесты парсера sitemap.xml и sitemapindex."""

from pathlib import Path

from endpoint_collector.parsers.sitemap_parser import parse_sitemap


FIX = Path(__file__).parent / "fixtures"


def test_parses_urlset():
    text = (FIX / "sitemap.xml").read_text(encoding="utf-8")
    result = parse_sitemap(text, base_url="https://example.com/sitemap.xml", depth=0)
    paths = {e.path for e in result.endpoints}
    assert "/about" in paths
    assert "/blog/post-1" in paths
    assert "/blog/post-2" in paths
    assert not result.nested_sitemaps


def test_parses_sitemap_index():
    text = (FIX / "sitemap_index.xml").read_text(encoding="utf-8")
    result = parse_sitemap(text, base_url="https://example.com/sitemap.xml", depth=0)
    assert "https://example.com/sitemap-1.xml" in result.nested_sitemaps
    assert "https://example.com/sitemap-2.xml" in result.nested_sitemaps
    paths = {e.path for e in result.endpoints}
    assert "/sitemap-1.xml" in paths
    assert "/sitemap-2.xml" in paths
    assert all(
        (e.extra or {}).get("sitemap_kind") == "nested_sitemap"
        for e in result.endpoints
    )


def test_handles_invalid_xml():
    result = parse_sitemap("<<<not xml", base_url="https://example.com/", depth=0)
    assert result.endpoints == []
    assert result.nested_sitemaps == []
