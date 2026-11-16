"""Текстовое представление графа на языке диаграмм D2."""

ROOT_FILL = "#cfe8ff"
CYCLE_COLOR = "#d62728"
NODE_PREFIX = "n"
REQUIREMENT_PREFIX = "требование: "


def quote(text):
    """Заключает строку в двойные кавычки по правилам D2.

    Args:
        text: исходная строка; переводы строк становятся ``\\n``.

    Returns:
        Строка в кавычках с экранированными ``\\`` и ``"``.
    """
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + escaped.replace("\n", "\\n") + '"'


def node_caption(graph, name):
    """Формирует подпись узла: имя пакета и под ним требование.

    Args:
        graph: объект ``DependencyGraph``.
        name: имя пакета.

    Returns:
        Две строки: ``имя@версия`` и самое строгое требование к версии
        пакета. Требование выводится всегда (``*``, если не задано).
    """
    requirement = graph.requirement(name)
    return f"{graph.label(name)}\n{REQUIREMENT_PREFIX}{requirement}"


def _node_lines(node_id, label, is_root):
    """Формирует описание узла.

    Args:
        node_id: идентификатор узла в D2.
        label: подпись узла.
        is_root: ``True`` для корневого пакета (выделяется заливкой).

    Returns:
        Список строк.
    """
    head = f"{node_id}: {quote(label)}"
    if not is_root:
        return [head]
    return [head + " {", f"  style.fill: {quote(ROOT_FILL)}", "}"]


def _edge_lines(source, target, on_cycle):
    """Формирует описание связи.

    Args:
        source: идентификатор исходного узла.
        target: идентификатор целевого узла.
        on_cycle: ``True``, если связь лежит на цикле (красная линия).

    Returns:
        Список строк.
    """
    head = f"{source} -> {target}"
    if not on_cycle:
        return [head]
    return [head + ": {", f"  style.stroke: {quote(CYCLE_COLOR)}", "}"]


def to_d2(graph, cyclic_edges=frozenset()):
    """Строит D2-описание графа зависимостей.

    Узлы получают короткие идентификаторы n0, n1, ... (имена пакетов
    содержат символы, значимые для D2). Подпись состоит из двух
    строк: ``имя@версия`` и самое строгое требование к версии пакета
    (``node_caption``). Стрелка идет от пакета к его зависимости.

    Args:
        graph: объект ``DependencyGraph``.
        cyclic_edges: множество связей на циклах (выделяются цветом).

    Returns:
        Текст на языке D2, оканчивающийся переводом строки.
    """
    ids = {
        name: f"{NODE_PREFIX}{index}"
        for index, name in enumerate(graph.versions)
    }
    lines = ["direction: right", ""]
    for name, node_id in ids.items():
        lines += _node_lines(
            node_id, node_caption(graph, name), name == graph.root
        )
    lines.append("")
    for source, targets in graph.edges.items():
        for target in targets:
            on_cycle = (source, target) in cyclic_edges
            lines += _edge_lines(ids[source], ids[target], on_cycle)
    return "\n".join(lines) + "\n"
