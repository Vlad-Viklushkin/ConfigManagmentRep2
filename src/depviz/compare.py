"""Сравнение графа depviz с результатом реального менеджера npm.

npm строит дерево установки и записывает его в ``package-lock.json``.
Команда ``npm install --package-lock-only`` не скачивает пакеты и не
выполняет скриптов, поэтому подходит для сравнения.
"""

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass

from depviz.errors import RepositoryError

NPM_TIMEOUT_SECONDS = 300
NODE_MODULES = "node_modules/"
LOCK_NAME = "package-lock.json"
NPM_ARGS = (
    "install",
    "--package-lock-only",
    "--ignore-scripts",
    "--no-audit",
    "--no-fund",
)


@dataclass
class Comparison:
    """Результат сравнения наборов пакетов.

    Attributes:
        only_depviz: пакеты, найденные только depviz.
        only_npm: пакеты, найденные только npm.
        version_diffs: список (имя, версия depviz, версии npm) для
            пакетов, у которых версии различаются.
        depviz_count: число пакетов в графе depviz.
        npm_count: число различных имен пакетов в lock-файле npm.
    """

    only_depviz: list
    only_npm: list
    version_diffs: list
    depviz_count: int
    npm_count: int


def lock_versions(lock):
    """Извлекает установленные версии из package-lock.json.

    Args:
        lock: разобранное содержимое lock-файла (lockfileVersion 2+).

    Returns:
        Словарь "имя пакета -> множество установленных версий".

    Raises:
        RepositoryError: если в файле нет раздела packages.
    """
    packages = lock.get("packages")
    if not isinstance(packages, dict):
        raise RepositoryError(
            "в package-lock.json нет раздела packages (нужен npm 7+)"
        )
    result = {}
    for path, info in packages.items():
        if not path or not info.get("version"):
            continue
        name = info.get("name") or path.rsplit(NODE_MODULES, 1)[-1]
        result.setdefault(name, set()).add(info["version"])
    return result


def compare_graph(graph, installed):
    """Сравнивает граф depviz с набором пакетов, выбранных npm.

    Args:
        graph: объект ``DependencyGraph``.
        installed: результат ``lock_versions``.

    Returns:
        Объект ``Comparison``.
    """
    ours = set(graph.versions)
    theirs = set(installed)
    diffs = []
    for name in graph.versions:
        found = installed.get(name)
        if found is not None and found != {graph.versions[name]}:
            diffs.append((name, graph.versions[name], sorted(found)))
    return Comparison(
        sorted(ours - theirs),
        sorted(theirs - ours),
        diffs,
        len(ours),
        len(theirs),
    )


def comparison_lines(graph, result):
    """Формирует строки отчета о сравнении.

    Args:
        graph: объект ``DependencyGraph``.
        result: объект ``Comparison``.

    Returns:
        Список строк.
    """
    lines = [
        f"Сравнение с npm для {graph.label(graph.root)}",
        f"Пакетов: depviz={result.depviz_count}, npm={result.npm_count}",
        "Только в depviz: " + (", ".join(result.only_depviz) or "нет"),
        "Только в npm: " + (", ".join(result.only_npm) or "нет"),
    ]
    if not result.version_diffs:
        return lines + ["Различия версий: нет"]
    lines.append("Различия версий:")
    for name, ours, theirs in result.version_diffs:
        lines.append(f"  {name}: depviz={ours}, npm={', '.join(theirs)}")
    return lines


def _run_npm(command, workdir, runner):
    """Запускает npm и проверяет результат.

    Args:
        command: список аргументов команды.
        workdir: рабочий каталог.
        runner: функция запуска процессов (как ``subprocess.run``).

    Raises:
        RepositoryError: если npm не найден, завис или вернул ошибку.
    """
    try:
        result = runner(
            command,
            cwd=workdir,
            capture_output=True,
            text=True,
            check=False,
            timeout=NPM_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        raise RepositoryError("npm не найден: установите Node.js") from None
    except subprocess.TimeoutExpired:
        raise RepositoryError("npm не завершился вовремя") from None
    if result.returncode:
        raise RepositoryError(f"npm завершился с ошибкой: {result.stderr}")


def run_npm_lock(name, version, registry, runner=subprocess.run):
    """Просит npm построить дерево установки пакета.

    Args:
        name: имя пакета.
        version: точная версия пакета.
        registry: адрес реестра npm.
        runner: функция запуска процессов (подменяется в тестах).

    Returns:
        Разобранное содержимое package-lock.json.

    Raises:
        RepositoryError: если npm недоступен или завершился с ошибкой.
    """
    project = {"name": "depviz-compare", "version": "1.0.0", "private": True}
    with tempfile.TemporaryDirectory() as workdir:
        with open(
            os.path.join(workdir, "package.json"), "w", encoding="utf-8"
        ) as stream:
            json.dump(project, stream)
        command = ["npm", *NPM_ARGS, "--registry", registry]
        _run_npm(command + [f"{name}@{version}"], workdir, runner)
        lock_path = os.path.join(workdir, LOCK_NAME)
        try:
            with open(lock_path, encoding="utf-8") as stream:
                return json.load(stream)
        except (OSError, ValueError) as exc:
            raise RepositoryError(
                f"не удалось прочитать {LOCK_NAME}: {exc}"
            ) from None


def lock_edges(lock):
    """Извлекает связи "пакет -> зависимость" из package-lock.json.

    Args:
        lock: разобранное содержимое lock-файла (lockfileVersion 2+).

    Returns:
        Множество пар (имя пакета, имя зависимости); версии не
        различаются, корневой проект не учитывается.

    Raises:
        RepositoryError: если в файле нет раздела packages.
    """
    packages = lock.get("packages")
    if not isinstance(packages, dict):
        raise RepositoryError(
            "в package-lock.json нет раздела packages (нужен npm 7+)"
        )
    edges = set()
    for path, info in packages.items():
        if not path:
            continue
        name = info.get("name") or path.rsplit(NODE_MODULES, 1)[-1]
        for dep in info.get("dependencies") or {}:
            edges.add((name, dep))
    return edges


def edge_lines(graph, installed_edges):
    """Формирует строки сравнения связей графа со связями npm.

    Args:
        graph: объект ``DependencyGraph``.
        installed_edges: результат ``lock_edges``.

    Returns:
        Список строк.
    """
    ours = {
        (source, target)
        for source, targets in graph.edges.items()
        for target in targets
    }

    def show(pairs):
        """Форматирует набор связей одной строкой."""
        text = ", ".join(f"{a} -> {b}" for a, b in sorted(pairs))
        return text or "нет"

    return [
        f"Связей: depviz={len(ours)}, npm={len(installed_edges)}",
        "Связи только в depviz: " + show(ours - installed_edges),
        "Связи только в npm: " + show(installed_edges - ours),
    ]
