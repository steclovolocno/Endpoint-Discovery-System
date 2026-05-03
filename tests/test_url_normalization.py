"""Тесты нормализации URL."""

from endpoint_collector.utils.url_utils import (
    has_excluded_extension,
    has_invalid_scheme,
    is_http_url,
    is_internal,
    normalize_url,
    safe_urljoin,
    split_query_keys,
)


def test_normalize_basic():
    assert normalize_url("HTTP://Example.COM:80/Foo/../Bar/?b=2&a=1#frag") == \
        "http://example.com/Foo/../Bar/?a=1&b=2"


def test_normalize_default_https_port():
    assert normalize_url("https://example.com:443/path") == "https://example.com/path"


def test_normalize_drops_tracking():
    out = normalize_url("https://example.com/?utm_source=x&id=1")
    assert "utm_source" not in out
    assert "id=1" in out


def test_normalize_collapses_double_slashes():
    assert normalize_url("https://example.com//a//b/") == "https://example.com/a/b/"


def test_normalize_empty_path_gets_root():
    assert normalize_url("https://example.com").endswith("/")


def test_invalid_scheme_detection():
    assert has_invalid_scheme("javascript:void(0)")
    assert has_invalid_scheme("mailto:a@b")
    assert not has_invalid_scheme("https://x.test/")


def test_safe_urljoin():
    assert safe_urljoin("https://x.test/path/", "../api") == "https://x.test/api"
    assert safe_urljoin(None, "/x") == "/x"
    assert safe_urljoin("https://x.test/", None) == "https://x.test/"


def test_is_internal():
    allowed = ["example.com"]
    assert is_internal("https://example.com/foo", allowed)
    assert is_internal("https://api.example.com/foo", allowed)
    assert not is_internal("https://attacker.test/", allowed)


def test_split_query_keys_dedup():
    keys = split_query_keys("https://x.test/?a=1&b=2&a=3")
    assert keys == ["a", "b"]


def test_excluded_extension():
    assert has_excluded_extension("https://x.test/foo.png", [".png"])
    assert not has_excluded_extension("https://x.test/foo", [".png"])


def test_is_http_url():
    assert is_http_url("https://x.test/")
    assert not is_http_url("ftp://x.test/")
    assert not is_http_url("javascript:void(0)")
