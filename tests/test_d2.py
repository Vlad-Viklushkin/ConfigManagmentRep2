"""Тесты D2-описания и создания изображения (этап 5)."""

import os
import subprocess
import tempfile
import types
import unittest

from depviz.cycles import cycle_edges
from depviz.d2 import quote, to_d2
from depviz.errors import RenderError
from depviz.filerepo import FileRepository, parse_packages
from depviz.graph import build_graph
from depviz.render import render_png, write_text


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


class TestQuote(unittest.TestCase):
    """Экранирование строк."""

    def test_plain(self):
        """Обычная строка заключается в кавычки."""
        self.assertEqual(quote("a@1.0.0"), '"a@1.0.0"')

    def test_newline(self):
        """Перевод строки записывается как ``\\n``."""
        self.assertEqual(quote("a\nb"), '"a\\nb"')

    def test_escapes(self):
        """Кавычки и обратная косая черта экранируются."""
        self.assertEqual(quote('a"b\\c'), '"a\\"b\\\\c"')


class TestToD2(unittest.TestCase):
    """Формирование текста D2."""

    def test_exact_text(self):
        """Текст графа-ромба совпадает с ожидаемым."""
        graph = graph_of("A: B C\nB: D\nC: D\nD:", root_spec="1.0.0")
        self.assertEqual(
            to_d2(graph),
            "\n".join(
                [
                    "direction: right",
                    "",
                    'n0: "A\\nтребование: 1.0.0" {',
                    '  style.fill: "#cfe8ff"',
                    "}",
                    'n1: "B\\nтребование: *"',
                    'n2: "C\\nтребование: *"',
                    'n3: "D\\nтребование: *"',
                    "",
                    "n0 -> n1",
                    "n0 -> n2",
                    "n1 -> n3",
                    "n2 -> n3",
                    "",
                ]
            ),
        )

    def test_labels_contain_versions(self):
        """Подписи содержат версии, идентификаторы - нет."""
        graph = graph_of("A: B\nB:")
        graph.versions = {"A": "1.0.0", "B": "2.0.0"}
        text = to_d2(graph)
        self.assertIn('n0: "A@1.0.0\\nтребование: *" {', text)
        self.assertIn('n1: "B@2.0.0\\nтребование: *"', text)

    def test_special_characters_in_names(self):
        """Имена со scope и точками не ломают идентификаторы."""
        graph = graph_of("A: B\nB:")
        graph.versions = {"@scope/a.b": "1.0.0", "x": "1.0.0"}
        graph.edges = {"@scope/a.b": ["x"], "x": []}
        graph.root = "@scope/a.b"
        text = to_d2(graph)
        self.assertIn('n0: "@scope/a.b@1.0.0\\nтребование: *" {', text)
        self.assertIn("n0 -> n1", text)

    def test_requirement_under_every_name(self):
        """Под именем каждого пакета есть требование к версии."""
        graph = graph_of("A: B@^1.0.0 C\nB:\nC:", root_spec="2.0.0")
        text = to_d2(graph)
        self.assertEqual(text.count("требование: "), 3)
        self.assertIn("требование: 2.0.0", text)
        self.assertIn("требование: ^1.0.0", text)

    def test_strictest_requirement_is_shown(self):
        """Из нескольких требований показано самое строгое."""
        graph = graph_of(
            "A: B@^1.0.0 C\nB: D@>=1.0.0\nC: D@~1.2.0\nD:", root_spec="1.0.0"
        )
        text = to_d2(graph)
        self.assertIn("требование: ~1.2.0", text)
        self.assertNotIn("требование: >=1.0.0", text)

    def test_cycle_edges_are_highlighted(self):
        """Связи цикла окрашены, остальные - нет."""
        graph = graph_of("A: B\nB: C D\nC: A\nD:")
        text = to_d2(graph, cycle_edges(graph))
        self.assertEqual(text.count("style.stroke"), 3)
        self.assertIn("n1 -> n3\n", text)

    def test_self_loop(self):
        """Зависимость от себя рисуется петлей и выделяется."""
        graph = graph_of("A: A\n")
        text = to_d2(graph, cycle_edges(graph))
        self.assertIn("n0 -> n0: {", text)

    def test_single_node(self):
        """Граф из одного узла не содержит связей."""
        text = to_d2(graph_of("A:"))
        self.assertNotIn("->", text)
        self.assertTrue(text.endswith("\n"))


class TestCycleEdges(unittest.TestCase):
    """Выделение связей на циклах."""

    def test_only_cycle_edges(self):
        """Связь, выходящая из цикла, в множество не входит."""
        graph = graph_of("A: B\nB: A C\nC:")
        self.assertEqual(cycle_edges(graph), {("A", "B"), ("B", "A")})

    def test_no_cycles(self):
        """В ациклическом графе множество пусто."""
        self.assertEqual(cycle_edges(graph_of("A: B\nB:")), set())

    def test_self_loop(self):
        """Петля - связь цикла."""
        self.assertEqual(cycle_edges(graph_of("A: A")), {("A", "A")})


class TestRenderPng(unittest.TestCase):
    """Вызов d2 для получения изображения."""

    def test_missing_d2(self):
        """Отсутствие d2 дает ошибку с подсказкой по установке."""
        with self.assertRaises(RenderError) as ctx:
            render_png("g.d2", "g.png", which=lambda name: None)
        self.assertIn("d2lang.com", str(ctx.exception))

    def test_success_command(self):
        """d2 вызывается с входным и выходным файлами."""
        calls = []

        def runner(command, **kwargs):
            """Запоминает команду и сообщает об успехе."""
            calls.append(command)
            return types.SimpleNamespace(returncode=0, stderr="")

        render_png("g.d2", "g.png", runner, lambda name: "/bin/d2")
        self.assertEqual(calls, [["/bin/d2", "g.d2", "g.png"]])

    def test_failure(self):
        """Ненулевой код d2 превращается в RenderError."""
        def runner(command, **kwargs):
            """Имитирует ошибку d2."""
            return types.SimpleNamespace(returncode=1, stderr="bad syntax")

        with self.assertRaises(RenderError) as ctx:
            render_png("g.d2", "g.png", runner, lambda name: "d2")
        self.assertIn("bad syntax", str(ctx.exception))

    def test_timeout(self):
        """Превышение времени ожидания превращается в RenderError."""
        def runner(command, **kwargs):
            """Имитирует зависание d2."""
            raise subprocess.TimeoutExpired(command, 1)

        with self.assertRaises(RenderError):
            render_png("g.d2", "g.png", runner, lambda name: "d2")


class TestWriteText(unittest.TestCase):
    """Запись файла."""

    def test_writes_utf8(self):
        """Текст записывается в кодировке UTF-8."""
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "g.d2")
            write_text(path, "n0: \"Ы\"\n")
            with open(path, encoding="utf-8") as stream:
                self.assertEqual(stream.read(), "n0: \"Ы\"\n")

    def test_unwritable_path(self):
        """Недоступный путь превращается в RenderError."""
        with self.assertRaises(RenderError):
            write_text("/no/such/dir/g.d2", "x")


if __name__ == "__main__":
    unittest.main()
