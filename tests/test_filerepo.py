"""Тесты тестового репозитория (файл описания графа)."""

import unittest

from depviz.errors import RepositoryError
from depviz.filerepo import FileRepository, parse_packages
from helpers import write_temp


class TestParsePackages(unittest.TestCase):
    """Разбор текста файла."""

    def test_basic(self):
        """Строки превращаются в словарь зависимостей."""
        packages = parse_packages("A: B C\nB: C\nC:\n")
        self.assertEqual(packages, {"A": ["B", "C"], "B": ["C"], "C": []})

    def test_blank_lines_comments_and_spaces(self):
        """Пустые строки, комментарии и лишние пробелы допустимы."""
        text = "# граф\n\n  A :  B   C \nB:\nC:\n"
        self.assertEqual(
            parse_packages(text), {"A": ["B", "C"], "B": [], "C": []}
        )

    def test_multi_letter_names(self):
        """Имена могут состоять из нескольких букв."""
        self.assertEqual(
            parse_packages("AB: CD\nCD:"), {"AB": ["CD"], "CD": []}
        )

    def test_duplicate_dependencies_removed(self):
        """Повторяющиеся зависимости объединяются."""
        self.assertEqual(parse_packages("A: B B\nB:")["A"], ["B"])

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
        """Возвращаются пары (имя, None)."""
        repo = FileRepository({"A": ["B"], "B": []})
        self.assertEqual(repo.dependencies("A"), [("B", None)])
        self.assertEqual(repo.dependencies("B", None), [])

    def test_unknown_package(self):
        """Неописанный пакет вызывает RepositoryError."""
        with self.assertRaises(RepositoryError):
            FileRepository({}).dependencies("Z")

    def test_from_file(self):
        """Репозиторий загружается из файла."""
        path = write_temp(self, "A: B\nB:\n", suffix=".txt")
        repo = FileRepository.from_file(path)
        self.assertEqual(repo.dependencies("A"), [("B", None)])
        self.assertEqual(repo.warnings, [])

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
