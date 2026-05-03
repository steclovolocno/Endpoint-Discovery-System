#!/usr/bin/env python3
"""HTTP-сервер для тестового сайта endpoint-collector.

Отдаёт статические файлы из текущей директории. Поверх стандартного
SimpleHTTPRequestHandler добавлены:
  * 301/302/307/308-редиректы по фиксированным маршрутам;
  * безопасные дефолты для отсутствующих файлов (404, без листинга паролей);
  * корректные MIME-типы для .map / .csv / .txt.

Запуск:
    python3 serve.py [--port 8765] [--bind 127.0.0.1]
"""

from __future__ import annotations

import argparse
import os
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler


REDIRECTS: dict[str, tuple[int, str]] = {
    "/redirects/r1": (301, "/redirects/target-r1.html"),
    "/redirects/r2": (302, "/redirects/target-r2.html"),
    "/redirects/chain": (302, "/redirects/chain-mid"),
    "/redirects/chain-mid": (301, "/redirects/chain-final.html"),
    "/redirects/r-rel": (301, "rel-target/index.html"),
    "/redirects/r-cross": (301, "https://external.example.test/page-from-redirect"),
}

EXTRA_MIME = {
    ".map": "application/json",
    ".csv": "text/csv; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}


class TestsiteHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s - - [%s] %s\n" % (
            self.client_address[0],
            self.log_date_time_string(),
            fmt % args,
        ))

    def do_GET(self):
        if self._maybe_redirect():
            return
        super().do_GET()

    def do_POST(self):
        if self._maybe_redirect():
            return
        super().do_GET()

    def do_HEAD(self):
        if self._maybe_redirect(head=True):
            return
        super().do_HEAD()

    def _maybe_redirect(self, head: bool = False) -> bool:
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path in REDIRECTS:
            status, location = REDIRECTS[path]
            self.send_response(status)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        return False

    def guess_type(self, path):  # type: ignore[override]
        ext = os.path.splitext(path)[1].lower()
        if ext in EXTRA_MIME:
            return EXTRA_MIME[ext]
        return super().guess_type(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1")
    args = parser.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)

    httpd = HTTPServer((args.bind, args.port), TestsiteHandler)
    print(f"testsite is up: http://{args.bind}:{args.port}/", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down", file=sys.stderr)


if __name__ == "__main__":
    main()
