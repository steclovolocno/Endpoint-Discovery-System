#!/usr/bin/env python3
"""Сверка отчёта сканера с ground_truth.json.

Поддерживает форматы отчёта:
  * endpoint-collector (наш):    JSON с ключом "endpoints", у каждого есть "url"/"method"
  * LinkFinder / xnLinkFinder:   text-файл, по одной ссылке на строку
  * gospider / hakrawler:        text-файл, ищем подстроки URL
  * universal:                   простой JSON-список строк или объектов с "url"

Считает:
  recall      = found / total_expected_endpoints
  precision   = matched / total_returned   (только для отчётов с известным набором endpoint)
  по модулям  = recall в разрезе html / robots / sitemap / regex / js / redirect / fuzzing / dynamic
  missed      = список не найденных тестов с их id и сложностью.

Использование:
    python3 compare.py path/to/report.json
    python3 compare.py path/to/links.txt --kind text
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, List, Optional, Set
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
GROUND_TRUTH = HERE / "ground_truth.json"


_NUM_RE = re.compile(r"^\d+$")
_TPL_RE = re.compile(r"\$\{[^}]*\}|:[A-Za-z_]+")


def normalize_path(path: str) -> str:
    """Привести путь к шаблону: \\d+ → :id, ${...} → :id, :foo → :id."""
    if not path:
        return path
    out: List[str] = []
    for seg in path.split("/"):
        if not seg:
            out.append(seg)
            continue
        if _NUM_RE.match(seg):
            out.append(":id")
        elif _TPL_RE.search(seg):
            out.append(":id")
        else:
            out.append(seg)
    return "/".join(out)


def normalize_url_for_match(url: str) -> tuple[str, Optional[str]]:
    """Возвращает (host_or_None, normalized_path)."""
    if not url:
        return None, ""
    parts = urlsplit(url)
    host = parts.hostname
    return (host, normalize_path(parts.path or "/"))


def expected_keys(test: dict, default_host: str) -> Set[tuple[str, str, str]]:
    """Какие (method, host, normalized_path) считать совпадением для теста."""
    if test.get("negative"):
        return set()
    method = (test.get("method") or "GET").upper()
    host = (test.get("host") or default_host).lower()
    path = test.get("path") or "/"
    norm = normalize_path(path)
    return {(method, host, norm)}


def extract_endpoint_keys_from_collector(report: dict, default_host: str) -> List[tuple[str, str, str]]:
    out: List[tuple[str, str, str]] = []
    for ep in report.get("endpoints", []):
        url = ep.get("url") or ep.get("normalized_url") or ""
        method = (ep.get("method") or "GET").upper()
        parts = urlsplit(url)
        host = (parts.hostname or default_host or "").lower()
        path = ep.get("path") or parts.path or "/"
        out.append((method, host, normalize_path(path)))
        tpl = (ep.get("extra") or {}).get("path_template")
        if tpl:
            out.append((method, host, normalize_path(tpl)))
    return out


def extract_endpoint_keys_from_text(text: str, default_host: str) -> List[tuple[str, str, str]]:
    out: List[tuple[str, str, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = urlsplit(line) if "://" in line else urlsplit("http://" + default_host + (line if line.startswith("/") else "/" + line))
        host = (parts.hostname or default_host or "").lower()
        path = parts.path or "/"
        out.append(("GET", host, normalize_path(path)))
    return out


def extract_endpoint_keys_from_universal_json(payload, default_host: str) -> List[tuple[str, str, str]]:
    out: List[tuple[str, str, str]] = []
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, str):
                parts = urlsplit(item) if "://" in item else urlsplit("http://" + default_host + item)
                out.append(("GET", (parts.hostname or default_host).lower(), normalize_path(parts.path)))
            elif isinstance(item, dict):
                url = item.get("url") or item.get("URL") or ""
                method = (item.get("method") or "GET").upper()
                parts = urlsplit(url) if "://" in url else urlsplit("http://" + default_host + url)
                out.append((method, (parts.hostname or default_host).lower(), normalize_path(parts.path)))
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path, help="Путь к отчёту сканера")
    parser.add_argument("--kind", choices=("auto", "collector", "text", "json-list"), default="auto")
    parser.add_argument("--ground-truth", type=Path, default=GROUND_TRUTH)
    parser.add_argument("--default-host", default="127.0.0.1",
                        help="Хост по умолчанию для путей без явного хоста")
    parser.add_argument("--show-missed", action="store_true", default=True)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if not args.report.exists():
        print(f"report not found: {args.report}", file=sys.stderr)
        return 2
    if not args.ground_truth.exists():
        print(f"ground truth not found: {args.ground_truth}", file=sys.stderr)
        return 2

    gt = json.loads(args.ground_truth.read_text(encoding="utf-8"))
    tests = gt["tests"]
    default_host = args.default_host

    raw = args.report.read_text(encoding="utf-8")
    kind = args.kind
    if kind == "auto":
        try:
            payload = json.loads(raw)
            if isinstance(payload, dict) and "endpoints" in payload:
                kind = "collector"
            else:
                kind = "json-list"
        except json.JSONDecodeError:
            kind = "text"

    if kind == "collector":
        payload = json.loads(raw)
        found_keys = extract_endpoint_keys_from_collector(payload, default_host)
    elif kind == "json-list":
        payload = json.loads(raw)
        found_keys = extract_endpoint_keys_from_universal_json(payload, default_host)
    else:
        found_keys = extract_endpoint_keys_from_text(raw, default_host)

    found_set = set(found_keys)

    matched_tests: List[dict] = []
    missed_tests: List[dict] = []
    by_module_total: Counter = Counter()
    by_module_found: Counter = Counter()
    aux_total: Counter = Counter()
    aux_found: Counter = Counter()
    aux_missed: List[dict] = []

    def is_aux(t: dict) -> bool:
        return bool(t.get("excluded_by_default") or t.get("subsumed_by"))

    for test in tests:
        module = test.get("module", "?")
        if test.get("negative"):
            continue
        keys = expected_keys(test, default_host)
        ok = bool(keys & found_set)
        if is_aux(test):
            aux_total[module] += 1
            if ok:
                aux_found[module] += 1
            else:
                aux_missed.append(test)
            continue
        by_module_total[module] += 1
        if ok:
            by_module_found[module] += 1
            matched_tests.append(test)
        else:
            missed_tests.append(test)

    expected_set: Set[tuple[str, str, str]] = set()
    for test in tests:
        if test.get("negative"):
            continue
        expected_set.update(expected_keys(test, default_host))

    total_expected = sum(by_module_total.values())
    total_matched = sum(by_module_found.values())

    recall = total_matched / total_expected if total_expected else 0.0
    precision = (
        len([k for k in found_set if k in expected_set]) / len(found_set)
        if found_set else 0.0
    )

    print("=" * 64)
    print(f"Report:      {args.report}")
    print(f"Format:      {kind}")
    print(f"Tests:       {total_expected} expected, {total_matched} found")
    print(f"Recall:      {recall:.1%}   ({total_matched}/{total_expected})")
    print(f"Precision:   {precision:.1%}   (matched ÷ всего endpoint в отчёте)")
    print()
    print("По модулям:")
    width = max(len(m) for m in by_module_total) if by_module_total else 8
    for module in ("html", "robots", "sitemap", "regex", "js", "redirect", "fuzzing", "dynamic"):
        if module not in by_module_total:
            continue
        total = by_module_total[module]
        found = by_module_found[module]
        pct = found / total if total else 0.0
        bar = "█" * int(pct * 20) + "░" * (20 - int(pct * 20))
        print(f"  {module:<{width}}  {bar}  {found:>3}/{total:<3}  {pct:>5.1%}")
    print()

    if aux_total:
        aux_total_sum = sum(aux_total.values())
        aux_found_sum = sum(aux_found.values())
        print(f"Auxiliary (excluded-by-default / subsumed): {aux_found_sum}/{aux_total_sum}")
        for module, total in aux_total.items():
            print(f"  {module:<10}  {aux_found[module]}/{total}")
        print()

    if args.show_missed and missed_tests and not args.quiet:
        print(f"Не найдены ({len(missed_tests)}):")
        per_module: dict = defaultdict(list)
        for t in missed_tests:
            per_module[t["module"]].append(t)
        for module, items in per_module.items():
            print(f"  [{module}]")
            for t in items:
                tid = t.get("id", "?")
                method = t.get("method", "GET")
                host = t.get("host", "")
                path = t.get("path", "")
                host_str = f"@{host}" if host else ""
                print(f"    {tid:<8}  {method:<6}  {path}{host_str}")
        print()

    return 0 if recall == 1.0 else 1


if __name__ == "__main__":
    sys.exit(main())
