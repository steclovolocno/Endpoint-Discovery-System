# Endpoint Collector — Test Site (100 tests)

Локальный тестовый сайт для оценки качества сканеров конечных точек.
Содержит **100 уникальных тестовых сценариев** с разной сложностью и
источниками: HTML, robots.txt, sitemap.xml, regex, статический анализ
JavaScript, редиректы, фаззинг скрытых путей и динамический анализ.

Цель — позволить запустить любой сканер endpoint на этом сайте и сверить
результат со списком ожидаемых endpoint в `ground_truth.json`.

## Распределение тестов

| Модуль | Сценариев | Endpoints | Где смотреть |
|---|---|---|---|
| HTML | 12 | 11 | `index.html`, `pages/forms/*.html`, `pages/*.html` |
| robots.txt | 5 | 5 | `robots.txt` |
| sitemap.xml | 6 | 6 | `sitemap.xml`, `sitemap-content.xml`, `sitemap-news.xml`, `sitemap-old.xml` |
| regex | 9 | 9 | `api/*.json/.txt/.csv/.xml`, `static/main.js.map`, JSON-LD в `index.html` |
| **JavaScript (AST)** | **55** | **57** | `static/main.js` (один файл с 55 пронумерованными тестами) |
| Redirects | 5 | 5 | `serve.py` (REDIRECTS-таблица) |
| Fuzzing | 5 | 5 | `.env`, `backup.zip`, `admin/`, `swagger.json`, `.git/HEAD` |
| Dynamic | 3 | 3 | `dynamic/*.html` |
| **Итого** | **100** | **102** | |

> 102 endpoint, потому что 2 JS-сценария (`J037`, `J039`) — это
> ConditionalExpression с двумя ветками, дающими по 2 endpoint.

## Запуск

```bash
cd testsite
python3 serve.py --port 8765
```

Сайт поднимется на `http://127.0.0.1:8765/`.

В отдельном терминале:

```bash
# наш сканер
cd ..
python -m endpoint_collector scan \
    --url http://127.0.0.1:8765/ \
    --max-depth 3 \
    --max-urls 1000 \
    --concurrency 8 \
    --fuzzing \
    --output report.json

# с динамическим анализом (потребуется playwright)
python -m endpoint_collector scan \
    --url http://127.0.0.1:8765/ \
    --max-depth 3 \
    --dynamic --fuzzing \
    --output report.json
```

## Сверка с ground truth

```bash
python3 testsite/compare.py report.json
```

Поддерживаемые форматы:
* **наш отчёт** (`endpoint_collector`) — JSON c `endpoints`;
* **универсальный JSON-список** ссылок или объектов `{"url": ...}`;
* **plain text** (`LinkFinder`, `gospider`, `hakrawler`) — по одной ссылке на строку.

Скрипт выведет:
* recall (доля найденных тестов от ожидаемых);
* precision (сколько из найденного — реальные endpoint);
* recall в разрезе модулей;
* список не найденных тестов с их id и описанием.

## Сравнение с другими сканерами

Запусти любой сканер на `http://127.0.0.1:8765/`, сохрани его вывод
в файл, потом:

```bash
# LinkFinder
python3 LinkFinder.py -i http://127.0.0.1:8765/ -o cli > linkfinder.txt
python3 testsite/compare.py linkfinder.txt --kind text

# gospider
gospider -s http://127.0.0.1:8765/ -d 3 > gospider.txt
python3 testsite/compare.py gospider.txt --kind text

# hakrawler
echo http://127.0.0.1:8765/ | hakrawler -d 3 > hakrawler.txt
python3 testsite/compare.py hakrawler.txt --kind text
```

## Структура

```
testsite/
    serve.py                # http-сервер с поддержкой 301/302/307/308
    ground_truth.json       # 102 ожидаемых endpoint
    compare.py              # сверка отчёта с ground truth

    index.html              # точка входа со всеми ссылками
    meta-refresh.html       # H011

    pages/
        about.html          # H001
        embed/widget.html   # H003 (iframe target)
        forms/login.html    # H006 (POST form)
        forms/search.html   # H007 (GET form)
        meta-refresh-target.html
        dom-tests.html      # обёртка, подгружающая main.js

    static/
        main.js             # 55 JS-тестов (J001..J056)
        main.js.map         # X008
        main.css, logo.png, sample.mp4

    api/                    # X001..X007
        config.json, notes.txt, items.csv, catalog.xml

    robots.txt              # R001..R005
    sitemap.xml             # S003, S004 (sitemapindex)
    sitemap-content.xml     # S001, S002
    sitemap-news.xml        # S005
    sitemap-old.xml         # S006

    redirects/              # D001..D005 (через serve.py)
        target-r1.html, target-r2.html, chain-final.html
        rel-target/index.html

    .env, backup.zip, admin/, swagger.json, .git/HEAD   # F001..F005
    dynamic/                # DYN001..DYN003
        dom-injection.html, timer.html, runtime-iframe.html
```

## Сложность тестов (для интерпретации результатов)

**Лёгкие** (должен ловить даже regex-only сканер):
* H001..H010, R001..R005, S001..S006, X001..X009
* J001..J015 (простые fetch/XHR/axios с литералами)
* D001, D002 (одиночные редиректы)

**Средние** (нужен AST):
* J016..J031 (axios.create, ky/got, jQuery, Angular)
* J032..J036 (URL constructions)
* J041..J044 (scope в функциях)
* J045..J053 (Object routes, concat, template literal)
* J054..J056 (WebSocket, EventSource)

**Сложные** (нужны: scope-aware constants + Object property + ConditionalExpression
+ URLSearchParams.toString() + String#replace + decart product через переменные):
* J035 (URLSearchParams в URL через concat)
* J036 (String/Number wrappers в template literal)
* J037, J039 (ConditionalExpression — два endpoint от одного теста)
* J040 (LogicalExpression && с возможной строкой)
* J043, J044 (вложенные scope-ы)
* J046 (вложенный member access ROUTES.admin.audit)
* J048 (Object.freeze)
* J049 (computed unknown key — union)
* J053 (вложенный тернарник в template literal)

**Очень сложные** (требуют динамического анализа):
* DYN001..DYN003

**Платформенно-специфичные** (требуют включения --fuzzing):
* F001..F005

## Известные ограничения тестового сайта

1. Сайт не имитирует все реальные паттерны: нет SPA-рендеринга, нет
   GraphQL, нет webpack-runtime obfuscation. Это набор canonical-тестов,
   а не воспроизведение прода.
2. Динамические тесты (`DYN*`) для нашего сканера определяются как
   `regex` — потому что все URL в исходниках являются литералами. Для
   более жёсткой проверки динамического анализатора нужен код, в котором
   URL формируется в runtime через async/fetch конфига — это можно
   добавить отдельно.
3. Тесты `H012` (`../testsite/pages/about.html`) проверяют поведение на
   "уход выше корня" — строго говоря, это тоже самый `/pages/about.html`
   после нормализации; в `ground_truth.json` ожидается полный путь со
   `/testsite/`, чтобы измерить честность нормализатора.
