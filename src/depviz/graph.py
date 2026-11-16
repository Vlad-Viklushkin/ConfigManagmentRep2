"""Граф зависимостей и его построение обходом в ширину (BFS)."""

from collections import deque
from dataclasses import dataclass


@dataclass
class DependencyGraph:
    """Граф зависимостей пакета.

    Каждому имени пакета соответствует один узел и одна версия: та,
    которая была выбрана при первом обнаружении пакета обходом в ширину.

    Attributes:
        root: имя корневого пакета.
        versions: словарь "имя -> версия"; порядок ключей - порядок
            обнаружения узлов обходом в ширину. Для тестового
            репозитория версии равны ``None``.
        edges: словарь "имя -> список имен прямых зависимостей".
    """

    root: str
    versions: dict
    edges: dict

    def label(self, name):
        """Возвращает подпись узла.

        Args:
            name: имя пакета.

        Returns:
            ``имя@версия`` либо просто имя, если версии нет.
        """
        version = self.versions[name]
        return f"{name}@{version}" if version else name

    def edge_count(self):
        """Возвращает число связей (ребер) графа."""
        return sum(len(targets) for targets in self.edges.values())


def build_graph(repository, root, version=None):
    """Строит граф зависимостей обходом в ширину без рекурсии.

    Пакет, уже попавший в граф, повторно не обрабатывается, поэтому
    циклические зависимости не приводят к зацикливанию.

    Args:
        repository: объект с методом ``dependencies(name, version)``,
            возвращающим список пар (имя зависимости, версия).
        root: имя корневого пакета.
        version: версия корневого пакета.

    Returns:
        Объект ``DependencyGraph``.
    """
    graph = DependencyGraph(root, {root: version}, {})
    queue = deque([root])
    while queue:
        name = queue.popleft()
        found = repository.dependencies(name, graph.versions[name])
        graph.edges[name] = list(dict.fromkeys(dep for dep, _ in found))
        for dep, dep_version in found:
            if dep not in graph.versions:
                graph.versions[dep] = dep_version
                queue.append(dep)
    return graph


def load_order(graph):
    """Вычисляет порядок загрузки пакетов.

    Пакет идет после всех своих зависимостей (обратный порядок обхода
    в глубину); зависимости обходятся в порядке объявления. Обход
    итеративный. Обратная связь внутри цикла игнорируется, поэтому
    порядок внутри цикла выбран условно.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Список имен пакетов; корневой пакет - последний.
    """
    order = []
    started = {graph.root}
    stack = [(graph.root, iter(graph.edges[graph.root]))]
    while stack:
        name, neighbours = stack[-1]
        child = next(neighbours, None)
        if child is None:
            stack.pop()
            order.append(name)
        elif child not in started:
            started.add(child)
            stack.append((child, iter(graph.edges[child])))
    return order
