"""Тесты сравнения с npm (этап 4)."""

import json
import os
import subprocess
import types
import unittest

from depviz import compare
from depviz.errors import RepositoryError
from depviz.filerepo import FileRepository, parse_packages
from depviz.graph import build_graph

EDGE_LOCK = {
    "packages": {
        "": {"dependencies": {"app": "1.0.0"}},
        "node_modules/app": {"dependencies": {"left": "^1", "right": "^2"}},
        "node_modules/left": {"version": "1.0.0"},
        "node_modules/right": {"dependencies": {"left": "^1"}},
        "node_modules/right/node_modules/left": {"dependencies": {"x": "1"}},
    }
}

LOCK = {
    "lockfileVersion": 3,
    "packages": {
        "": {"name": "depviz-compare", "dependencies": {"app": "1.0.0"}},
        "node_modules/app": {"version": "1.0.0"},
        "node_modules/left": {"version": "1.1.0"},
        "node_modules/app/node_modules/left": {"version": "1.0.0"},
        "node_modules/@s/pkg": {"version": "2.0.0"},
        "node_modules/alias": {"name": "real", "version": "3.0.0"},
        "node_modules/broken": {},
    },
}


def make_graph(versions, edges):
    """Создает граф с заданными версиями.

    Args:
        versions: словарь "имя -> версия".
        edges: словарь "имя -> список зависимостей".

    Returns:
        Объект ``DependencyGraph``.
    """
    graph = build_graph(FileRepository(parse_packages("A:")), "A")
    graph.versions = dict(versions)
    graph.edges = dict(edges)
    graph.root = next(iter(versions))
    return graph


class TestLockVersions(unittest.TestCase):
    """Чтение package-lock.json."""

    def test_collects_versions_by_name(self):
        """Версии группируются по имени, вложенные учитываются."""
        result = compare.lock_versions(LOCK)
        self.assertEqual(result["left"], {"1.0.0", "1.1.0"})
        self.assertEqual(result["app"], {"1.0.0"})
        self.assertEqual(result["@s/pkg"], {"2.0.0"})

    def test_alias_uses_real_name(self):
        """Для алиаса берется настоящее имя пакета."""
        self.assertIn("real", compare.lock_versions(LOCK))
        self.assertNotIn("alias", compare.lock_versions(LOCK))

    def test_root_and_versionless_skipped(self):
        """Корневой проект и записи без версии пропускаются."""
        result = compare.lock_versions(LOCK)
        self.assertNotIn("depviz-compare", result)
        self.assertNotIn("broken", result)

    def test_old_lock_format(self):
        """Lock-файл старого формата вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            compare.lock_versions({"dependencies": {}})


class TestCompareGraph(unittest.TestCase):
    """Сравнение графа с набором npm."""

    def test_identical(self):
        """Совпадающие наборы дают пустые различия."""
        graph = make_graph({"app": "1.0.0", "left": "1.1.0"}, {})
        result = compare.compare_graph(
            graph, {"app": {"1.0.0"}, "left": {"1.1.0"}}
        )
        self.assertEqual(
            (result.only_depviz, result.only_npm, result.version_diffs),
            ([], [], []),
        )
        self.assertEqual((result.depviz_count, result.npm_count), (2, 2))

    def test_differences(self):
        """Лишние пакеты и разные версии обнаруживаются."""
        versions = {"app": "1.0.0", "left": "1.1.0", "x": "1.0.0"}
        graph = make_graph(versions, {})
        installed = {
            "app": {"1.0.0"},
            "left": {"1.0.0", "1.1.0"},
            "fsevents": {"2.0.0"},
        }
        result = compare.compare_graph(graph, installed)
        self.assertEqual(result.only_depviz, ["x"])
        self.assertEqual(result.only_npm, ["fsevents"])
        self.assertEqual(
            result.version_diffs, [("left", "1.1.0", ["1.0.0", "1.1.0"])]
        )

    def test_report_lines(self):
        """Отчет содержит все разделы."""
        graph = make_graph({"app": "1.0.0", "x": "1.0.0"}, {})
        result = compare.compare_graph(graph, {"app": {"2.0.0"}})
        text = "\n".join(compare.comparison_lines(graph, result))
        self.assertIn("Сравнение с npm для app@1.0.0", text)
        self.assertIn("Только в depviz: x", text)
        self.assertIn("Только в npm: нет", text)
        self.assertIn("app: depviz=1.0.0, npm=2.0.0", text)

    def test_report_without_differences(self):
        """Если различий нет, отчет сообщает об этом."""
        graph = make_graph({"app": "1.0.0"}, {})
        result = compare.compare_graph(graph, {"app": {"1.0.0"}})
        lines = compare.comparison_lines(graph, result)
        self.assertEqual(lines[-1], "Различия версий: нет")


class TestEdges(unittest.TestCase):
    """Сравнение связей графа со связями npm."""

    def test_lock_edges(self):
        """Связи извлекаются по именам, корневой проект пропускается."""
        self.assertEqual(
            compare.lock_edges(EDGE_LOCK),
            {
                ("app", "left"),
                ("app", "right"),
                ("right", "left"),
                ("left", "x"),
            },
        )

    def test_old_lock_format(self):
        """Lock-файл старого формата вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            compare.lock_edges({})

    def test_edge_report(self):
        """Отчет перечисляет связи, найденные только одной стороной."""
        graph = make_graph(
            {"app": "1", "left": "1", "right": "2"},
            {"app": ["left", "right"], "left": [], "right": ["app"]},
        )
        lines = compare.edge_lines(graph, compare.lock_edges(EDGE_LOCK))
        self.assertEqual(lines[0], "Связей: depviz=3, npm=4")
        self.assertEqual(
            lines[1], "Связи только в depviz: right -> app"
        )
        self.assertEqual(
            lines[2],
            "Связи только в npm: left -> x, right -> left",
        )

    def test_edge_report_equal(self):
        """Если связи совпадают, отчет сообщает об этом."""
        graph = make_graph({"a": "1", "b": "1"}, {"a": ["b"], "b": []})
        lock = {"packages": {"node_modules/a": {"dependencies": {"b": "1"}}}}
        lines = compare.edge_lines(graph, compare.lock_edges(lock))
        self.assertEqual(lines[1:], [
            "Связи только в depviz: нет",
            "Связи только в npm: нет",
        ])


