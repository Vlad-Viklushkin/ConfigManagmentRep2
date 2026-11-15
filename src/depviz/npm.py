"""Работа с репозиторием npm: получение данных о зависимостях."""

from urllib.parse import quote

from depviz.errors import RepositoryError
from depviz.fetch import fetch_json


def read_dependencies(manifest, name, version):
    """Извлекает прямые зависимости из описания версии пакета.

    Args:
        manifest: словарь с описанием версии пакета.
        name: имя пакета (для сообщений об ошибках).
        version: версия пакета (для сообщений об ошибках).

    Returns:
        Словарь "имя зависимости -> требуемый диапазон версий".

    Raises:
        RepositoryError: если поле dependencies имеет неверный формат.
    """
    declared = manifest.get("dependencies") or {}
    valid = isinstance(declared, dict) and all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in declared.items()
    )
    if not valid:
        raise RepositoryError(
            f"некорректное поле dependencies у {name}@{version}"
        )
    return dict(declared)


class NpmRepository:
    """Репозиторий пакетов с протоколом реестра npm.

    Attributes:
        url: адрес реестра без завершающего слеша.
    """

    def __init__(self, url, fetch=fetch_json):
        """Создает репозиторий.

        Args:
            url: адрес реестра, например https://registry.npmjs.org.
            fetch: функция загрузки JSON (подменяется в тестах).
        """
        self.url = url.rstrip("/")
        self._fetch = fetch
        self._cache = {}

    def packument_url(self, name):
        """Возвращает адрес документа со всеми версиями пакета.

        Args:
            name: имя пакета, возможно со scope (@scope/name).

        Returns:
            URL вида <реестр>/<имя>; символ "/" в scope кодируется.
        """
        return f"{self.url}/{quote(name, safe='@')}"

    def packument(self, name):
        """Загружает (с кэшированием) документ пакета.

        Args:
            name: имя пакета.

        Returns:
            Словарь с описанием всех версий пакета.

        Raises:
            RepositoryError: если документ не получен или неверен.
        """
        if name not in self._cache:
            document = self._fetch(self.packument_url(name))
            if not isinstance(document, dict):
                raise RepositoryError(
                    f"некорректный документ пакета {name}"
                )
            self._cache[name] = document
        return self._cache[name]

    def declared_dependencies(self, name, version):
        """Возвращает прямые зависимости заданной версии пакета.

        Args:
            name: имя пакета.
            version: точная версия пакета.

        Returns:
            Словарь "имя зависимости -> требуемый диапазон версий".

        Raises:
            RepositoryError: если пакет или версия не найдены.
        """
        versions = self.packument(name).get("versions")
        if not isinstance(versions, dict):
            raise RepositoryError(f"у пакета {name} нет списка версий")
        manifest = versions.get(version)
        if not isinstance(manifest, dict):
            raise RepositoryError(
                f"версия {version} пакета {name} не найдена"
            )
        return read_dependencies(manifest, name, version)
