"""Работа с репозиторием npm: получение данных о зависимостях."""

import re
from urllib.parse import quote

from depviz.dependency import Dependency
from depviz.errors import RepositoryError
from depviz.fetch import fetch_json
from depviz.semver import max_satisfying, parse_range

TAG_RE = re.compile(r"[A-Za-z][A-Za-z0-9._-]*")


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
        warnings: предупреждения о пропущенных зависимостях.
    """

    def __init__(self, url, fetch=fetch_json):
        """Создает репозиторий.

        Args:
            url: адрес реестра, например https://registry.npmjs.org.
            fetch: функция загрузки JSON (подменяется в тестах).
        """
        self.url = url.rstrip("/")
        self.warnings = []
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

    def _resolve_tag(self, name, spec):
        """Разрешает тег (например, ``latest``) в версию.

        Args:
            name: имя пакета.
            spec: предполагаемый тег.

        Returns:
            Версия, на которую указывает тег.

        Raises:
            ValueError: если требование не похоже на тег или тега нет.
        """
        if not TAG_RE.fullmatch(spec):
            raise ValueError("неподдерживаемое требование")
        tags = self.packument(name).get("dist-tags") or {}
        if spec not in tags:
            raise ValueError("неизвестный тег")
        return tags[spec]

    def resolve(self, name, spec):
        """Выбирает версию пакета, подходящую под требование.

        Документ пакета запрашивается, только если требование
        является диапазоном SemVer или тегом.

        Args:
            name: имя пакета.
            spec: диапазон версий npm либо тег (например, ``latest``).

        Returns:
            Строка с выбранной версией: наибольшая версия, подходящая
            под диапазон, либо версия тега из ``dist-tags``.

        Raises:
            ValueError: если требование не является диапазоном SemVer
                или тегом (ссылка на git, файл, алиас и т. п.).
            RepositoryError: если подходящей версии нет.
        """
        try:
            parse_range(spec)
        except ValueError:
            return self._resolve_tag(name, spec)
        versions = self.packument(name).get("versions") or {}
        found = max_satisfying(versions, spec)
        if found is None:
            raise RepositoryError(
                f"для пакета {name} нет версии, подходящей под '{spec}'"
            )
        return found

    def dependencies(self, name, version):
        """Возвращает прямые зависимости с выбранными версиями.

        Зависимости, чье требование не удается разобрать (например,
        ссылки на git), пропускаются, а причина записывается в
        ``warnings``.

        Args:
            name: имя пакета.
            version: точная версия пакета.

        Returns:
            Список ``Dependency``: имя, выбранная версия и требование
            пакета ``name`` к этой зависимости.

        Raises:
            RepositoryError: если данные получить не удалось.
        """
        result = []
        declared = self.declared_dependencies(name, version)
        for dep, spec in declared.items():
            try:
                result.append(Dependency(dep, self.resolve(dep, spec), spec))
            except ValueError:
                self.warnings.append(
                    f"пропущена зависимость {dep} пакета {name}@{version}: "
                    f"неподдерживаемое требование '{spec}'"
                )
        return result
