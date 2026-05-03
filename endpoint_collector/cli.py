"""CLI на основе typer."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.table import Table

from endpoint_collector.config import ScanConfig
from endpoint_collector.orchestrator import Orchestrator
from endpoint_collector.reporting import build_report, write_report
from endpoint_collector.utils.logging_utils import setup_logging


app = typer.Typer(
    add_completion=False,
    help="Сбор конечных точек сайта со статическим анализом JavaScript.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def version() -> None:
    """Показать версию инструмента."""
    from endpoint_collector import __version__
    console.print(f"endpoint-collector {__version__}")


@app.command()
def scan(
    url: List[str] = typer.Option(
        None,
        "--url",
        "-u",
        help="Стартовый URL (можно указывать несколько раз).",
    ),
    urls_file: Optional[Path] = typer.Option(
        None,
        "--urls-file",
        "-f",
        help="Путь к файлу со списком стартовых URL (по одному на строку).",
    ),
    max_depth: int = typer.Option(2, "--max-depth", help="Максимальная глубина обхода."),
    max_urls: int = typer.Option(500, "--max-urls", help="Лимит количества ресурсов."),
    timeout: float = typer.Option(15.0, "--timeout", help="Таймаут HTTP в секундах."),
    concurrency: int = typer.Option(8, "--concurrency", help="Параллельные запросы."),
    output: Path = typer.Option(Path("report.json"), "--output", "-o", help="Файл отчёта."),
    allowed_domains: List[str] = typer.Option(
        None, "--allowed-domain", help="Разрешённые домены (можно несколько)."
    ),
    excluded_extension: List[str] = typer.Option(
        None, "--excluded-extension", help="Расширения, которые не загружаются."
    ),
    enable_dynamic: bool = typer.Option(False, "--dynamic/--no-dynamic", help="Динамический анализ Playwright."),
    enable_fuzzing: bool = typer.Option(False, "--fuzzing/--no-fuzzing", help="Фаззинг скрытых путей."),
    fuzzing_wordlist: Optional[Path] = typer.Option(
        None, "--fuzzing-wordlist", help="Путь к словарю фаззинга."
    ),
    fuzzing_max_requests: int = typer.Option(200, "--fuzzing-max-requests", help="Лимит запросов фаззинга."),
    insecure: bool = typer.Option(False, "--insecure", help="Игнорировать ошибки TLS."),
    user_agent: Optional[str] = typer.Option(None, "--user-agent", help="Кастомный User-Agent."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Подробное логирование."),
) -> None:
    """Запустить сканирование и сохранить JSON-отчёт."""
    setup_logging(verbose=verbose)

    start_urls: List[str] = list(url or [])
    if urls_file:
        if not urls_file.is_file():
            typer.secho(f"urls-file не найден: {urls_file}", fg=typer.colors.RED)
            raise typer.Exit(code=2)
        with open(urls_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    start_urls.append(line)

    if not start_urls:
        typer.secho("Не указано ни одного стартового URL (--url или --urls-file).", fg=typer.colors.RED)
        raise typer.Exit(code=2)

    config = ScanConfig(
        start_urls=start_urls,
        allowed_domains=list(allowed_domains or []),
        max_depth=max_depth,
        max_urls=max_urls,
        timeout=timeout,
        concurrency=concurrency,
        output=output,
        verbose=verbose,
        enable_dynamic=enable_dynamic,
        enable_fuzzing=enable_fuzzing,
        fuzzing_wordlist=fuzzing_wordlist,
        fuzzing_max_requests=fuzzing_max_requests,
        verify_tls=not insecure,
        user_agent=user_agent or ScanConfig.user_agent,
    )
    if excluded_extension:
        config.excluded_extensions = list(excluded_extension)

    orchestrator = Orchestrator(config)
    started_at, finished_at = asyncio.run(orchestrator.run())

    report = build_report(
        config=config,
        storage=orchestrator.storage,
        started_at=started_at,
        finished_at=finished_at,
    )
    write_report(report, output)

    _print_summary(report, output)


def _print_summary(report: dict, output: Path) -> None:
    scan = report["scan"]
    stats = report["stats"]

    table = Table(title="Endpoint Collector — итоги", show_header=False)
    table.add_row("Стартовые URL", ", ".join(scan["start_urls"]))
    table.add_row("Время выполнения", f"{scan['duration_seconds']} с")
    table.add_row("Ресурсов обработано", f"{scan['processed_resources']} / {scan['total_resources']}")
    table.add_row("Endpoint найдено", str(scan["total_endpoints"]))
    table.add_row("Ошибок", str(stats["errors"]))
    table.add_row("Отчёт", str(output))
    console.print(table)

    if stats.get("by_source_type"):
        st = Table(title="По источникам", show_header=True)
        st.add_column("source_type")
        st.add_column("count", justify="right")
        for k, v in sorted(stats["by_source_type"].items(), key=lambda x: -x[1]):
            st.add_row(str(k), str(v))
        console.print(st)


if __name__ == "__main__":
    app()
