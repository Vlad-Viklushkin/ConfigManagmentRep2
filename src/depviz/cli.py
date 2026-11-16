"""Интерфейс командной строки."""

import argparse
import json
import os
import sys

from depviz import __version__
from depviz.config import load_config
from depviz.compare import compare_graph, comparison_lines, edge_lines
from depviz.compare import lock_edges, lock_versions, run_npm_lock
from depviz.cycles import cycle_edges, find_cycles
from depviz.d2 import to_d2
from depviz.errors import ConfigError, RenderError, RepositoryError
from depviz.exitcodes import EXIT_CONFIG_ERROR, EXIT_OK
from depviz.exitcodes import EXIT_RENDER_ERROR, EXIT_REPOSITORY_ERROR
from depviz.graph import build_graph, load_order
from depviz.repository import open_repository
from depviz.render import render_png, write_text
from depviz.report import cycle_lines, graph_lines, order_lines
from depviz.report import reverse_lines
from depviz.reverse import all_dependents, conflicts

DEFAULT_CONFIG = "config.toml"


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


def make_graph(config):
    """Создает репозиторий по конфигурации и строит граф.

    Args:
        config: объект ``Config``.

    Returns:
        Кортеж (репозиторий, граф).

    Raises:
        RepositoryError: если данные получить не удалось.
    """
    repository = open_repository(config)
    version = None if config.test_mode else config.version
    graph = build_graph(
        repository, config.package_name, version, config.version
    )
    return repository, graph


def print_warnings(repository, graph):
    """Выводит предупреждения репозитория и графа в stderr.

    Args:
        repository: репозиторий с атрибутом ``warnings``.
        graph: объект ``DependencyGraph``; для требований, которым
            выбранная версия не удовлетворяет, выводится предупреждение.
    """
    for warning in repository.warnings:
        print(f"Предупреждение: {warning}", file=sys.stderr)
    for owner, name, spec in conflicts(graph):
        print(
            f"Предупреждение: {owner} требует {name} {spec}, но в графе "
            f"выбрана версия {graph.versions[name]}",
            file=sys.stderr,
        )


def run_graph(config, stream):
    """Строит граф зависимостей и выводит его вместе с циклами.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        RepositoryError: если данные получить не удалось.
    """
    repository, graph = make_graph(config)
    print_lines(graph_lines(graph), stream)
    print_lines(cycle_lines(graph, find_cycles(graph)), stream)
    print_warnings(repository, graph)


def run_load_order(config, stream):
    """Выводит порядок загрузки зависимостей пакета.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        RepositoryError: если данные получить не удалось.
    """
    repository, graph = make_graph(config)
    print_lines(order_lines(graph, load_order(graph)), stream)
    cycles = find_cycles(graph)
    if cycles:
        print_lines(cycle_lines(graph, cycles), stream)
        print("Порядок внутри циклов выбран условно.", file=stream)
    print_warnings(repository, graph)


def run_compare(config, stream):
    """Сравнивает граф с результатом реального менеджера npm.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        ConfigError: если выбран тестовый режим.
        RepositoryError: если данные получить не удалось.
    """
    if config.test_mode:
        raise ConfigError(["mode: сравнение с npm требует test_mode = false"])
    repository, graph = make_graph(config)
    lock = run_npm_lock(config.package_name, config.version, config.repository)
    result = compare_graph(graph, lock_versions(lock))
    print_lines(comparison_lines(graph, result), stream)
    print_lines(edge_lines(graph, lock_edges(lock)), stream)
    print_warnings(repository, graph)


def run_reverse(config, stream):
    """Выводит обратные зависимости пакета ``target``.

    Args:
        config: объект ``Config`` с заданным ``target``.
        stream: поток вывода.

    Raises:
        ConfigError: если ``target`` не входит в граф.
        RepositoryError: если данные получить не удалось.
    """
    repository, graph = make_graph(config)
    if config.target not in graph.versions:
        raise ConfigError(
            [f"target: пакет {config.target} не входит в граф зависимостей"]
        )
    found = all_dependents(graph, config.target)
    print_lines(reverse_lines(graph, config.target, found), stream)
    print_warnings(repository, graph)


def d2_text(graph):
    """Формирует D2-описание графа с выделением циклов.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Текст на языке D2.
    """
    return to_d2(graph, cycle_edges(graph))


def run_d2(config, stream):
    """Выводит D2-описание графа на экран.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        RepositoryError: если данные получить не удалось.
    """
    repository, graph = make_graph(config)
    stream.write(d2_text(graph))
    print_warnings(repository, graph)


def run_image(config, stream):
    """Сохраняет D2-описание и PNG-изображение графа.

    D2-файл создается рядом с изображением и отличается расширением.

    Args:
        config: объект ``Config``.
        stream: поток вывода.

    Raises:
        RepositoryError: если данные получить не удалось.
        RenderError: если файлы создать не удалось.
    """
    repository, graph = make_graph(config)
    d2_path = os.path.splitext(config.output_file)[0] + ".d2"
    write_text(d2_path, d2_text(graph))
    render_png(d2_path, config.output_file)
    print(f"D2-описание сохранено: {d2_path}", file=stream)
    print(f"Изображение сохранено: {config.output_file}", file=stream)
    print_lines(cycle_lines(graph, find_cycles(graph)), stream)
    print_warnings(repository, graph)


HANDLERS = {
    "graph": run_graph,
    "load-order": run_load_order,
    "compare": run_compare,
    "d2": run_d2,
    "image": run_image,
    "reverse": run_reverse,
}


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
            HANDLERS[config.mode](config, sys.stdout)
    except ConfigError as exc:
        print_errors(exc.problems, sys.stderr)
        return EXIT_CONFIG_ERROR
    except RepositoryError as exc:
        print(f"Ошибка репозитория: {exc}", file=sys.stderr)
        return EXIT_REPOSITORY_ERROR
    except RenderError as exc:
        print(f"Ошибка визуализации: {exc}", file=sys.stderr)
        return EXIT_RENDER_ERROR
    return EXIT_OK
