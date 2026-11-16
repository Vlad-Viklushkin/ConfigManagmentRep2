"""Получение JSON-документов по HTTP средствами стандартной библиотеки."""

import http.client
import json
import urllib.request
from urllib.error import HTTPError, URLError

from depviz import __version__
from depviz.errors import RepositoryError

HTTP_NOT_FOUND = 404
TIMEOUT_SECONDS = 15
ACCEPT_HEADER = (
    "application/vnd.npm.install-v1+json; q=1.0, "
    "application/json; q=0.8, */*"
)


def _http_message(url, code):
    """Формирует сообщение об ошибке HTTP.

    Args:
        url: адрес запроса.
        code: код ответа сервера.

    Returns:
        Текст сообщения для пользователя.
    """
    if code == HTTP_NOT_FOUND:
        return f"не найдено (HTTP {code}): {url}"
    return f"сервер вернул HTTP {code} для {url}"


def fetch_json(url, opener=urllib.request.urlopen):
    """Загружает JSON-документ по адресу.

    Args:
        url: адрес документа.
        opener: функция открытия адреса (подменяется в тестах).

    Returns:
        Разобранный JSON-документ.

    Raises:
        RepositoryError: при сетевой ошибке, ошибке HTTP или ответе,
            не являющемся корректным JSON.
    """
    request = urllib.request.Request(
        url,
        headers={
            "Accept": ACCEPT_HEADER,
            "User-Agent": f"depviz/{__version__}",
        },
    )
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except HTTPError as exc:
        exc.close()
        raise RepositoryError(_http_message(url, exc.code)) from None
    except URLError as exc:
        raise RepositoryError(
            f"не удалось подключиться к {url}: {exc.reason}"
        ) from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise RepositoryError(
            f"некорректный ответ от {url}: {exc}"
        ) from None
