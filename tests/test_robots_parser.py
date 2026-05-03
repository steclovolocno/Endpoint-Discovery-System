"""Тесты парсера robots.txt."""

from pathlib import Path

from endpoint_collector.parsers.robots_parser import parse_robots


FIX = Path(__file__).parent / "fixtures"


def test_parses_allow_disallow_sitemap():
    text = (FIX / "robots.txt").read_text(encoding="utf-8")
    result = parse_robots(text, base_url="https://example.com/", depth=0)

    paths = {e.path for e in result.endpoints}
    assert "/public/" in paths
    assert "/admin/" in paths
    assert "/api/v1/health" in paths
    assert "/private/" in paths

    assert "https://example.com/sitemap.xml" in result.sitemaps
    assert "https://example.com/sitemap-news.xml" in result.sitemaps


def test_robots_directive_in_extra():
    text = "Allow: /a\nDisallow: /b\n"
    result = parse_robots(text, base_url="https://example.com/", depth=0)
    by_path = {e.path: e for e in result.endpoints}
    assert by_path["/a"].extra["robots_directive"] == "allow"
    assert by_path["/b"].extra["robots_directive"] == "disallow"


def test_robots_handles_comments_and_blank():
    text = "# comment\n\nUser-agent: *\nAllow: /x\n"
    result = parse_robots(text, base_url="https://example.com/", depth=0)
    assert any(e.path == "/x" for e in result.endpoints)