class TestRunNpmLock(unittest.TestCase):
    """Запуск npm через подставной runner."""

    def test_success(self):
        """npm вызывается с нужными аргументами, lock читается."""
        calls = []

        def runner(command, cwd, **kwargs):
            """Имитирует npm: записывает lock-файл в рабочий каталог."""
            calls.append((command, kwargs))
            self.assertTrue(
                os.path.exists(os.path.join(cwd, "package.json"))
            )
            lock_path = os.path.join(cwd, "package-lock.json")
            with open(lock_path, "w", encoding="utf-8") as out:
                json.dump(LOCK, out)
            return types.SimpleNamespace(returncode=0, stderr="")

        lock = compare.run_npm_lock(
            "app", "1.0.0", "https://r.example", runner
        )
        self.assertEqual(lock, LOCK)
        command = calls[0][0]
        self.assertEqual(command[0], "npm")
        self.assertIn("--package-lock-only", command)
        self.assertIn("--ignore-scripts", command)
        self.assertEqual(command[-1], "app@1.0.0")
        self.assertIn("https://r.example", command)

    def test_npm_missing(self):
        """Отсутствие npm превращается в понятную ошибку."""
        def runner(command, **kwargs):
            """Имитирует отсутствие программы."""
            raise FileNotFoundError(command[0])

        with self.assertRaises(RepositoryError) as ctx:
            compare.run_npm_lock("a", "1.0.0", "https://r", runner)
        self.assertIn("npm не найден", str(ctx.exception))

    def test_npm_failure(self):
        """Ненулевой код npm превращается в RepositoryError."""
        def runner(command, **kwargs):
            """Имитирует ошибку npm."""
            return types.SimpleNamespace(returncode=1, stderr="E404")

        with self.assertRaises(RepositoryError) as ctx:
            compare.run_npm_lock("a", "1.0.0", "https://r", runner)
        self.assertIn("E404", str(ctx.exception))

    def test_timeout(self):
        """Превышение времени ожидания превращается в RepositoryError."""
        def runner(command, **kwargs):
            """Имитирует зависание npm."""
            raise subprocess.TimeoutExpired(command, 1)

        with self.assertRaises(RepositoryError):
            compare.run_npm_lock("a", "1.0.0", "https://r", runner)

    def test_lock_not_created(self):
        """Если npm не создал lock-файл, возникает RepositoryError."""
        def runner(command, **kwargs):
            """Имитирует npm, не создавший файл."""
            return types.SimpleNamespace(returncode=0, stderr="")

        with self.assertRaises(RepositoryError):
            compare.run_npm_lock("a", "1.0.0", "https://r", runner)


if __name__ == "__main__":
    unittest.main()
