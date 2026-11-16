"""Обратные зависимости: какие пакеты графа требуют заданный пакет."""

from collections import deque

from depviz.semver import parse_range, parse_version, satisfies


def reverse_edges(graph):
    """Строит обратные связи графа.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Словарь "имя -> список пакетов, напрямую зависящих от него";
        порядок ключей - порядок обнаружения узлов.
    """
    reverse = {name: [] for name in graph.versions}
    for source, targets in graph.edges.items():
        for target in targets:
            reverse[target].append(source)
    return reverse


def all_dependents(graph, name):
    """Находит все прямые и косвенные обратные зависимости пакета.

    Обход в ширину по обратным связям без рекурсии. Если пакет лежит
    на цикле, он сам входит в результат.

    Args:
        graph: объект ``DependencyGraph``.
        name: имя пакета, который есть в графе.

    Returns:
        Список имен пакетов в порядке обхода: сначала прямые
        зависимые, затем зависимые от них и т. д.
    """
    reverse = reverse_edges(graph)
    found = []
    seen = set()
    queue = deque([name])
    while queue:
        for owner in reverse[queue.popleft()]:
            if owner not in seen:
                seen.add(owner)
                found.append(owner)
                queue.append(owner)
    return found


def _violates(version, spec):
    """Проверяет, что версия не подходит под требование.

    Args:
        version: выбранная версия (текст) либо ``None``.
        spec: требование к версии.

    Returns:
        ``True``, только если оба значения разобраны и версия не
        удовлетворяет требованию; теги и неизвестные версии - ``False``.
    """
    try:
        return not satisfies(parse_version(version), parse_range(spec))
    except (ValueError, TypeError):
        return False


def conflicts(graph):
    """Находит требования, которым выбранная версия не удовлетворяет.

    В графе для каждого пакета одна версия, а требования разных
    пакетов могут расходиться: реальный npm в этом случае поставит
    несколько версий.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Список кортежей (зависящий пакет, зависимость, требование).
    """
    return [
        (owner, name, spec)
        for (owner, name), spec in graph.requirements.items()
        if _violates(graph.versions[name], spec)
    ]
