"""Тесты получения данных из репозитория npm (этап 2)."""

import unittest

from depviz.dependency import Dependency
from depviz.errors import RepositoryError
from depviz.fetch import fetch_json
from depviz.npm import NpmRepository, read_dependencies
from fake_registry import packument, start_registry

DOCUMENT = packument(
    {
        "1.0.0": {},
        "2.0.0": {"left": "^1.0.0", "right": "~2.1.0"},
    }
)


class TestReadDependencies(unittest.TestCase):
    """Разбор поля dependencies."""

    def test_reads_mapping(self):
        """Корректное поле превращается в словарь."""
        manifest = {"dependencies": {"a": "^1.0.0"}}
        self.assertEqual(
            read_dependencies(manifest, "p", "1.0.0"), {"a": "^1.0.0"}
        )

    def test_missing_or_null_means_empty(self):
        """Отсутствующее и пустое поле означают отсутствие зависимостей."""
        for manifest in ({}, {"dependencies": None}):
            with self.subTest(manifest=manifest):
                self.assertEqual(read_dependencies(manifest, "p", "1"), {})

    def test_wrong_format(self):
        """Неверный формат поля вызывает RepositoryError."""
        for value in (["a"], "a", {"a": 1}, {1: "x"}):
            with self.subTest(value=value):
                with self.assertRaises(RepositoryError):
                    read_dependencies({"dependencies": value}, "p", "1")


class TestNpmRepository(unittest.TestCase):
    """Поведение NpmRepository с подставной функцией загрузки."""

    def make(self, document=DOCUMENT):
        """Создает репозиторий и список запрошенных адресов.

        Args:
            document: документ, возвращаемый подставной загрузкой.

        Returns:
            Кортеж (репозиторий, список запрошенных адресов).
        """
        calls = []

        def fake_fetch(url):
            """Запоминает адрес и возвращает документ."""
            calls.append(url)
            return document

        return NpmRepository("https://r.example/", fake_fetch), calls

    def test_direct_dependencies(self):
        """Возвращаются прямые зависимости нужной версии."""
        repo, _ = self.make()
        self.assertEqual(
            repo.declared_dependencies("pkg", "2.0.0"),
            {"left": "^1.0.0", "right": "~2.1.0"},
        )

    def test_no_dependencies(self):
        """У версии без зависимостей возвращается пустой словарь."""
        repo, _ = self.make()
        self.assertEqual(repo.declared_dependencies("pkg", "1.0.0"), {})

    def test_unknown_version(self):
        """Отсутствующая версия вызывает RepositoryError."""
        repo, _ = self.make()
        with self.assertRaises(RepositoryError) as ctx:
            repo.declared_dependencies("pkg", "9.9.9")
        self.assertIn("9.9.9", str(ctx.exception))

    def test_document_without_versions(self):
        """Документ без versions вызывает RepositoryError."""
        repo, _ = self.make({"name": "pkg"})
        with self.assertRaises(RepositoryError):
            repo.declared_dependencies("pkg", "1.0.0")

    def test_document_not_object(self):
        """Документ-не-объект вызывает RepositoryError."""
        repo, _ = self.make(["x"])
        with self.assertRaises(RepositoryError):
            repo.declared_dependencies("pkg", "1.0.0")

    def test_document_is_cached(self):
        """Повторный запрос того же пакета не обращается к сети."""
        repo, calls = self.make()
        repo.declared_dependencies("pkg", "1.0.0")
        repo.declared_dependencies("pkg", "2.0.0")
        self.assertEqual(calls, ["https://r.example/pkg"])

    def test_scoped_name_is_encoded(self):
        """Слеш в имени со scope кодируется в адресе."""
        repo, calls = self.make()
        repo.declared_dependencies("@babel/core", "1.0.0")
        self.assertEqual(calls, ["https://r.example/@babel%2Fcore"])


