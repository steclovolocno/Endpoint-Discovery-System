"""Тесты дедубликации endpoint."""

from endpoint_collector.analysis.deduplicator import collapse_templates, deduplicate
from endpoint_collector.models import (
    Confidence,
    Endpoint,
    RequestType,
    SourceType,
)


def _make(url: str, method: str = "GET", **kwargs) -> Endpoint:
    return Endpoint(
        url=url,
        normalized_url=url,
        method=method,
        source_type=kwargs.pop("source_type", SourceType.HTML),
        request_type=kwargs.pop("request_type", RequestType.LINK),
        confidence=kwargs.pop("confidence", Confidence.MEDIUM),
        **kwargs,
    )


def test_dedup_merges_same_url_method():
    a = _make("https://x.test/api/foo", body_params=["a"], confidence=Confidence.LOW)
    b = _make("https://x.test/api/foo", body_params=["b"], confidence=Confidence.HIGH,
              headers=["Authorization"])
    out = deduplicate([a, b])
    assert len(out) == 1
    merged = out[0]
    assert set(merged.body_params) == {"a", "b"}
    assert "Authorization" in merged.headers
    assert merged.confidence == Confidence.HIGH.value


def test_dedup_keeps_different_methods():
    a = _make("https://x.test/api/foo", method="GET")
    b = _make("https://x.test/api/foo", method="POST")
    out = deduplicate([a, b])
    assert len(out) == 2


def test_dedup_picks_min_depth():
    a = _make("https://x.test/api/foo", depth=3)
    b = _make("https://x.test/api/foo", depth=1)
    out = deduplicate([a, b])
    assert out[0].depth == 1


def test_collapse_numeric_id_segments():
    a = _make("https://x.test/api/posts/1/comments")
    b = _make("https://x.test/api/posts/2/comments")
    c = _make("https://x.test/api/posts/777/comments")
    out = collapse_templates([a, b, c])
    assert len(out) == 1
    assert out[0].extra["path_template"] == "/api/posts/:id/comments"
    assert out[0].extra["matched_count"] == 3


def test_collapse_template_placeholder_with_concrete():
    a = _make("https://x.test/api/users/${id}")
    b = _make("https://x.test/api/users/42")
    out = collapse_templates([a, b])
    assert len(out) == 1
    assert out[0].extra["path_template"] == "/api/users/:id"
    assert out[0].extra["matched_count"] == 2


def test_collapse_does_not_merge_unrelated_paths():
    a = _make("https://x.test/api/users/1")
    b = _make("https://x.test/api/orders/1")
    out = collapse_templates([a, b])
    assert len(out) == 2


def test_collapse_keeps_single_concrete_path_unchanged():
    a = _make("https://x.test/api/users")
    out = collapse_templates([a])
    assert len(out) == 1
    assert "path_template" not in out[0].extra


def test_collapse_handles_uuid_segments():
    a = _make("https://x.test/api/u/550e8400-e29b-41d4-a716-446655440000")
    b = _make("https://x.test/api/u/6ba7b810-9dad-11d1-80b4-00c04fd430c8")
    out = collapse_templates([a, b])
    assert len(out) == 1
    assert out[0].extra["path_template"] == "/api/u/:uuid"
