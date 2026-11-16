"""Тесты обратных зависимостей и требований в графе."""

import unittest

from depviz.dependency import Dependency
from depviz.filerepo import FileRepository, parse_packages
from depviz.graph import build_graph
from depviz.reverse import all_dependents, conflicts, reverse_edges
from depviz.report import reverse_lines


def graph_of(text, root="A", root_spec=None):
    """Строит граф по тексту тестового репозитория.

    Args:
        text: описание графа.
        root: имя корневого пакета.
        root_spec: требование к версии корня.

    Returns:
        Объект ``DependencyGraph``.
    """
    repository = FileRepository(parse_packages(text))
    return build_graph(repository, root, None, root_spec)


class FakeRepository:
    """Репозиторий с версиями для проверки конфликтов."""

    def __init__(self, table):
        """Создает репозиторий.

        Args:
            table: словарь "имя -> список ``Dependency``".
        """
        self.table = table

    def dependencies(self, name, version=None):
        """Возвращает зависимости пакета.

        Args:
            name: имя пакета.
            version: не используется.

        Returns:
            Список ``Dependency``.
        """
        return self.table[name]


class TestGraphApi(unittest.TestCase):
    """Обратные связи и требования в ``DependencyGraph``."""

    def test_dependents(self):
        """Прямые зависимые - те, у кого пакет в списке зависимостей."""
        graph = graph_of("A: B C\nB: D\nC: D\nD:")
        self.assertEqual(graph.dependents("D"), ["B", "C"])
        self.assertEqual(graph.dependents("A"), [])

    def test_requirements_recorded_for_every_edge(self):
        """Требование запоминается и для уже известного пакета."""
        graph = graph_of("A: B C@^2.0.0\nB: C@~2.1.0\nC:")
        self.assertEqual(graph.requirement_from("A", "C"), "^2.0.0")
        self.assertEqual(graph.requirement_from("B", "C"), "~2.1.0")

    def test_requirement_is_strictest(self):
        """Требование узла - самое строгое из входящих."""
        graph = graph_of("A: B C@^2.0.0\nB: C@~2.1.0\nC:")
        self.assertEqual(graph.requirement("C"), "~2.1.0")

    def test_requirement_defaults_to_any(self):
        """Без явных требований показывается ``*``."""
        graph = graph_of("A: B\nB:")
        self.assertEqual(graph.requirement("B"), "*")

    def test_root_requirement_from_config(self):
        """Требование корня - версия из конфигурации."""
        graph = graph_of("A: B\nB:", root_spec="1.0.0")
        self.assertEqual(graph.requirement("A"), "1.0.0")

    def test_root_without_spec(self):
        """Если версия корня не передана, требование корня - ``*``."""
        self.assertEqual(graph_of("A:").requirement("A"), "*")

    def test_root_in_cycle_keeps_exact_spec(self):
        """Корень на цикле: точная версия строже требования цикла."""
        graph = graph_of("A: B\nB: A@^1.0.0", root_spec="1.2.3")
        self.assertEqual(graph.requirement("A"), "1.2.3")


class TestReverse(unittest.TestCase):
    """Функции модуля ``reverse``."""

    def test_reverse_edges(self):
        """Обратные связи покрывают все узлы графа."""
        graph = graph_of("A: B C\nB: C\nC:")
        self.assertEqual(
            reverse_edges(graph), {"A": [], "B": ["A"], "C": ["A", "B"]}
        )

    def test_all_dependents_bfs_order(self):
        """Сначала прямые зависимые, затем зависимые от них."""
        graph = graph_of("A: B C\nB: D\nC: D\nD: E\nE:")
        self.assertEqual(all_dependents(graph, "E"), ["D", "B", "C", "A"])

    def test_all_dependents_of_root(self):
        """У корня обратных зависимостей нет."""
        graph = graph_of("A: B\nB:")
        self.assertEqual(all_dependents(graph, "A"), [])

    def test_all_dependents_with_cycle(self):
        """Цикл не зацикливает обход; пакет цикла зависит от себя."""
        graph = graph_of("A: B\nB: C\nC: A")
        self.assertEqual(all_dependents(graph, "C"), ["B", "A", "C"])

    def test_self_loop(self):
        """Пакет, зависящий от себя, входит в свои зависимые."""
        graph = graph_of("A: A B\nB:")
        self.assertEqual(all_dependents(graph, "B"), ["A"])
        self.assertEqual(all_dependents(graph, "A"), ["A"])

    def test_long_chain_without_recursion(self):
        """Цепочка длиннее лимита рекурсии обрабатывается."""
        size = 5000
        names = [f"N{i}" for i in range(size)]
        table = {
            name: [Dependency(nxt, None, "*")]
            for name, nxt in zip(names, names[1:])
        }
        table[names[-1]] = []
        graph = build_graph(FakeRepository(table), names[0])
        self.assertEqual(len(all_dependents(graph, names[-1])), size - 1)


class TestReverseLines(unittest.TestCase):
    """Текстовый отчет об обратных зависимостях."""

    def test_report(self):
        """Отчет содержит требования и самое строгое из них."""
        graph = graph_of("A: B C@^2.0.0\nB: C@~2.1.0\nC:")
        lines = reverse_lines(graph, "C", all_dependents(graph, "C"))
        self.assertEqual(
            lines,
            [
                "Обратные зависимости C в графе A: прямых 2, всего 2",
                "  A -> C (требует ^2.0.0)",
                "  B -> C (требует ~2.1.0)",
                "Все зависимые (по уровням обхода): A, B",
                "Самое строгое требование: ~2.1.0",
            ],
        )


class TestConflicts(unittest.TestCase):
    """Требования, которым выбранная версия не удовлетворяет."""

    def table(self, version, spec):
        """Строит граф A -> B (^1.0.0 по версии), A -> C -> B (spec).

        Args:
            version: выбранная версия пакета B.
            spec: требование пакета C к B.

        Returns:
            Объект ``DependencyGraph``.
        """
        return build_graph(
            FakeRepository(
                {
                    "A": [
                        Dependency("B", version, "^1.0.0"),
                        Dependency("C", "1.0.0", "*"),
                    ],
                    "B": [],
                    "C": [Dependency("B", version, spec)],
                }
            ),
            "A",
        )

    def test_conflict_found(self):
        """Версия 1.5.0 не подходит под ~1.2.0."""
        graph = self.table("1.5.0", "~1.2.0")
        self.assertEqual(conflicts(graph), [("C", "B", "~1.2.0")])

    def test_no_conflict(self):
        """Если версия подходит всем, конфликтов нет."""
        self.assertEqual(conflicts(self.table("1.2.5", "~1.2.0")), [])

    def test_tags_and_unknown_versions_ignored(self):
        """Теги и неизвестные версии не считаются конфликтом."""
        self.assertEqual(conflicts(self.table("1.5.0", "latest")), [])
        self.assertEqual(conflicts(graph_of("A: B@^1.0.0\nB:")), [])


if __name__ == "__main__":
    unittest.main()
