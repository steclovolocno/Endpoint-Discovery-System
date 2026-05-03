#!/usr/bin/env python3
"""Метрики бенча: сверка списка URL/отчёта с ground_truth.json.

Для таблицы «по модулям»: найдено позитивных сценариев / всего позитивных в модуле.
Для параметров: доля тестов с query_params/body_params, где имена покрыты отчётом (наш JSON).
Ложные срабатывания: уникальные (method,host,path) не из ground truth (позитивные ключи).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare import (  # noqa: E402
    GROUND_TRUTH,
    expected_keys,
    extract_endpoint_keys_from_collector,
    extract_endpoint_keys_from_text,
    extract_endpoint_keys_from_universal_json,
    normalize_path,
)

def _gt_positive_tests(gt: dict) -> List[dict]:
    return [t for t in gt["tests"] if not t.get("negative")]


def _is_aux(t: dict) -> bool:
    return bool(t.get("excluded_by_default") or t.get("subsumed_by"))


def module_coverage(
    found_keys: Set[Tuple[str, str, str]],
    gt: dict,
    *,
    count_aux: bool = False,
) -> Tuple[Dict[str, Tuple[int, int]], int, int]:
    """По модулям: (найдено, всего) для позитивных тестов."""
    by_mod: Dict[str, Tuple[int, int]] = {}
    total_f = 0
    total_t = 0
    for t in _gt_positive_tests(gt):
        if _is_aux(t) and not count_aux:
            continue
        m = t["module"]
        keys = expected_keys(t, "127.0.0.1")
        ok = bool(keys & found_keys)
        if m not in by_mod:
            by_mod[m] = (0, 0)
        f, n = by_mod[m]
        by_mod[m] = (f + (1 if ok else 0), n + 1)
        total_f += 1 if ok else 0
        total_t += 1
    return by_mod, total_f, total_t


def expected_positive_keys(gt: dict, *, include_aux: bool) -> Set[Tuple[str, str, str]]:
    s: Set[Tuple[str, str, str]] = set()
    for t in _gt_positive_tests(gt):
        if not include_aux and _is_aux(t):
            continue
        s.update(expected_keys(t, "127.0.0.1"))
    return s


def false_positive_count(
    found_keys: Set[Tuple[str, str, str]], expected: Set[Tuple[str, str, str]]
) -> int:
    return len(found_keys - expected)


def param_detection_rate(report: dict, gt: dict) -> Tuple[int, int, float]:
    """Сколько тестов с явными query/body params имеют полное имя-покрытие в каком-либо endpoint."""
    tests = [
        t
        for t in _gt_positive_tests(gt)
        if not _is_aux(t) and (t.get("query_params") or t.get("body_params"))
    ]
    if not tests:
        return 0, 0, 0.0
    endpoints = report.get("endpoints", [])
    ok = 0
    for t in tests:
        want_q = set(t.get("query_params") or [])
        want_b = set(t.get("body_params") or [])
        exp_keys = expected_keys(t, "127.0.0.1")
        matched_eps = [
            ep
            for ep in endpoints
            if _ep_matches_keys(ep, exp_keys, "127.0.0.1")
        ]
        if not matched_eps:
            continue
        for ep in matched_eps:
            qp = set(ep.get("query_params") or [])
            bp = set(ep.get("body_params") or [])
            if want_q <= qp and want_b <= bp:
                ok += 1
                break
    return ok, len(tests), ok / len(tests) if tests else 0.0


def _ep_matches_keys(
    ep: dict, keys: Set[Tuple[str, str, str]], default_host: str
) -> bool:
    url = ep.get("url") or ep.get("normalized_url") or ""
    method = (ep.get("method") or "GET").upper()
    parts = urlsplit(url)
    host = (parts.hostname or default_host or "").lower()
    path = ep.get("path") or parts.path or "/"
    k = (method, host, normalize_path(path))
    if k in keys:
        return True
    tpl = (ep.get("extra") or {}).get("path_template")
    if tpl:
        k2 = (method, host, normalize_path(tpl))
        if k2 in keys:
            return True
    return False


def unique_only_ours(
    ours: Set[Tuple[str, str, str]],
    others_union: Set[Tuple[str, str, str]],
    expected: Set[Tuple[str, str, str]],
) -> List[str]:
    """Тестовые id, которые покрыты только нашим отчётом (среди позитивных не-aux)."""
    gt = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    ids: List[str] = []
    for t in _gt_positive_tests(gt):
        if _is_aux(t):
            continue
        keys = expected_keys(t, "127.0.0.1")
        if not keys:
            continue
        hit_ours = bool(keys & ours)
        hit_other = bool(keys & others_union)
        if hit_ours and not hit_other:
            ids.append(t["id"])
    return ids


def load_found_keys(path: Path, kind: str, default_host: str) -> Set[Tuple[str, str, str]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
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
        found = extract_endpoint_keys_from_universal_json(json.loads(raw), default_host)
    else:
        found = extract_endpoint_keys_from_text(raw, default_host)
    return set(found)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--kind", default="auto")
    ap.add_argument("--label", default="tool")
    args = ap.parse_args()
    gt = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    fh = load_found_keys(args.report, args.kind, "127.0.0.1")
    exp = expected_positive_keys(gt, include_aux=False)
    by_mod, tf, tt = module_coverage(fh, gt, count_aux=False)
    fp = false_positive_count(fh, exp)
    order = ("html", "robots", "sitemap", "regex", "js", "redirect", "fuzzing", "dynamic")
    line = [args.label]
    for m in order:
        if m in by_mod:
            f, n = by_mod[m]
            line.append(f"{f}/{n}")
        else:
            line.append("0/0")
    print("TAB1\t" + "\t".join(line))
    print(f"RECALL_POS\t{tf}/{tt}\t{tf / tt if tt else 0:.4f}")
    print(f"FALSE_POS_KEYS\t{fp}")
    if args.kind == "collector" or args.report.suffix == ".json":
        try:
            rep = json.loads(args.report.read_text(encoding="utf-8"))
            if "endpoints" in rep:
                ok, npar, rate = param_detection_rate(rep, gt)
                print(f"PARAM_RATE\t{ok}/{npar}\t{rate:.4f}")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
