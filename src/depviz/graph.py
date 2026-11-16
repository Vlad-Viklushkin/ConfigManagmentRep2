"""Граф зависимостей и его построение обходом в ширину (BFS)."""

from collections import deque
from dataclasses import dataclass, field

from depviz.strict import ANY_VERSION, strictest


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
        requirements: словарь "(зависящий пакет, зависимость) ->
            требование к версии", например ``^1.2.0``.
        root_spec: требование к версии корневого пакета (версия из
            конфигурации) либо ``None``.
    """

    root: str
    versions: dict
    edges: dict
    requirements: dict = field(default_factory=dict)
    root_spec: object = None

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

    def dependents(self, name):
        """Возвращает обратные зависимости: кто напрямую требует пакет.

        Args:
            name: имя пакета.

        Returns:
            Список имен пакетов графа, у которых ``name`` - прямая
            зависимость, в порядке обнаружения обходом в ширину.
        """
        return [
            owner
            for owner, targets in self.edges.items()
            if name in targets
        ]

    def requirement_from(self, owner, name):
        """Возвращает требование пакета ``owner`` к версии ``name``.

        Args:
            owner: имя зависящего пакета.
            name: имя зависимости.

        Returns:
            Текст требования; ``*``, если оно не было задано.
        """
        return self.requirements.get((owner, name), ANY_VERSION)

    def requirement(self, name):
        """Возвращает самое строгое требование к версии пакета.

        Учитываются требования всех пакетов, зависящих от ``name``, а
        для корня - еще и версия из конфигурации.

        Args:
            name: имя пакета.

        Returns:
            Самое строгое требование (см. ``depviz.strict``); ``*``,
            если ни от кого требований нет.
        """
        specs = [self.requirement_from(o, name) for o in self.dependents(name)]
        if name == self.root and self.root_spec:
            specs.append(self.root_spec)
        return strictest(specs)


def build_graph(repository, root, version=None, root_spec=None):
    """Строит граф зависимостей обходом в ширину без рекурсии.

    Пакет, уже попавший в граф, повторно не обрабатывается, поэтому
    циклические зависимости не приводят к зацикливанию. Требования ко
    всем зависимостям запоминаются, в том числе у уже известных пакетов.

    Args:
        repository: объект с методом ``dependencies(name, version)``,
            возвращающим список ``Dependency``.
        root: имя корневого пакета.
        version: версия корневого пакета.
        root_spec: требование к версии корня (версия из конфигурации).

    Returns:
        Объект ``DependencyGraph``.
    """
    graph = DependencyGraph(root, {root: version}, {}, {}, root_spec)
    queue = deque([root])
    while queue:
        name = queue.popleft()
        found = repository.dependencies(name, graph.versions[name])
        graph.edges[name] = list(dict.fromkeys(dep.name for dep in found))
        for dep in found:
            graph.requirements[(name, dep.name)] = dep.spec
            if dep.name not in graph.versions:
                graph.versions[dep.name] = dep.version
                queue.append(dep.name)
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
