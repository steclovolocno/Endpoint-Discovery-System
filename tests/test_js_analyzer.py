"""Тесты JS-анализатора (Node.js Acorn).

Если Node.js или зависимости js_analyzer не установлены — тесты пропускаются.
"""

import asyncio
import shutil
from pathlib import Path

import pytest

from endpoint_collector.analysis.js_analyzer import JsAnalyzer


FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]


def _ensure_runtime() -> bool:
    if shutil.which("node") is None:
        return False
    return (ROOT / "js_analyzer" / "node_modules" / "acorn").exists()


pytestmark = pytest.mark.skipif(
    not _ensure_runtime(),
    reason="требуется Node.js и установленные зависимости js_analyzer (npm install)",
)


def _run(code: str, source: str = "test.js"):
    analyzer = JsAnalyzer()
    return asyncio.get_event_loop().run_until_complete(
        analyzer.analyze(code, source=source, depth=0, base_url="https://example.com/")
    )


def test_fetch_calls():
    code = (FIX / "sample_fetch.js").read_text()
    result = _run(code)
    assert result.error is None
    paths = {e.path for e in result.endpoints}
    assert "/api/users" in paths
    assert "/api/v1/orders" in paths
    assert "/api/profile" in paths
    assert "/api/posts/42/comments" in paths

    profile = next(e for e in result.endpoints if e.path == "/api/profile")
    assert profile.method == "POST"
    assert "Content-Type" in profile.headers
    assert "name" in profile.body_params


def test_xhr_calls():
    code = (FIX / "sample_xhr.js").read_text()
    result = _run(code)
    paths = {(e.path, e.method) for e in result.endpoints}
    assert ("/api/legacy/data", "GET") in paths
    assert ("/api/legacy/save", "POST") in paths


def test_axios_calls():
    code = (FIX / "sample_axios.js").read_text()
    result = _run(code)
    by_path = {e.path: e for e in result.endpoints}
    assert "/api/items" in by_path
    items_get = next(e for e in result.endpoints if e.path == "/api/items" and e.method == "GET")
    assert "page" in items_get.query_params
    assert "limit" in items_get.query_params

    items_post = next(e for e in result.endpoints if e.path == "/api/items" and e.method == "POST")
    assert "name" in items_post.body_params
    assert "X-Token" in items_post.headers

    cfg = by_path.get("/api/config")
    assert cfg is not None
    assert cfg.method == "PUT"
    assert "enabled" in cfg.body_params

    assert any(e.path == "/api/items/42" and e.method == "DELETE" for e in result.endpoints)


def test_jquery_and_angular_calls():
    code = (FIX / "sample_jquery.js").read_text()
    result = _run(code)
    triples = {(e.path, e.method, e.request_type) for e in result.endpoints}
    assert ("/api/jq/ajax", "POST", "jquery_ajax") in triples
    assert ("/api/jq/get", "GET", "jquery_ajax") in triples
    assert ("/api/jq/post", "POST", "jquery_ajax") in triples
    assert ("/api/jq/json", "GET", "jquery_ajax") in triples
    assert ("/api/ng/list", "GET", "angular_http") in triples
    assert ("/api/ng/save", "POST", "angular_http") in triples


def test_concatenation_and_template_literals():
    code = (FIX / "sample_concat.js").read_text()
    result = _run(code)
    paths = {e.path for e in result.endpoints}
    assert "/api/v2/users/list" in paths
    assert "/api/orders/u1" in " ".join(paths) or "/api/v2/orders/u1" in paths
