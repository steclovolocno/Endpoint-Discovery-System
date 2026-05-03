#!/usr/bin/env python3
"""Метрики строго под строку «Кол-во сценариев» 12,5,6,9,55,5,3,5 (=100).

- HTML 12: все H001–H012 (в т.ч. 2 негативных — успех, если нет ЛП по сырому виду).
- JS 55: все js-тесты из GT, кроме J049 (subsumed) и J048 (чтобы получить ровно 55).
- Остальные модули: все тесты модуля из ground_truth.json.

Сопоставление endpoint: как в compare.py (method, host, path нормализован).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List, Set, Tuple
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare import (  # noqa: E402
    expected_keys,
    extract_endpoint_keys_from_collector,
    extract_endpoint_keys_from_text,
    extract_endpoint_keys_from_universal_json,
    normalize_path,
)

MODULE_ORDER = ("html", "robots", "sitemap", "regex", "js", "redirect", "dynamic", "fuzzing")
# Явные исключения для столбца JS (ровно 55 сценариев)
JS_SKIP_IDS = frozenset({"J049", "J048"})


def load_gt() -> dict:
    return json.loads((HERE / "ground_truth.json").read_text(encoding="utf-8"))


def tests_for_table(gt: dict) -> List[dict]:
    out: List[dict] = []
    for t in gt["tests"]:
        if t["module"] == "js" and t["id"] in JS_SKIP_IDS:
            continue
        out.append(t)
    return out


def found_keys_from_report(path: Path, kind: str) -> Set[Tuple[str, str, str]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    default_host = "127.0.0.1"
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
        found = extract_endpoint_keys_from_collector(json.loads(raw), default_host)
    elif kind == "json-list":
        from compare import extract_endpoint_keys_from_universal_json

        found = extract_endpoint_keys_from_universal_json(json.loads(raw), default_host)
    else:
        found = extract_endpoint_keys_from_text(raw, default_host)
    return set(found)


def negative_html_ok(t: dict, found_raw_blob: str) -> bool:
    """Грубый контроль ЛП для H008/H009 по тексту отчёта (URL-строки)."""
    if t["id"] == "H008":
        return "javascript:" not in found_raw_blob.lower()
    if t["id"] == "H009":
        return "mailto:" not in found_raw_blob.lower()
    return True


def score_module(tests: List[dict], mod: str, found: Set[Tuple[str, str, str]], raw_blob: str) -> Tuple[int, int]:
    subs = [t for t in tests if t["module"] == mod]
    ok = 0
    for t in subs:
        if t.get("negative"):
            if mod == "html" and negative_html_ok(t, raw_blob):
                ok += 1
            continue
        keys = expected_keys(t, "127.0.0.1")
        if keys & found:
            ok += 1
    return ok, len(subs)


def expected_keys_all_positive(gt_subset_tests: List[dict]) -> Set[Tuple[str, str, str]]:
    s: Set[Tuple[str, str, str]] = set()
    for t in gt_subset_tests:
        if t.get("negative"):
            continue
        s.update(expected_keys(t, "127.0.0.1"))
    return s


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--kind", default="auto")
    ap.add_argument("--label", default="tool")
    args = ap.parse_args()

    gt = load_gt()
    tests = tests_for_table(gt)
    raw_blob = args.report.read_text(encoding="utf-8", errors="replace")
    found = found_keys_from_report(args.report, args.kind)

    counts = []
    tot_ok = tot_n = 0
    for mod in MODULE_ORDER:
        o, n = score_module(tests, mod, found, raw_blob)
        counts.append(f"{o}/{n}")
        tot_ok += o
        tot_n += n

    exp = expected_keys_all_positive(tests)
    fp = len(found - exp)

    print("TAB100\t" + args.label + "\t" + "\t".join(counts))
    print(f"RECALL100\t{tot_ok}/{tot_n}")
    print(f"FALSE_POS\t{fp}")

    # параметры: только collector JSON
    if args.kind == "collector" or (args.kind == "auto" and args.report.suffix == ".json"):
        try:
            rep = json.loads(raw_blob)
            eps = rep.get("endpoints", [])
            param_tests = [
                t
                for t in tests
                if not t.get("negative") and (t.get("query_params") or t.get("body_params"))
            ]
            okp = 0
            for t in param_tests:
                want_q = set(t.get("query_params") or [])
                want_b = set(t.get("body_params") or [])
                ek = expected_keys(t, "127.0.0.1")
                matched = False
                for ep in eps:
                    url = ep.get("url") or ep.get("normalized_url") or ""
                    method = (ep.get("method") or "GET").upper()
                    parts = urlsplit(url)
                    host = (parts.hostname or "127.0.0.1").lower()
                    path = ep.get("path") or parts.path or "/"
                    k = (method, host, normalize_path(path))
                    if k not in ek:
                        tpl = (ep.get("extra") or {}).get("path_template")
                        if tpl:
                            k2 = (method, host, normalize_path(tpl))
                            if k2 not in ek:
                                continue
                        else:
                            continue
                    qp = set(ep.get("query_params") or [])
                    bp = set(ep.get("body_params") or [])
                    if want_q <= qp and want_b <= bp:
                        matched = True
                        break
                if matched:
                    okp += 1
            print(f"PARAM\t{okp}/{len(param_tests)}")
        except Exception as exc:
            print(f"PARAM\terr {exc}")


if __name__ == "__main__":
    main()