class TestResolve(unittest.TestCase):
    """Выбор версий и зависимости с версиями."""

    doc = packument(
        {
            "1.0.0": {},
            "1.4.0": {"dep": "^1.0.0", "ext": "git+https://x/y.git"},
            "2.0.0": {},
        },
        tags={"latest": "2.0.0", "next": "1.4.0"},
    )

    def make(self):
        """Создает репозиторий, отдающий doc для любого пакета.

        Returns:
            Объект ``NpmRepository``.
        """
        return NpmRepository("https://r.example", lambda url: self.doc)

    def test_resolve_range(self):
        """Диапазон разрешается в наибольшую подходящую версию."""
        self.assertEqual(self.make().resolve("p", "^1.0.0"), "1.4.0")

    def test_resolve_tag(self):
        """Тег из dist-tags разрешается в его версию."""
        self.assertEqual(self.make().resolve("p", "latest"), "2.0.0")
        self.assertEqual(self.make().resolve("p", "next"), "1.4.0")

    def test_resolve_no_match(self):
        """Если версии нет, возникает RepositoryError."""
        with self.assertRaises(RepositoryError):
            self.make().resolve("p", "^9.0.0")

    def test_resolve_unsupported_spec(self):
        """Требование не в формате SemVer вызывает ValueError."""
        for spec in ("github:user/repo", "file:../x", "npm:a@1", "x/y"):
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    self.make().resolve("p", spec)

    def test_unsupported_spec_does_not_hit_network(self):
        """Для ссылки документ пакета не запрашивается."""
        calls = []
        repo = NpmRepository("https://r.example", calls.append)
        with self.assertRaises(ValueError):
            repo.resolve("p", "git+https://x/y.git")
        self.assertEqual(calls, [])

    def test_resolve_unknown_tag(self):
        """Неизвестный тег вызывает ValueError."""
        with self.assertRaises(ValueError):
            self.make().resolve("p", "beta")

    def test_dependencies_skip_unsupported(self):
        """Неподдерживаемые зависимости пропускаются с предупреждением."""
        repo = self.make()
        self.assertEqual(
            repo.dependencies("p", "1.4.0"),
            [Dependency("dep", "1.4.0", "^1.0.0")],
        )
        self.assertEqual(len(repo.warnings), 1)
        self.assertIn("ext", repo.warnings[0])


class TestFetchJson(unittest.TestCase):
    """Загрузка JSON по HTTP с локальным сервером."""

    def test_success_and_headers(self):
        """Документ загружается, заголовки запроса заданы."""
        registry = start_registry(self, {"/pkg": DOCUMENT})
        self.assertEqual(fetch_json(registry.url + "/pkg"), DOCUMENT)
        headers = registry.requests[0][1]
        self.assertIn("application/json", headers["Accept"])
        self.assertTrue(headers["User-Agent"].startswith("depviz/"))

    def test_not_found(self):
        """Ответ 404 превращается в RepositoryError."""
        registry = start_registry(self, {})
        with self.assertRaises(RepositoryError) as ctx:
            fetch_json(registry.url + "/missing")
        self.assertIn("404", str(ctx.exception))

    def test_server_error(self):
        """Ответ 500 превращается в RepositoryError."""
        registry = start_registry(self, {"/x": (500, b"oops")})
        with self.assertRaises(RepositoryError) as ctx:
            fetch_json(registry.url + "/x")
        self.assertIn("500", str(ctx.exception))

    def test_invalid_json(self):
        """Ответ не в формате JSON превращается в RepositoryError."""
        registry = start_registry(self, {"/x": b"<html>"})
        with self.assertRaises(RepositoryError):
            fetch_json(registry.url + "/x")

    def test_connection_refused(self):
        """Недоступный сервер превращается в RepositoryError."""
        registry = start_registry(self, {})
        url = registry.url
        registry.stop()
        with self.assertRaises(RepositoryError) as ctx:
            fetch_json(url + "/x")
        self.assertIn("подключиться", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
