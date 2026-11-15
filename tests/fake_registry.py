"""Локальный HTTP-сервер, имитирующий реестр npm, для тестов."""

import functools
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCALHOST = "127.0.0.1"
POLL_INTERVAL = 0.02
HTTP_OK = 200
HTTP_NOT_FOUND = 404


def packument(versions, tags=None):
    """Строит документ пакета в формате реестра npm.

    Args:
        versions: словарь "версия -> словарь зависимостей".
        tags: словарь dist-tags (например, {"latest": "1.0.0"}).

    Returns:
        Словарь, похожий на ответ реестра.
    """
    return {
        "versions": {
            number: {"version": number, "dependencies": dict(deps)}
            for number, deps in versions.items()
        },
        "dist-tags": dict(tags or {}),
    }


class FakeRegistry:
    """HTTP-сервер, отдающий заранее заданные документы.

    Attributes:
        requests: список полученных запросов (путь, заголовки).
    """

    def __init__(self, documents):
        """Создает сервер.

        Args:
            documents: словарь "путь -> документ". Значение может быть
                объектом JSON, байтами (ответ как есть) или кортежем
                (код ответа, байты).
        """
        self.documents = documents
        self.requests = []
        self._server = None
        self._thread = None

    @property
    def url(self):
        """Адрес запущенного сервера."""
        return f"http://{LOCALHOST}:{self._server.server_address[1]}"

    def _make_handler(self):
        """Создает класс обработчика, привязанный к этому серверу.

        Returns:
            Подкласс ``BaseHTTPRequestHandler``.
        """
        registry = self

        class Handler(BaseHTTPRequestHandler):
            """Обработчик GET-запросов."""

            def handle_get(self):
                """Отвечает документом, заданным для пути запроса."""
                registry.requests.append((self.path, dict(self.headers)))
                code, body = registry.respond(self.path)
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                """Отключает вывод журнала запросов."""

        setattr(Handler, "do_GET", Handler.handle_get)
        return Handler

    def respond(self, path):
        """Подбирает ответ для пути.

        Args:
            path: путь запроса.

        Returns:
            Кортеж (код ответа, тело ответа в байтах).
        """
        if path not in self.documents:
            return HTTP_NOT_FOUND, b"{}"
        document = self.documents[path]
        if isinstance(document, tuple):
            return document
        if isinstance(document, bytes):
            return HTTP_OK, document
        return HTTP_OK, json.dumps(document).encode("utf-8")

    def start(self):
        """Запускает сервер в фоновом потоке."""
        self._server = ThreadingHTTPServer(
            (LOCALHOST, 0), self._make_handler()
        )
        serve = functools.partial(
            self._server.serve_forever, poll_interval=POLL_INTERVAL
        )
        self._thread = threading.Thread(target=serve, daemon=True)
        self._thread.start()

    def stop(self):
        """Останавливает сервер."""
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


def start_registry(testcase, documents):
    """Запускает сервер и останавливает его по окончании теста.

    Args:
        testcase: экземпляр ``unittest.TestCase``.
        documents: документы для сервера (см. ``FakeRegistry``).

    Returns:
        Запущенный ``FakeRegistry``.
    """
    registry = FakeRegistry(documents)
    registry.start()
    testcase.addCleanup(registry.stop)
    return registry
