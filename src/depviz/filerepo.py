"""Тестовый репозиторий: граф пакетов, описанный в текстовом файле.

Формат файла - по одной строке на пакет::

    A: B C
    B: C
    C:

Имя пакета - одна или несколько больших латинских букв. После
двоеточия перечислены зависимости через пробел. Пустые строки и
строки, начинающиеся с ``#``, игнорируются.

После имени зависимости можно указать требование к версии через ``@``
(``A: B@^1.0.0 C@>=2``); без него требование равно ``*``.
"""

import re

from depviz.dependency import Dependency
from depviz.errors import RepositoryError
from depviz.semver import parse_range
from depviz.strict import ANY_VERSION

LINE_RE = re.compile(r"(?P<name>[A-Z]+)\s*:(?P<deps>[^:]*)")
DEP_RE = re.compile(r"(?P<name>[A-Z]+)(?:@(?P<spec>\S+))?")
COMMENT_PREFIX = "#"


def _parse_dependency(token, where):
    """Разбирает одну зависимость вида ``B`` или ``B@^1.0.0``.

    Args:
        token: слово из списка зависимостей.
        where: описание места строки для сообщений об ошибках.

    Returns:
        Объект ``Dependency`` без версии.

    Raises:
        RepositoryError: если имя или требование недопустимы.
    """
    match = DEP_RE.fullmatch(token)
    if not match:
        raise RepositoryError(f"{where}: недопустимое имя пакета '{token}'")
    spec = match.group("spec") or ANY_VERSION
    try:
        parse_range(spec)
    except ValueError:
        raise RepositoryError(
            f"{where}: недопустимое требование '{spec}' к версии"
        ) from None
    return Dependency(match.group("name"), None, spec)


def _parse_line(text, where):
    """Разбирает строку описания пакета.

    Args:
        text: строка файла без пробелов по краям.
        where: описание места строки для сообщений об ошибках.

    Returns:
        Кортеж (имя пакета, список ``Dependency`` без повторов).

    Raises:
        RepositoryError: если строка не соответствует формату.
    """
    match = LINE_RE.fullmatch(text)
    if not match:
        raise RepositoryError(f"{where}: ожидается формат 'A: B C'")
    deps = {}
    for token in match.group("deps").split():
        dep = _parse_dependency(token, where)
        deps.setdefault(dep.name, dep)
    return match.group("name"), list(deps.values())


def parse_packages(text, source="<текст>"):
    """Разбирает содержимое файла тестового репозитория.

    Args:
        text: содержимое файла.
        source: имя источника для сообщений об ошибках.

    Returns:
        Словарь "имя пакета -> список ``Dependency``".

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
        packages: словарь "имя пакета -> список ``Dependency``".
        source: имя источника для сообщений об ошибках.

    Raises:
        RepositoryError: если зависимость не описана отдельной строкой.
    """
    for name, deps in packages.items():
        for dep in deps:
            if dep.name not in packages:
                raise RepositoryError(
                    f"{source}: пакет {dep.name} (зависимость {name}) "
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
            packages: словарь "имя пакета -> список ``Dependency``".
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
            Список ``Dependency`` (версия ``None``, требование из файла
            или ``*``).

        Raises:
            RepositoryError: если пакет не описан в файле.
        """
        if name not in self._packages:
            raise RepositoryError(
                f"пакет {name} не описан в тестовом репозитории"
            )
        return list(self._packages[name])

    def dependents(self, name):
        """Возвращает обратные зависимости: кто напрямую требует пакет.

        Просматривается весь файл, а не только граф одного пакета.

        Args:
            name: имя пакета.

        Returns:
            Список имен пакетов, у которых ``name`` - прямая зависимость.

        Raises:
            RepositoryError: если пакет не описан в файле.
        """
        if name not in self._packages:
            raise RepositoryError(
                f"пакет {name} не описан в тестовом репозитории"
            )
        return [
            owner
            for owner, deps in self._packages.items()
            if any(dep.name == name for dep in deps)
        ]
