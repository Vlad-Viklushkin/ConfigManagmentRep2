"""Тесты графа: BFS, циклы (этап 3), порядок загрузки (этап 4)."""

import string
import unittest

from depviz.cycles import find_cycles
from depviz.filerepo import FileRepository, parse_packages
from depviz.graph import build_graph, load_order


def graph_of(text, root="A"):
    """Строит граф по тексту тестового репозитория.

    Args:
        text: описание графа в формате тестового репозитория.
        root: имя корневого пакета.

    Returns:
        Объект ``DependencyGraph``.
    """
    return build_graph(FileRepository(parse_packages(text)), root)


def letters(index):
    """Возвращает имя из больших латинских букв по номеру.

    Args:
        index: порядковый номер.

    Returns:
        Строка из букв A-Z, уникальная для каждого номера.
    """
    base = len(string.ascii_uppercase)
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, base)
        name = string.ascii_uppercase[rest] + name
    return name


class TestBuildGraph(unittest.TestCase):
    """Построение графа обходом в ширину."""

    def test_chain(self):
        """Цепочка зависимостей обходится по порядку."""
        graph = graph_of("A: B\nB: C\nC:")
        self.assertEqual(list(graph.versions), ["A", "B", "C"])
        self.assertEqual(graph.edges, {"A": ["B"], "B": ["C"], "C": []})

    def test_bfs_order(self):
        """Узлы обнаруживаются по уровням, а не в глубину."""
        graph = graph_of("A: B C\nB: D\nC: E\nD:\nE:")
        self.assertEqual(list(graph.versions), ["A", "B", "C", "D", "E"])

    def test_diamond_has_single_node(self):
        """Общая зависимость попадает в граф один раз."""
        graph = graph_of("A: B C\nB: D\nC: D\nD:")
        self.assertEqual(list(graph.versions), ["A", "B", "C", "D"])
        self.assertEqual(graph.edge_count(), 4)

    def test_unreachable_packages_are_ignored(self):
        """Пакеты, недостижимые из корня, не включаются в граф."""
        graph = graph_of("A: B\nB:\nX: Y\nY:")
        self.assertEqual(list(graph.versions), ["A", "B"])

    def test_root_without_dependencies(self):
        """Корень без зависимостей дает граф из одного узла."""
        graph = graph_of("A:")
        self.assertEqual(graph.edges, {"A": []})

    def test_root_is_other_package(self):
        """Корнем может быть любой пакет файла."""
        graph = graph_of("A: B\nB: C\nC:", root="B")
        self.assertEqual(list(graph.versions), ["B", "C"])

    def test_labels(self):
        """Подпись содержит версию, если она известна."""
        graph = graph_of("A:")
        self.assertEqual(graph.label("A"), "A")
        graph.versions["A"] = "1.0.0"
        self.assertEqual(graph.label("A"), "A@1.0.0")

    def test_long_chain_without_recursion(self):
        """Цепочка длиннее лимита рекурсии строится и анализируется."""
        size = 5000
        names = [letters(index) for index in range(size)]
        lines = [f"{a}: {b}" for a, b in zip(names, names[1:])]
        lines.append(f"{names[-1]}:")
        graph = graph_of("\n".join(lines), root=names[0])
        self.assertEqual(len(graph.versions), size)
        self.assertEqual(find_cycles(graph), [])


