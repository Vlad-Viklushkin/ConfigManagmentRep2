"""Вспомогательные функции для тестов."""

import os
import tempfile

VALID_TOML = """\
package_name = "express"
repository = "https://registry.npmjs.org"
test_mode = false
version = "4.18.2"
output_file = "graph.png"
"""


def write_temp(testcase, text, suffix=".toml"):
    """Создает временный файл, удаляемый по окончании теста.

    Args:
        testcase: экземпляр ``unittest.TestCase``.
        text: содержимое файла.
        suffix: расширение файла.

    Returns:
        Путь к созданному файлу.
    """
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=suffix, delete=False, encoding="utf-8"
    )
    with handle:
        handle.write(text)
    testcase.addCleanup(os.remove, handle.name)
    return handle.name


def read_text(path):
    """Читает текстовый файл целиком.

    Args:
        path: путь к файлу.

    Returns:
        Содержимое файла.
    """
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def with_option(testcase, path, option):
    """Создает копию конфигурации с дополнительной строкой.

    Args:
        testcase: экземпляр ``unittest.TestCase``.
        path: путь к исходной конфигурации.
        option: строка TOML, добавляемая в конец (например, mode).

    Returns:
        Путь к временной копии конфигурации.
    """
    return write_temp(testcase, read_text(path) + option + "\n")
