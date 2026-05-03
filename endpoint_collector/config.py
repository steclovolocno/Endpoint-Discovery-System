"""Конфигурация сканирования.

Содержит датакласс :class:`ScanConfig` со всеми параметрами запуска,
которые передаются между модулями (CLI -> Orchestrator -> остальные модули).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


DEFAULT_USER_AGENT = (
    "EndpointCollector/0.1 (+research; static-js-analysis)"
)

DEFAULT_EXCLUDED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico",
    ".css", ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".mp4", ".mp3", ".avi", ".mov", ".webm", ".ogg",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar",
}


@dataclass
class ScanConfig:
    """Параметры одного запуска сканера."""

    start_urls: List[str] = field(default_factory=list)
    allowed_domains: List[str] = field(default_factory=list)
    excluded_extensions: List[str] = field(
        default_factory=lambda: sorted(DEFAULT_EXCLUDED_EXTENSIONS)
    )

    max_depth: int = 2
    max_urls: int = 500
    timeout: float = 15.0
    concurrency: int = 8
    max_response_bytes: int = 5 * 1024 * 1024
    user_agent: str = DEFAULT_USER_AGENT
    verify_tls: bool = True
    follow_redirects: bool = True

    enable_dynamic: bool = False
    enable_fuzzing: bool = False
    fuzzing_wordlist: Optional[Path] = None
    fuzzing_max_requests: int = 200

    output: Path = Path("report.json")
    verbose: bool = False

    js_analyzer_cmd: List[str] = field(
        default_factory=lambda: ["node", "js_analyzer/analyzer.js"]
    )

    def normalize(self) -> "ScanConfig":
        """Привести значения к согласованному виду."""
        self.excluded_extensions = [
            e.lower() if e.startswith(".") else "." + e.lower()
            for e in self.excluded_extensions
        ]
        self.allowed_domains = [d.lower().strip() for d in self.allowed_domains if d.strip()]
        if self.max_depth < 0:
            self.max_depth = 0
        if self.max_urls < 1:
            self.max_urls = 1
        if self.concurrency < 1:
            self.concurrency = 1
        return self
