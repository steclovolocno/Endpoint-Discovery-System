# Endpoint Collector

Система сбора конечных точек сайта со статическим анализом JavaScript-кода.
Локальный исследовательский инструмент для анализа разрешённых веб-ресурсов:
собирает URL, пути, API-endpoint, параметры запросов, HTTP-методы, заголовки
и источники обнаружения из HTML, JavaScript, robots.txt, sitemap.xml,
динамического анализа и опционального фаззинга.

## Установка

Локально (Python 3.10+ и Node.js 18+):

```bash
pip install -r requirements.txt
cd js_analyzer && npm install && cd ..
```

Опционально (динамический анализ):

```bash
pip install -e .[dynamic]
playwright install chromium
```

Через Docker:

```bash
docker build -f docker/Dockerfile -t endpoint-collector:0.1 .
```

## Запуск

```bash
python -m endpoint_collector scan \
    --url https://example.com \
    --max-depth 2 \
    --max-urls 500 \
    --concurrency 8 \
    --output report.json
```

С динамическим анализом и фаззингом:

```bash
python -m endpoint_collector scan \
    --url https://example.com \
    --dynamic --fuzzing \
    --fuzzing-wordlist wordlists/common.txt \
    --output report.json
```

Список аргументов: `python -m endpoint_collector scan --help`.

## Через docker-compose

```bash
mkdir -p reports
docker compose -f docker/docker-compose.yml up --build
```

Отчёт окажется в `reports/report.json`.

## Структура отчёта

```json
{
  "scan": {
    "started_at": "...",
    "finished_at": "...",
    "duration_seconds": 1.234,
    "start_urls": ["https://example.com"],
    "max_depth": 2,
    "processed_resources": 12,
    "total_endpoints": 47
  },
  "stats": {
    "by_source_type": {"html": 30, "javascript": 12, "sitemap": 5},
    "by_request_type": {"link": 28, "fetch": 6, "form": 2},
    "errors": 0
  },
  "endpoints": [
    {
      "url": "https://example.com/api/user",
      "path": "/api/user",
      "domain": "example.com",
      "method": "POST",
      "query_params": [],
      "body_params": ["name", "email"],
      "headers": ["Content-Type", "Authorization"],
      "content_type": "application/json",
      "source": "https://example.com/static/main.js",
      "source_type": "javascript",
      "request_type": "fetch",
      "depth": 1,
      "confidence": "high",
      "is_internal": true
    }
  ],
  "resources": [...],
  "errors": []
}
```