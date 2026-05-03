#!/usr/bin/env python3
"""Считает успешность определения параметров для любого scanner-отчёта.

Для нашей системы (collector JSON) учитывает query_params + body_params.
Для текстовых отчётов и universal-JSON извлекает параметры только из query string URL.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Set, Tuple
from urllib.parse import urlsplit, parse_qsl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare import expected_keys, normalize_path  # noqa: E402

JS_SKIP = {"J048", "J049"}


def load_tests() -> list:
    gt = json.loads((HERE / "ground_truth.json").read_text(encoding="utf-8"))
    out = []
    for t in gt["tests"]:
        if t["module"] == "js" and t["id"] in JS_SKIP:
            continue
        out.append(t)
    return out


def url_to_key_and_params(url: str, default_host="127.0.0.1") -> Tuple[Tuple[str, str, str], Set[str]]:
    if "://" not in url:
        url = "http://" + default_host + (url if url.startswith("/") else "/" + url)
    parts = urlsplit(url)
    host = (parts.hostname or default_host).lower()
    path = parts.path or "/"
    qp = {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
    return ("GET", host, normalize_path(path)), qp


def collect_collector(report: dict) -> Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]]:
    """ключ → (query_params, body_params) — наш формат."""
    out: Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]] = {}
    for ep in report.get("endpoints", []):
        url = ep.get("url") or ep.get("normalized_url") or ""
        method = (ep.get("method") or "GET").upper()
        parts = urlsplit(url)
        host = (parts.hostname or "127.0.0.1").lower()
        path = ep.get("path") or parts.path or "/"
        key = (method, host, normalize_path(path))
        qp = set(ep.get("query_params") or [])
        bp = set(ep.get("body_params") or [])
        # +параметры из URL
        qp |= {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
        prev_q, prev_b = out.get(key, (set(), set()))
        out[key] = (prev_q | qp, prev_b | bp)
        tpl = (ep.get("extra") or {}).get("path_template")
        if tpl:
            key2 = (method, host, normalize_path(tpl))
            pq2, pb2 = out.get(key2, (set(), set()))
            out[key2] = (pq2 | qp, pb2 | bp)
    return out


def collect_text(text: str) -> Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]]:
    """Только query из URL, body всегда пустой; method — GET."""
    out: Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or "://" not in line and not line.startswith("/"):
            continue
        try:
            key, qp = url_to_key_and_params(line)
        except Exception:
            continue
        prev_q, prev_b = out.get(key, (set(), set()))
        out[key] = (prev_q | qp, prev_b)
    return out


def collect_jsonlist(payload) -> Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]]:
    """JSON-список — берём method если есть, query из URL."""
    out: Dict[Tuple[str, str, str], Tuple[Set[str], Set[str]]] = {}
    if not isinstance(payload, list):
        return out
    for item in payload:
        if isinstance(item, str):
            url = item
            method = "GET"
        elif isinstance(item, dict):
            url = item.get("url") or item.get("URL") or ""
            method = (item.get("method") or "GET").upper()
        else:
            continue
        if not url:
            continue
        if "://" not in url:
            url = "http://127.0.0.1" + (url if url.startswith("/") else "/" + url)
        parts = urlsplit(url)
        host = (parts.hostname or "127.0.0.1").lower()
        path = parts.path or "/"
        key = (method, host, normalize_path(path))
        qp = {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
        prev_q, prev_b = out.get(key, (set(), set()))
        out[key] = (prev_q | qp, prev_b)
    return out


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--kind", default="auto")
    ap.add_argument("--label", default="tool")
    args = ap.parse_args()

    raw = args.report.read_text(encoding="utf-8", errors="replace")
    kind = args.kind
    if kind == "auto":
        try:
            payload = json.loads(raw)
            kind = "collector" if isinstance(payload, dict) and "endpoints" in payload else "json-list"
        except json.JSONDecodeError:
            kind = "text"

    if kind == "collector":
        idx = collect_collector(json.loads(raw))
    elif kind == "json-list":
        idx = collect_jsonlist(json.loads(raw))
    else:
        idx = collect_text(raw)

    tests = load_tests()
    param_tests = [t for t in tests if not t.get("negative") and (t.get("query_params") or t.get("body_params"))]
    ok = 0
    misses = []
    for t in param_tests:
        want_q = set(t.get("query_params") or [])
        want_b = set(t.get("body_params") or [])
        keys = expected_keys(t, "127.0.0.1")
        matched = False
        for k in keys:
            if k not in idx:
                continue
            have_q, have_b = idx[k]
            if want_q <= have_q and want_b <= have_b:
                matched = True
                break
        if matched:
            ok += 1
        else:
            misses.append(t["id"])
    print(f"PARAM\t{args.label}\t{ok}/{len(param_tests)}\tmissed={','.join(misses)}")


if __name__ == "__main__":
    main()
