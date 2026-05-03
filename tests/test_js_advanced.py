"""Расширенные тесты JS-анализатора:

- scope-aware constants (функции, стрелки),
- ROUTES.user / ROUTES['user'] / ROUTES[unknown],
- axios.create / ky.create / got.extend с baseURL/prefixUrl,
- new URL(path, base), new Request, String#replace,
- new WebSocket / new EventSource,
- ConditionalExpression / LogicalExpression в URL.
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


def test_routes_object_member_access():
    code = (FIX / "sample_routes_object.js").read_text()
    result = _run(code)
    assert result.error is None
    paths = {e.path for e in result.endpoints}

    assert "/api/user" in paths
    assert "/api/auth/login" in paths
    assert "/api/v1/items" in paths

    assert "/api/auth/logout" in paths


def test_axios_instance_with_base_url():
    code = (FIX / "sample_axios_instance.js").read_text()
    result = _run(code)
    assert result.error is None

    triples = {(e.path, e.method, e.request_type) for e in result.endpoints}

    assert ("/api/v3/users", "GET", "axios_instance") in triples
    assert ("/api/v3/users", "POST", "axios_instance") in triples
    assert ("/api/v3/users/42", "DELETE", "axios_instance") in triples

    post = next(e for e in result.endpoints
                if e.path == "/api/v3/users" and e.method == "POST")
    assert "X-Token" in post.headers
    assert "X-Trace" in post.headers
    assert "name" in post.body_params

    assert any(
        e.url.startswith("https://ext.example.test/svc") and e.path.endswith("/items")
        for e in result.endpoints
    )

    assert any(
        e.url.startswith("https://api.example.test/v1") and e.path.endswith("/users")
        and e.method == "GET" and e.request_type == "ky"
        for e in result.endpoints
    )

    got_put = [e for e in result.endpoints
               if e.method == "PUT" and e.request_type == "got"]
    assert any(e.path == "/svc/records/1" for e in got_put)
    assert "x" in got_put[0].body_params


def test_new_url_request_replace():
    code = (FIX / "sample_url_constructor.js").read_text()
    result = _run(code)
    assert result.error is None

    paths = {e.path for e in result.endpoints}
    assert "/api/users" in paths
    assert "/api/orders" in paths

    delete_calls = [e for e in result.endpoints if e.method == "DELETE"]
    assert any(e.path == "/api/items/42" for e in delete_calls)

    assert any(e.path == "/api/users/42/comments" for e in result.endpoints)


def test_websocket_eventsource():
    code = (FIX / "sample_websocket.js").read_text()
    result = _run(code)
    assert result.error is None

    by_type = {(e.url, e.request_type) for e in result.endpoints}
    assert ("wss://realtime.example.test/socket", "websocket") in by_type
    assert ("wss://chat.example.test/v1/stream", "websocket") in by_type
    assert ("https://example.com/api/events/stream", "eventsource") in by_type
    assert any(
        e.url.startswith("wss://eu.example.test/") and e.request_type == "websocket"
        for e in result.endpoints
    )


def test_conditional_and_logical_emit_both_branches():
    code = (FIX / "sample_conditional.js").read_text()
    result = _run(code)
    assert result.error is None
    paths = {e.path for e in result.endpoints}

    assert "/api/v2/items" in paths
    assert "/api/v1/items" in paths

    assert "/api/featureA" in paths
    assert "/api/featureB" in paths

    assert "/api/prod" in paths or "/api/staging" in paths


def test_scope_constants_inside_functions_and_arrows():
    code = (FIX / "sample_scopes.js").read_text()
    result = _run(code)
    assert result.error is None
    paths = {e.path for e in result.endpoints}

    assert "/api/users" in paths
    assert "/api/orders" in paths
    assert any("/api/posts/" in p and p.endswith("/comments") for p in paths)


def test_existing_fetch_template_with_numeric_var_still_works():
    code = (FIX / "sample_fetch.js").read_text()
    result = _run(code)
    paths = {e.path for e in result.endpoints}
    assert "/api/posts/42/comments" in paths


def test_stress_full_combination():
    """ENV-объект + ROUTES (вложенный) + axios.create + ConditionalExpression в const
    + URLSearchParams.toString() + String() + per-call headers/body."""
    code = (FIX / "sample_stress.js").read_text()
    result = _run(code)
    assert result.error is None

    by_path = {e.path: e for e in result.endpoints}

    expected_admin = "/api/v2/admin/audit/42/details"
    expected_users = "/api/v2/users/42/details"
    assert expected_admin in by_path, f"missing {expected_admin}, got {list(by_path)}"
    assert expected_users in by_path, f"missing {expected_users}, got {list(by_path)}"

    for path in (expected_admin, expected_users):
        ep = by_path[path]
        assert ep.method == "POST"
        assert ep.request_type == "axios_instance"
        assert ep.confidence == "high"
        assert ep.url.startswith("https://example.com")
        assert "include=roles" in ep.url
        assert "active=true" in ep.url
        assert "page=1" in ep.url
        assert set(ep.query_params) == {"include", "active", "page"}, ep.query_params
        assert set(ep.body_params) == {"user_id", "action", "meta"}, ep.body_params
        for h in ("Authorization", "X-Client", "Content-Type", "X-Request-ID"):
            assert h in ep.headers, f"missing header {h} in {ep.headers}"


def test_block_scope_shadowing():
    """Block-scope: shadowing в if/else/catch и hoisting var в function-scope."""
    code = (FIX / "sample_block_scope.js").read_text()
    result = _run(code)
    assert result.error is None

    paths = {e.path for e in result.endpoints}

    assert "/api/inner-url1" in paths
    assert "/api/outer-url1" in paths

    assert "/api/inner-url2-else" in paths

    assert "/api/target" in paths
    assert "/api/recovery" in paths

    assert "/api/var-hoisted" in paths

    assert "/api/shadowed-param" in paths

    assert "/api/home" in paths
    assert "/api/admin-shadow" in paths
    assert "/api/admin-outer" in paths