class TestCycles(unittest.TestCase):
    """Обработка циклических зависимостей."""

    def test_no_cycles(self):
        """В ациклическом графе циклов нет."""
        self.assertEqual(find_cycles(graph_of("A: B C\nB: C\nC:")), [])

    def test_simple_cycle(self):
        """Цикл из трех пакетов обнаруживается, обход завершается."""
        graph = graph_of("A: B\nB: C D\nC: A\nD:")
        self.assertEqual(list(graph.versions), ["A", "B", "C", "D"])
        self.assertEqual(find_cycles(graph), [["A", "B", "C"]])

    def test_self_loop(self):
        """Зависимость пакета от самого себя - цикл из одного узла."""
        graph = graph_of("A: A B\nB:")
        self.assertEqual(find_cycles(graph), [["A"]])
        self.assertEqual(graph.edges["A"], ["A", "B"])

    def test_two_separate_cycles(self):
        """Несколько независимых циклов перечисляются отдельно."""
        graph = graph_of("A: B C\nB: A\nC: D\nD: C")
        self.assertEqual(find_cycles(graph), [["A", "B"], ["C", "D"]])

    def test_cycle_not_through_root(self):
        """Цикл ниже корня тоже находится."""
        graph = graph_of("A: B\nB: C\nC: B")
        self.assertEqual(find_cycles(graph), [["B", "C"]])

    def test_nested_cycles_form_one_group(self):
        """Пересекающиеся циклы объединяются в одну группу."""
        graph = graph_of("A: B C\nB: A C\nC: A")
        self.assertEqual(find_cycles(graph), [["A", "B", "C"]])

    def test_duplicate_dependencies_collapse(self):
        """Повторы в списке зависимостей не создают лишних связей."""
        graph = graph_of("A: B B\nB:")
        self.assertEqual(graph.edges["A"], ["B"])


class TestLoadOrder(unittest.TestCase):
    """Порядок загрузки зависимостей."""

    def assert_valid_order(self, graph, order):
        """Проверяет, что зависимости идут раньше зависимых.

        Args:
            graph: объект ``DependencyGraph``.
            order: проверяемый порядок загрузки.
        """
        position = {name: index for index, name in enumerate(order)}
        self.assertEqual(sorted(order), sorted(graph.versions))
        cyclic = {name for cycle in find_cycles(graph) for name in cycle}
        for name, targets in graph.edges.items():
            for dep in targets:
                if name in cyclic and dep in cyclic:
                    continue
                self.assertLess(position[dep], position[name])

    def test_chain(self):
        """В цепочке зависимости загружаются с конца."""
        graph = graph_of("A: B\nB: C\nC:")
        self.assertEqual(load_order(graph), ["C", "B", "A"])

    def test_single_package(self):
        """Пакет без зависимостей загружается один."""
        self.assertEqual(load_order(graph_of("A:")), ["A"])

    def test_diamond(self):
        """Общая зависимость загружается один раз и раньше всех."""
        graph = graph_of("A: B C\nB: D\nC: D\nD:")
        self.assertEqual(load_order(graph), ["D", "B", "C", "A"])

    def test_declaration_order_is_kept(self):
        """Независимые зависимости идут в порядке объявления."""
        graph = graph_of("A: C B\nB:\nC:")
        self.assertEqual(load_order(graph), ["C", "B", "A"])

    def test_tree(self):
        """Сложный граф: порядок корректен и детерминирован."""
        graph = graph_of(
            "A: B C\nB: D E\nC: E F\nD: G\nE: G\nF:\nG:"
        )
        order = load_order(graph)
        self.assertEqual(order, ["G", "D", "E", "B", "F", "C", "A"])
        self.assert_valid_order(graph, order)

    def test_cycle_does_not_hang(self):
        """Цикл не приводит к зацикливанию, все пакеты присутствуют."""
        graph = graph_of("A: B\nB: C D\nC: A\nD:")
        order = load_order(graph)
        self.assertEqual(order, ["C", "D", "B", "A"])
        self.assert_valid_order(graph, order)

    def test_self_loop(self):
        """Зависимость от самого себя игнорируется."""
        self.assertEqual(
            load_order(graph_of("A: A B\nB:")), ["B", "A"]
        )

    def test_root_is_last(self):
        """Корневой пакет всегда загружается последним."""
        graph = graph_of("A: B C\nB: C\nC:")
        self.assertEqual(load_order(graph)[-1], "A")

    def test_long_chain_without_recursion(self):
        """Цепочка длиннее лимита рекурсии обрабатывается."""
        size = 5000
        names = [letters(index) for index in range(size)]
        lines = [f"{a}: {b}" for a, b in zip(names, names[1:])]
        lines.append(f"{names[-1]}:")
        graph = graph_of("\n".join(lines), root=names[0])
        self.assertEqual(load_order(graph), names[::-1])


if __name__ == "__main__":
    unittest.main()
