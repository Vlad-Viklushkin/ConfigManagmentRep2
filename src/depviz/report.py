"""Текстовое представление результатов для вывода на экран."""

NO_DEPENDENCIES = "(нет зависимостей)"


def graph_lines(graph):
    """Формирует строки с описанием графа зависимостей.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Список строк: заголовок и по одной строке на каждый пакет.
    """
    lines = [
        f"Граф зависимостей {graph.label(graph.root)}: "
        f"пакетов {len(graph.versions)}, связей {graph.edge_count()}"
    ]
    for name in graph.versions:
        targets = ", ".join(graph.label(dep) for dep in graph.edges[name])
        lines.append(f"{graph.label(name)} -> {targets or NO_DEPENDENCIES}")
    return lines


def cycle_lines(graph, cycles):
    """Формирует строки с описанием циклических зависимостей.

    Args:
        graph: объект ``DependencyGraph``.
        cycles: результат ``find_cycles``.

    Returns:
        Список строк.
    """
    if not cycles:
        return ["Циклические зависимости: нет"]
    lines = [f"Циклические зависимости ({len(cycles)}):"]
    for cycle in cycles:
        lines.append("  " + ", ".join(graph.label(name) for name in cycle))
    return lines


def order_lines(graph, order):
    """Формирует строки с порядком загрузки.

    Args:
        graph: объект ``DependencyGraph``.
        order: результат ``load_order``.

    Returns:
        Список строк: заголовок и нумерованный список пакетов.
    """
    lines = [
        f"Порядок загрузки для {graph.label(graph.root)} "
        "(зависимости раньше зависимых):"
    ]
    for number, name in enumerate(order, start=1):
        suffix = " (корень)" if name == graph.root else ""
        lines.append(f"{number:>3}. {graph.label(name)}{suffix}")
    return lines
