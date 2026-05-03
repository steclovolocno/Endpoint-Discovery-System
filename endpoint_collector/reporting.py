"""Формирование итогового JSON-отчёта."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from endpoint_collector.config import ScanConfig
from endpoint_collector.storage import Storage


def build_report(
    *,
    config: ScanConfig,
    storage: Storage,
    started_at: datetime,
    finished_at: datetime,
) -> Dict[str, Any]:
    """Собрать структуру отчёта в виде словаря (готового к json.dump)."""
    by_source = Counter(e.source_type for e in storage.endpoints)
    by_request = Counter(e.request_type for e in storage.endpoints)

    return {
        "scan": {
            "started_at": started_at.astimezone(timezone.utc).isoformat(),
            "finished_at": finished_at.astimezone(timezone.utc).isoformat(),
            "duration_seconds": round((finished_at - started_at).total_seconds(), 3),
            "start_urls": list(config.start_urls),
            "max_depth": config.max_depth,
            "max_urls": config.max_urls,
            "concurrency": config.concurrency,
            "timeout": config.timeout,
            "dynamic_enabled": config.enable_dynamic,
            "fuzzing_enabled": config.enable_fuzzing,
            "processed_resources": sum(
                1 for r in storage.resources.values() if r.status in {"processed", "error"}
            ),
            "total_resources": len(storage.resources),
            "total_endpoints": len(storage.endpoints),
        },
        "stats": {
            "by_source_type": dict(by_source),
            "by_request_type": dict(by_request),
            "errors": len(storage.errors),
        },
        "endpoints": [json.loads(e.model_dump_json()) for e in storage.endpoints],
        "resources": [json.loads(r.model_dump_json()) for r in storage.resources.values()],
        "errors": list(storage.errors),
    }


def write_report(report: Dict[str, Any], path: Path) -> None:
    """Записать отчёт в файл с отступами (UTF-8, без ASCII-эскейпов)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
