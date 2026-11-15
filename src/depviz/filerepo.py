"""Тестовый репозиторий: граф пакетов, описанный в текстовом файле.

Формат файла - по одной строке на пакет::

    A: B C
    B: C
    C:

Имя пакета - одна или несколько больших латинских букв. После
двоеточия перечислены зависимости через пробел. Пустые строки и
строки, начинающиеся с ``#``, игнорируются.
"""

import re

from depviz.errors import RepositoryError

LINE_RE = re.compile(r"(?P<name>[A-Z]+)\s*:(?P<deps>[^:]*)")
NAME_RE = re.compile(r"[A-Z]+")
COMMENT_PREFIX = "#"


def _parse_line(text, where):
    """Разбирает строку описания пакета.

    Args:
        text: строка файла без пробелов по краям.
        where: описание места строки для сообщений об ошибках.

    Returns:
        Кортеж (имя пакета, список зависимостей без повторов).

    Raises:
        RepositoryError: если строка не соответствует формату.
    """
    match = LINE_RE.fullmatch(text)
    if not match:
        raise RepositoryError(f"{where}: ожидается формат 'A: B C'")
    deps = []
    for dep in match.group("deps").split():
        if not NAME_RE.fullmatch(dep):
            raise RepositoryError(
                f"{where}: недопустимое имя пакета '{dep}'"
            )
        if dep not in deps:
            deps.append(dep)
    return match.group("name"), deps


def parse_packages(text, source="<текст>"):
    """Разбирает содержимое файла тестового репозитория.

    Args:
        text: содержимое файла.
        source: имя источника для сообщений об ошибках.

    Returns:
        Словарь "имя пакета -> список зависимостей".

    Raises:
        RepositoryError: при синтаксической ошибке, повторном описании
            пакета или ссылке на пакет, которого нет в файле.
    """
    packages = {}
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith(COMMENT_PREFIX):
            continue
        where = f"{source}:{number}"
        name, deps = _parse_line(line, where)
        if name in packages:
            raise RepositoryError(f"{where}: пакет {name} описан дважды")
        packages[name] = deps
    _check_references(packages, source)
    return packages


def _check_references(packages, source):
    """Проверяет, что все зависимости описаны в файле.

    Args:
        packages: словарь "имя пакета -> список зависимостей".
        source: имя источника для сообщений об ошибках.

    Raises:
        RepositoryError: если зависимость не описана отдельной строкой.
    """
    for name, deps in packages.items():
        for dep in deps:
            if dep not in packages:
                raise RepositoryError(
                    f"{source}: пакет {dep} (зависимость {name}) "
                    "не описан"
                )


class FileRepository:
    """Репозиторий пакетов, загруженный из тестового файла.

    Attributes:
        warnings: список предупреждений (в тестовом режиме всегда пуст).
    """

    def __init__(self, packages):
        """Создает репозиторий.

        Args:
            packages: словарь "имя пакета -> список зависимостей".
        """
        self._packages = packages
        self.warnings = []

    @classmethod
    def from_file(cls, path):
        """Загружает репозиторий из файла.

        Args:
            path: путь к файлу описания графа.

        Returns:
            Объект ``FileRepository``.

        Raises:
            RepositoryError: если файл не читается или некорректен.
        """
        try:
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
        except (OSError, UnicodeDecodeError) as exc:
            raise RepositoryError(
                f"не удалось прочитать {path}: {exc}"
            ) from None
        return cls(parse_packages(text, path))

    def dependencies(self, name, version=None):
        """Возвращает прямые зависимости пакета.

        Args:
            name: имя пакета.
            version: не используется (в тестовом репозитории версий
                нет).

        Returns:
            Список пар (имя зависимости, ``None``).

        Raises:
            RepositoryError: если пакет не описан в файле.
        """
        if name not in self._packages:
            raise RepositoryError(
                f"пакет {name} не описан в тестовом репозитории"
            )
        return [(dep, None) for dep in self._packages[name]]
