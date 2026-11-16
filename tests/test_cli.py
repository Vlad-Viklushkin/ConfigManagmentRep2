"""Тесты интерфейса командной строки."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from depviz import cli
from fake_registry import packument, start_registry
from helpers import VALID_TOML, read_text, with_option, write_temp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_main(*argv):
    """Запускает ``cli.main`` и перехватывает вывод.

    Args:
        *argv: аргументы командной строки.

    Returns:
        Кортеж (код завершения, stdout, stderr).
    """
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestMain(unittest.TestCase):
    """Поведение функции main."""

    def test_prints_all_parameters(self):
        """Все параметры выводятся в формате ключ-значение."""
        path = write_temp(self, VALID_TOML)
        code, out, err = run_main("--config", path, "--show-config")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(err, "")
        self.assertEqual(
            out.splitlines(),
            [
                'package_name = "express"',
                'repository = "https://registry.npmjs.org"',
                "test_mode = false",
                'version = "4.18.2"',
                'output_file = "graph.png"',
                'mode = "graph"',
            ],
        )

    def test_short_option(self):
        """Короткая опция -c работает так же, как --config."""
        path = write_temp(self, VALID_TOML)
        code, out, _ = run_main("-c", path, "--show-config")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("package_name", out)

    def test_config_error_exit_code(self):
        """Ошибка конфигурации: код 1, сообщение в stderr, stdout пуст."""
        path = write_temp(self, VALID_TOML.replace("4.18.2", "latest"))
        code, out, err = run_main("--config", path)
        self.assertEqual(code, cli.EXIT_CONFIG_ERROR)
        self.assertEqual(out, "")
        self.assertIn("Ошибка конфигурации", err)
        self.assertIn("version", err)

    def test_missing_config_file(self):
        """Отсутствующий файл конфигурации обрабатывается без traceback."""
        code, _, err = run_main("--config", "/no/such/file.toml")
        self.assertEqual(code, cli.EXIT_CONFIG_ERROR)
        self.assertIn("не найден", err)
        self.assertNotIn("Traceback", err)

    def test_unknown_argument(self):
        """Неизвестный аргумент завершает разбор с кодом 2."""
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["--bogus"])
        self.assertEqual(ctx.exception.code, 2)


def registry_config(testcase, registry_url, name="pkg", version="2.0.0"):
    """Создает файл конфигурации, указывающий на локальный реестр.

    Args:
        testcase: экземпляр ``unittest.TestCase``.
        registry_url: адрес реестра.
        name: имя пакета.
        version: версия пакета.

    Returns:
        Путь к файлу конфигурации.
    """
    text = (
        f'package_name = "{name}"\n'
        f'repository = "{registry_url}"\n'
        "test_mode = false\n"
        f'version = "{version}"\n'
        'output_file = "graph.png"\n'
    )
    return write_temp(testcase, text)


REGISTRY = {
    "/pkg": packument(
        {
            "1.0.0": {},
            "2.0.0": {"left": "^1.0.0", "right": "~2.1.0"},
            "3.0.0": {"left": "^1.0.0", "ext": "git+https://x/y.git"},
        }
    ),
    "/left": packument({"1.0.0": {}, "1.1.0": {"right": "^2.0.0"}}),
    "/right": packument(
        {"2.1.0": {"left": "^1.0.0"}, "2.1.5": {"left": "^1.0.0"}}
    ),
}


class TestGraphOutput(unittest.TestCase):
    """Вывод графа зависимостей (этап 3), реальный режим."""

    def test_transitive_graph_with_cycle(self):
        """Граф включает транзитивные зависимости и находит цикл."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url)
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(
            out.splitlines(),
            [
                "Граф зависимостей pkg@2.0.0: пакетов 3, связей 4",
                "pkg@2.0.0 -> left@1.1.0, right@2.1.5",
                "left@1.1.0 -> right@2.1.5",
                "right@2.1.5 -> left@1.1.0",
                "Циклические зависимости (1):",
                "  left@1.1.0, right@2.1.5",
            ],
        )

    def test_no_dependencies(self):
        """Пакет без зависимостей дает граф из одного узла."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url, version="1.0.0")
        code, out, _ = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("пакетов 1, связей 0", out)
        self.assertIn("pkg@1.0.0 -> (нет зависимостей)", out)

    def test_unsupported_dependency_warning(self):
        """Зависимость-ссылка пропускается с предупреждением в stderr."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url, version="3.0.0")
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK)
        self.assertNotIn("ext", out)
        self.assertIn("Предупреждение", err)
        self.assertIn("ext", err)

    def test_unknown_package(self):
        """Неизвестный пакет: код 3, сообщение в stderr."""
        registry = start_registry(self, {})
        path = registry_config(self, registry.url)
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertEqual(out, "")
        self.assertIn("Ошибка репозитория", err)
        self.assertIn("404", err)

    def test_unknown_version(self):
        """Неизвестная версия: код 3."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url, version="9.9.9")
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertIn("9.9.9", err)

    def test_unknown_transitive_dependency(self):
        """Недоступная транзитивная зависимость: код 3."""
        documents = dict(REGISTRY)
        del documents["/right"]
        registry = start_registry(self, documents)
        path = registry_config(self, registry.url)
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertIn("/right", err)

    def test_unreachable_repository(self):
        """Недоступный реестр: код 3 без traceback."""
        registry = start_registry(self, {})
        url = registry.url
        registry.stop()
        path = registry_config(self, url)
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertNotIn("Traceback", err)


class TestTestMode(unittest.TestCase):
    """Режим тестового репозитория (этап 3)."""

    def run_case(self, case):
        """Запускает пример из examples/test_cases.

        Args:
            case: имя каталога примера.

        Returns:
            Кортеж (код завершения, stdout, stderr).
        """
        return run_main("-c", f"examples/test_cases/{case}/config.toml")

    def test_chain(self):
        """Цепочка зависимостей."""
        code, out, _ = self.run_case("chain")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(
            out.splitlines(),
            [
                "Граф зависимостей A: пакетов 4, связей 3",
                "A -> B",
                "B -> C",
                "C -> D",
                "D -> (нет зависимостей)",
                "Циклические зависимости: нет",
            ],
        )

    def test_diamond(self):
        """Ромб: общий пакет учитывается один раз."""
        _, out, _ = self.run_case("diamond")
        self.assertIn("пакетов 4, связей 4", out)
        self.assertIn("Циклические зависимости: нет", out)

    def test_cycle(self):
        """Цикл обнаруживается, программа завершается."""
        code, out, _ = self.run_case("cycle")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("Циклические зависимости (1):", out)
        self.assertIn("  A, B, C", out)

    def test_self_loop(self):
        """Зависимость от самого себя."""
        _, out, _ = self.run_case("self_loop")
        self.assertIn("A -> A, B", out)
        self.assertIn("  A\n", out)

    def test_disconnected(self):
        """Недостижимые из корня пакеты в граф не попадают."""
        _, out, _ = self.run_case("disconnected")
        self.assertIn("пакетов 2, связей 1", out)
        self.assertNotIn("X", out)

    def test_root_missing_in_file(self):
        """Корневой пакет отсутствует в файле: код 3."""
        repo = write_temp(self, "B:\n", suffix=".txt")
        path = write_temp(
            self,
            f'package_name = "A"\nrepository = "{repo}"\n'
            'test_mode = true\nversion = "1.0.0"\n'
            'output_file = "g.png"\n',
        )
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertIn("не описан", err)

    def test_broken_repository_file(self):
        """Некорректный файл репозитория: код 3 с номером строки."""
        repo = write_temp(self, "A: B\n", suffix=".txt")
        path = write_temp(
            self,
            f'package_name = "A"\nrepository = "{repo}"\n'
            'test_mode = true\nversion = "1.0.0"\n'
            'output_file = "g.png"\n',
        )
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertIn("B", err)


class TestModes(unittest.TestCase):
    """Режимы load-order и compare (этап 4)."""

    def run_case(self, name):
        """Запускает пример из examples/test_cases.

        Args:
            name: путь вида ``каталог/файл`` без расширения.

        Returns:
            Кортеж (код завершения, stdout, stderr).
        """
        return run_main("-c", f"examples/test_cases/{name}.toml")

    def test_load_order_diamond(self):
        """Порядок загрузки ромба."""
        code, out, _ = self.run_case("diamond/order")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(
            out.splitlines(),
            [
                "Порядок загрузки для A (зависимости раньше зависимых):",
                "  1. D",
                "  2. B",
                "  3. C",
                "  4. A (корень)",
            ],
        )

    def test_load_order_with_cycle(self):
        """Для цикла выводится порядок и пояснение."""
        code, out, _ = self.run_case("cycle/order")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("  1. C", out)
        self.assertIn("Циклические зависимости (1):", out)
        self.assertIn("Порядок внутри циклов выбран условно.", out)

    def test_load_order_tree(self):
        """Порядок загрузки сложного графа."""
        _, out, _ = self.run_case("tree/order")
        lines = out.splitlines()[1:]
        names = [line.split(". ")[1].split()[0] for line in lines]
        self.assertEqual(names, list("GDEBFCA"))

    def test_load_order_real_mode(self):
        """Порядок загрузки для реестра с версиями."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url)
        path = with_option(self, path, 'mode = "load-order"')
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("  3. pkg@2.0.0 (корень)", out)

    def test_compare_requires_real_mode(self):
        """Сравнение с npm недоступно в тестовом режиме."""
        path = with_option(
            self, "examples/test_cases/chain/config.toml", 'mode = "compare"'
        )
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_CONFIG_ERROR)
        self.assertIn("test_mode", err)

    def test_compare_with_fake_npm(self):
        """Сравнение: отчет строится по lock-файлу подставного npm."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url)
        path = with_option(self, path, 'mode = "compare"')
        lock = {
            "packages": {
                "": {},
                "node_modules/pkg": {
                    "version": "2.0.0",
                    "dependencies": {"left": "^1", "right": "~2.1"},
                },
                "node_modules/left": {
                    "version": "1.1.0",
                    "dependencies": {"right": "^2"},
                },
                "node_modules/right": {
                    "version": "2.1.5",
                    "dependencies": {"left": "^1"},
                },
                "node_modules/extra": {"version": "1.0.0"},
            }
        }
        with mock.patch("depviz.cli.run_npm_lock", return_value=lock):
            code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("Пакетов: depviz=3, npm=4", out)
        self.assertIn("Только в npm: extra", out)
        self.assertIn("Различия версий: нет", out)
        self.assertIn("Связей: depviz=4, npm=4", out)
        self.assertIn("Связи только в npm: нет", out)

    def test_compare_npm_error(self):
        """Ошибка npm превращается в код 3."""
        registry = start_registry(self, REGISTRY)
        path = registry_config(self, registry.url)
        path = with_option(self, path, 'mode = "compare"')
        error = cli.RepositoryError("npm не найден")
        with mock.patch("depviz.cli.run_npm_lock", side_effect=error):
            code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_REPOSITORY_ERROR)
        self.assertIn("npm не найден", err)


class TestVisualization(unittest.TestCase):
    """Режимы d2 и image (этап 5)."""

    def test_d2_mode_prints_text(self):
        """Режим d2 выводит текст на языке D2."""
        code, out, _ = run_main("-c", "examples/test_cases/cycle/d2.toml")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertTrue(out.startswith("direction: right\n"))
        self.assertIn('n0: "A\\nтребование: 1.0.0" {', out)
        self.assertIn('n1: "B\\nтребование: *"', out)
        self.assertIn("n2 -> n0: {", out)

    def test_d2_mode_real_registry(self):
        """В реальном режиме подписи содержат версии."""
        registry = start_registry(self, REGISTRY)
        path = with_option(
            self, registry_config(self, registry.url), 'mode = "d2"'
        )
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn('"pkg@2.0.0\\nтребование: 2.0.0"', out)
        self.assertIn('"left@1.1.0\\nтребование: ^1.0.0"', out)

    def test_d2_mode_shows_strictest_requirement(self):
        """У пакета с двумя требованиями показано самое строгое."""
        registry = start_registry(self, REGISTRY)
        path = with_option(
            self, registry_config(self, registry.url), 'mode = "d2"'
        )
        _, out, _ = run_main("-c", path)
        self.assertIn('"right@2.1.5\\nтребование: ~2.1.0"', out)
        self.assertNotIn("требование: ^2.0.0", out)

    def test_image_mode_writes_files(self):
        """Режим image создает D2-файл и вызывает d2 для PNG."""
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "graph.png")
            text = read_text("examples/test_cases/diamond/config.toml")
            text = text.replace("diamond.png", png.replace("\\", "/"))
            path = write_temp(self, text + 'mode = "image"\n')
            with mock.patch("depviz.cli.render_png") as render:
                code, out, err = run_main("-c", path)
            self.assertEqual(code, cli.EXIT_OK, err)
            d2_path = os.path.join(directory, "graph.d2")
            render.assert_called_once_with(d2_path, png)
            self.assertIn("direction: right", read_text(d2_path))
            self.assertIn(png, out)
            self.assertIn("Циклические зависимости: нет", out)

    def test_image_mode_without_d2(self):
        """Если d2 не установлен, код 4 и подсказка по установке."""
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "graph.png")
            text = read_text("examples/test_cases/chain/config.toml")
            text = text.replace("chain.png", png.replace("\\", "/"))
            path = write_temp(self, text + 'mode = "image"\n')
            with mock.patch("depviz.render.shutil.which", return_value=None):
                code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_RENDER_ERROR)
        self.assertEqual(out, "")
        self.assertIn("Ошибка визуализации", err)
        self.assertIn("d2lang.com", err)

    def test_image_mode_d2_failure(self):
        """Ошибка d2 превращается в код 4."""
        error = cli.RenderError("d2 завершился с ошибкой: x")
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "graph.png")
            text = read_text("examples/test_cases/chain/config.toml")
            text = text.replace("chain.png", png.replace("\\", "/"))
            path = write_temp(self, text + 'mode = "image"\n')
            with mock.patch("depviz.cli.render_png", side_effect=error):
                code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_RENDER_ERROR)
        self.assertIn("Ошибка визуализации", err)


class TestFormatValue(unittest.TestCase):
    """Форматирование значений."""

    def test_formats(self):
        """Строки в кавычках, булевы в нижнем регистре."""
        self.assertEqual(cli.format_value("a"), '"a"')
        self.assertEqual(cli.format_value(True), "true")
        self.assertEqual(cli.format_value(False), "false")
        self.assertEqual(cli.format_value("ы"), '"ы"')


class TestEndToEnd(unittest.TestCase):
    """Запуск как отдельного процесса: python -m depviz."""

    def run_module(self, *args):
        """Запускает ``python -m depviz`` и возвращает результат.

        Args:
            *args: аргументы командной строки.

        Returns:
            Объект ``subprocess.CompletedProcess``.
        """
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        return subprocess.run(
            [sys.executable, "-m", "depviz", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=ROOT,
            check=False,
        )

    def test_default_config(self):
        """Конфигурация config.toml из корня репозитория валидна."""
        result = self.run_module("--show-config")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('package_name = "express"', result.stdout)

    def test_test_mode_example(self):
        """Пример для тестового режима валиден."""
        result = self.run_module(
            "-c", "examples/config_test_mode.toml", "--show-config"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("test_mode = true", result.stdout)

    def test_real_examples_are_valid(self):
        """Конфигурации реальных пакетов валидны."""
        for group in ("real", "compare", "image"):
            folder = os.path.join(ROOT, "examples", group)
            names = sorted(os.listdir(folder))
            self.assertTrue(names)
            for name in names:
                with self.subTest(group=group, name=name):
                    result = self.run_module(
                        "-c", f"examples/{group}/{name}", "--show-config"
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_invalid_examples_fail(self):
        """Все примеры из examples/invalid завершаются ошибкой."""
        folder = os.path.join(ROOT, "examples", "invalid")
        names = sorted(os.listdir(folder))
        self.assertTrue(names)
        for name in names:
            with self.subTest(name=name):
                result = self.run_module("-c", f"examples/invalid/{name}")
                self.assertEqual(result.returncode, cli.EXIT_CONFIG_ERROR)
                self.assertIn("Ошибка конфигурации", result.stderr)
                self.assertNotIn("Traceback", result.stderr)



class TestReverseMode(unittest.TestCase):
    """Режим reverse: обратные зависимости."""

    def test_test_mode(self):
        """Обратные зависимости пакета тестового репозитория."""
        path = with_option(
            self,
            "examples/test_cases/diamond/config.toml",
            'mode = "reverse"\ntarget = "D"',
        )
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(
            out.splitlines(),
            [
                "Обратные зависимости D в графе A: прямых 2, всего 3",
                "  B -> D (требует *)",
                "  C -> D (требует *)",
                "Все зависимые (по уровням обхода): B, C, A",
                "Самое строгое требование: *",
            ],
        )

    def test_real_registry(self):
        """Обратные зависимости с требованиями в реальном режиме."""
        registry = start_registry(self, REGISTRY)
        path = with_option(
            self,
            registry_config(self, registry.url),
            'mode = "reverse"\ntarget = "right"',
        )
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("pkg@2.0.0 -> right (требует ~2.1.0)", out)
        self.assertIn("left@1.1.0 -> right (требует ^2.0.0)", out)
        self.assertIn("Самое строгое требование: ~2.1.0", out)

    def test_root_has_no_dependents(self):
        """У корня нет прямых зависимых."""
        path = with_option(
            self,
            "examples/test_cases/chain/config.toml",
            'mode = "reverse"\ntarget = "A"',
        )
        code, out, _ = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("прямых 0, всего 0", out)
        self.assertIn("прямых зависимых нет", out)

    def test_target_outside_graph(self):
        """Пакет вне графа - ошибка конфигурации (код 1)."""
        path = with_option(
            self,
            "examples/test_cases/disconnected/config.toml",
            'mode = "reverse"\ntarget = "Y"',
        )
        code, out, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_CONFIG_ERROR)
        self.assertEqual(out, "")
        self.assertIn("не входит в граф", err)

    def test_missing_target(self):
        """Режим reverse без target - ошибка конфигурации."""
        path = with_option(
            self,
            "examples/test_cases/chain/config.toml",
            'mode = "reverse"',
        )
        code, _, err = run_main("-c", path)
        self.assertEqual(code, cli.EXIT_CONFIG_ERROR)
        self.assertIn("target", err)


if __name__ == "__main__":
    unittest.main()
