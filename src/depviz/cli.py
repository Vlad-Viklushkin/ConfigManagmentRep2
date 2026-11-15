"""Интерфейс командной строки."""

import argparse
import json
import sys

from depviz import __version__
from depviz.config import load_config
from depviz.cycles import find_cycles
from depviz.errors import ConfigError, RepositoryError
from depviz.graph import build_graph
from depviz.repository import open_repository
from depviz.report import cycle_lines, graph_lines

DEFAULT_CONFIG = "config.toml"
EXIT_OK = 0
EXIT_CONFIG_ERROR = 1
EXIT_REPOSITORY_ERROR = 3


def build_parser():
    """Создает разборщик аргументов командной строки.

    Returns:
        Настроенный ``argparse.ArgumentParser``.
    """
    parser = argparse.ArgumentParser(
        prog="depviz",
        description="Визуализатор графа зависимостей npm-пакетов.",
    )
    parser.add_argument(
        "-c",
        "--config",
        default=DEFAULT_CONFIG,
        help=f"путь к TOML-конфигурации (по умолчанию {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--show-config",
        action="store_true",
        help="вывести параметры конфигурации и завершить работу",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def format_value(value):
    """Форматирует значение параметра в TOML-стиле.

    Args:
        value: строка или булево значение.

    Returns:
        Строковое представление: строки в кавычках, булевы в нижнем
        регистре.
    """
    return json.dumps(value, ensure_ascii=False)


def print_config(config, stream):
    """Выводит все параметры в формате ключ-значение.

    Args:
        config: объект ``Config``.
        stream: поток вывода.
    """
    for key, value in config.as_pairs():
        print(f"{key} = {format_value(value)}", file=stream)


def print_errors(problems, stream):
    """Выводит список ошибок конфигурации.

    Args:
        problems: список текстовых описаний проблем.
        stream: поток вывода.
    """
    print("Ошибка конфигурации:", file=stream)
    for problem in problems:
        print(f"  - {problem}", file=stream)


def print_lines(lines, stream):
    """Выводит строки в поток.

    Args:
        lines: итерируемый набор строк.
        stream: поток вывода.
    """
    for line in lines:
        print(line, file=stream)


def run_graph(config, stream):
    """Строит граф зависимостей и выводит его вместе с циклами.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        RepositoryError: если данные получить не удалось.
    """
    repository = open_repository(config)
    version = None if config.test_mode else config.version
    graph = build_graph(repository, config.package_name, version)
    print_lines(graph_lines(graph), stream)
    print_lines(cycle_lines(graph, find_cycles(graph)), stream)
    for warning in repository.warnings:
        print(f"Предупреждение: {warning}", file=sys.stderr)


def main(argv=None):
    """Запускает приложение.

    Args:
        argv: список аргументов; по умолчанию берется из ``sys.argv``.

    Returns:
        Код завершения процесса.
    """
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.config)
        if args.show_config:
            print_config(config, sys.stdout)
        else:
            run_graph(config, sys.stdout)
    except ConfigError as exc:
        print_errors(exc.problems, sys.stderr)
        return EXIT_CONFIG_ERROR
    except RepositoryError as exc:
        print(f"Ошибка репозитория: {exc}", file=sys.stderr)
        return EXIT_REPOSITORY_ERROR
    return EXIT_OK
