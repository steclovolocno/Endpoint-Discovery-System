#!/usr/bin/env python3
"""Метрики качества разбора JavaScript для таблицы «Результаты тестирования».

Для каждого инструмента считает по JS-сценариям тестового стенда:
  * soft   — найдено хотя бы по совпадению host + normalized_path (метод и параметры не обязательны);
  * strict — найдено с правильным методом и (для сценариев с параметрами) — со всеми ожидаемыми
             именами query_params и body_params в выходе инструмента.

Учитывают только JS-сценарии (module == "js"), без excluded_by_default и без negative.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Set, Tuple
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare import normalize_path  # noqa: E402

GT = HERE / "ground_truth.json"
REPORTS = HERE / "reports"


def load_js_tests() -> list:
    gt = json.loads(GT.read_text(encoding="utf-8"))
    out = []
    for t in gt["tests"]:
        if t.get("module") != "js":
            continue
        if t.get("negative") or t.get("excluded_by_default"):
            continue
        out.append(t)
    return out


def url_to_method_host_path_params(url: str, default_method: str = "GET",
                                   default_host: str = "127.0.0.1"):
    if "://" not in url:
        url = "http://" + default_host + (url if url.startswith("/") else "/" + url)
    parts = urlsplit(url)
    host = (parts.hostname or default_host).lower()
    path = parts.path or "/"
    qp = {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
    return default_method.upper(), host, normalize_path(path), qp


def collect_collector(report: dict) -> Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]]:
    """Возвращает для нашего отчёта индекс по (host, path) → (set of (method,host,path), q_params, b_params)."""
    soft_idx: Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]] = {}
    for ep in report.get("endpoints", []):
        url = ep.get("url") or ep.get("normalized_url") or ""
        method = (ep.get("method") or "GET").upper()
        parts = urlsplit(url)
        host = (parts.hostname or "127.0.0.1").lower()
        path = ep.get("path") or parts.path or "/"
        norm = normalize_path(path)
        qp = set(ep.get("query_params") or []) | {k for k, _ in parse_qsl(parts.query, keep_blank_values=True)}
        bp = set(ep.get("body_params") or [])
        key = (host, norm)
        prev = soft_idx.get(key)
        prev_methods = prev[0] if prev else set()
        prev_q = prev[1] if prev else set()
        prev_b = prev[2] if prev else set()
        prev_methods.add((method, host, norm))
        soft_idx[key] = (prev_methods, prev_q | qp, prev_b | bp)
        tpl = (ep.get("extra") or {}).get("path_template")
        if tpl:
            ntpl = normalize_path(tpl)
            key2 = (host, ntpl)
            prev = soft_idx.get(key2)
            prev_methods = prev[0] if prev else set()
            prev_q = prev[1] if prev else set()
            prev_b = prev[2] if prev else set()
            prev_methods.add((method, host, ntpl))
            soft_idx[key2] = (prev_methods, prev_q | qp, prev_b | bp)
    return soft_idx


def collect_text(text: str) -> Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]]:
    soft_idx: Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "://" not in line and not line.startswith("/"):
            continue
        try:
            method, host, norm, qp = url_to_method_host_path_params(line)
        except Exception:
            continue
        key = (host, norm)
        prev = soft_idx.get(key)
        prev_methods = prev[0] if prev else set()
        prev_q = prev[1] if prev else set()
        prev_b = prev[2] if prev else set()
        prev_methods.add((method, host, norm))
        soft_idx[key] = (prev_methods, prev_q | qp, prev_b)
    return soft_idx


def collect_json_list(payload) -> Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]]:
    soft_idx: Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]] = {}
    if not isinstance(payload, list):
        return soft_idx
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
        try:
            _, host, norm, qp = url_to_method_host_path_params(url, default_method=method)
        except Exception:
            continue
        key = (host, norm)
        prev = soft_idx.get(key)
        prev_methods = prev[0] if prev else set()
        prev_q = prev[1] if prev else set()
        prev_b = prev[2] if prev else set()
        prev_methods.add((method, host, norm))
        soft_idx[key] = (prev_methods, prev_q | qp, prev_b)
    return soft_idx


def auto_collect(path: Path):
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and "endpoints" in data:
            return collect_collector(data)
        return collect_json_list(data)
    except json.JSONDecodeError:
        return collect_text(raw)


def evaluate(label: str, idx: Dict[Tuple[str, str], Tuple[Set[Tuple[str, str, str]], Set[str], Set[str]]],
             tests: list, default_host: str = "127.0.0.1") -> Tuple[int, int, int]:
    soft = 0
    strict = 0
    total = 0
    for t in tests:
        total += 1
        method = (t.get("method") or "GET").upper()
        host = (t.get("host") or default_host).lower()
        path = t.get("path") or "/"
        norm = normalize_path(path)
        want_q = set(t.get("query_params") or [])
        want_b = set(t.get("body_params") or [])

        entry = idx.get((host, norm))
        if entry is None:
            continue
        soft += 1
        methods, have_q, have_b = entry
        method_ok = (method, host, norm) in methods
        params_ok = want_q.issubset(have_q) and want_b.issubset(have_b)
        if method_ok and params_ok:
            strict += 1
    return total, soft, strict


def main() -> None:
    tests = load_js_tests()
    files = [
        ("Разработанная система", REPORTS / "ours.json"),
        ("katana", REPORTS / "katana.txt"),
        ("OWASP ZAP", REPORTS / "zap.json"),
        ("gospider", REPORTS / "gospider.txt"),
    ]
    print(f"JS-сценариев в эталоне: {len(tests)}\n")
    print(f"{'Инструмент':<24} {'Находок':>10} {'Валидных':>10}")
    for label, p in files:
        if not p.exists():
            print(f"{label:<24} {'—':>10} {'—':>10}  (no report: {p})")
            continue
        idx = auto_collect(p)
        total, soft, strict = evaluate(label, idx, tests)
        print(f"{label:<24} {soft:>10} {strict:>10}")


if __name__ == "__main__":
    main()
