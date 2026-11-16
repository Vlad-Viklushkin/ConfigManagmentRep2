"""Тесты тестового репозитория (файл описания графа)."""

import unittest

from depviz.dependency import Dependency
from depviz.errors import RepositoryError
from depviz.filerepo import FileRepository, parse_packages
from helpers import write_temp


def names(packages):
    """Оставляет в словаре только имена зависимостей.

    Args:
        packages: результат ``parse_packages``.

    Returns:
        Словарь "имя пакета -> список имен зависимостей".
    """
    return {
        name: [dep.name for dep in deps] for name, deps in packages.items()
    }


class TestParsePackages(unittest.TestCase):
    """Разбор текста файла."""

    def test_basic(self):
        """Строки превращаются в словарь зависимостей."""
        packages = parse_packages("A: B C\nB: C\nC:\n")
        self.assertEqual(
            names(packages), {"A": ["B", "C"], "B": ["C"], "C": []}
        )

    def test_blank_lines_comments_and_spaces(self):
        """Пустые строки, комментарии и лишние пробелы допустимы."""
        text = "# граф\n\n  A :  B   C \nB:\nC:\n"
        self.assertEqual(
            names(parse_packages(text)), {"A": ["B", "C"], "B": [], "C": []}
        )

    def test_multi_letter_names(self):
        """Имена могут состоять из нескольких букв."""
        self.assertEqual(
            names(parse_packages("AB: CD\nCD:")), {"AB": ["CD"], "CD": []}
        )

    def test_duplicate_dependencies_removed(self):
        """Повторяющиеся зависимости объединяются."""
        self.assertEqual(names(parse_packages("A: B B\nB:"))["A"], ["B"])

    def test_requirements(self):
        """Требование после @ запоминается, без него - ``*``."""
        packages = parse_packages("A: B@^1.0.0 C\nB:\nC:")
        self.assertEqual(
            packages["A"],
            [Dependency("B", None, "^1.0.0"), Dependency("C", None, "*")],
        )

    def test_range_with_operators(self):
        """В требовании допустимы операторы и диапазоны без пробелов."""
        packages = parse_packages("A: B@>=1.2.0\nB:")
        self.assertEqual(packages["A"][0].spec, ">=1.2.0")

    def test_invalid_requirement(self):
        """Требование, не являющееся диапазоном SemVer, - ошибка."""
        for text in ("A: B@^^^\nB:", "A: B@1.x.y\nB:"):
            with self.subTest(text=text):
                with self.assertRaises(RepositoryError) as ctx:
                    parse_packages(text, "f.txt")
                self.assertIn("f.txt:1", str(ctx.exception))
                self.assertIn("требование", str(ctx.exception))

    def test_syntax_errors(self):
        """Некорректные строки отклоняются с номером строки."""
        for text in ("A B", "a: B", "A: b", "A: B:C", ": B", "A-B: C"):
            with self.subTest(text=text):
                with self.assertRaises(RepositoryError) as ctx:
                    parse_packages(text, "f.txt")
                self.assertIn("f.txt:1", str(ctx.exception))

    def test_duplicate_definition(self):
        """Повторное описание пакета - ошибка."""
        with self.assertRaises(RepositoryError) as ctx:
            parse_packages("A:\nA:", "f.txt")
        self.assertIn("f.txt:2", str(ctx.exception))

    def test_undefined_dependency(self):
        """Ссылка на неописанный пакет - ошибка."""
        with self.assertRaises(RepositoryError) as ctx:
            parse_packages("A: B")
        self.assertIn("B", str(ctx.exception))


class TestFileRepository(unittest.TestCase):
    """Поведение FileRepository."""

    def test_dependencies(self):
        """Возвращаются ``Dependency`` без версии, с требованием."""
        repo = FileRepository(parse_packages("A: B@~1.0.0\nB:"))
        self.assertEqual(
            repo.dependencies("A"), [Dependency("B", None, "~1.0.0")]
        )
        self.assertEqual(repo.dependencies("B", None), [])

    def test_unknown_package(self):
        """Неописанный пакет вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            FileRepository({}).dependencies("Z")

    def test_from_file(self):
        """Репозиторий загружается из файла."""
        path = write_temp(self, "A: B\nB:\n", suffix=".txt")
        repo = FileRepository.from_file(path)
        self.assertEqual(
            repo.dependencies("A"), [Dependency("B", None, "*")]
        )
        self.assertEqual(repo.warnings, [])

    def test_dependents(self):
        """Обратные зависимости ищутся по всему файлу."""
        repo = FileRepository(
            parse_packages("A: C\nB: C\nC: D\nD:\nX: Y\nY:")
        )
        self.assertEqual(repo.dependents("C"), ["A", "B"])
        self.assertEqual(repo.dependents("A"), [])

    def test_dependents_unknown_package(self):
        """Неописанный пакет вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            FileRepository({}).dependents("Z")

    def test_missing_file(self):
        """Отсутствующий файл вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            FileRepository.from_file("/no/such/repo.txt")

    def test_invalid_file_content(self):
        """Ошибка синтаксиса в файле вызывает RepositoryError."""
        path = write_temp(self, "oops", suffix=".txt")
        with self.assertRaises(RepositoryError):
            FileRepository.from_file(path)


if __name__ == "__main__":
    unittest.main()
