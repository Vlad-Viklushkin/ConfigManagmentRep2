"""Поиск циклических зависимостей (компоненты сильной связности)."""


class TarjanSearch:
    """Итеративный алгоритм Тарьяна без рекурсии.

    Attributes:
        components: найденные компоненты сильной связности.
    """

    def __init__(self, edges):
        """Создает обходчик.

        Args:
            edges: словарь "узел -> список соседей".
        """
        self._edges = edges
        self._index = {}
        self._low = {}
        self._stack = []
        self._on_stack = set()
        self.components = []

    def run(self, nodes):
        """Обходит граф, начиная с каждого непосещенного узла.

        Args:
            nodes: итерируемый набор узлов.

        Returns:
            Список компонент сильной связности.
        """
        for node in nodes:
            if node not in self._index:
                self._visit(node)
        return self.components

    def _enter(self, node):
        """Помечает узел посещенным.

        Args:
            node: узел графа.

        Returns:
            Итератор по соседям узла.
        """
        self._index[node] = self._low[node] = len(self._index)
        self._stack.append(node)
        self._on_stack.add(node)
        return iter(self._edges.get(node, ()))

    def _visit(self, start):
        """Обходит граф из узла с явным стеком вместо рекурсии.

        Args:
            start: начальный узел.
        """
        work = [(start, self._enter(start))]
        while work:
            node, neighbours = work[-1]
            child = next(neighbours, None)
            if child is None:
                work.pop()
                self._close(node, work)
            elif child not in self._index:
                work.append((child, self._enter(child)))
            elif child in self._on_stack:
                self._low[node] = min(self._low[node], self._index[child])

    def _close(self, node, work):
        """Завершает обработку узла и собирает компоненту.

        Args:
            node: завершенный узел.
            work: стек обхода (без узла ``node``).
        """
        if work:
            parent = work[-1][0]
            self._low[parent] = min(self._low[parent], self._low[node])
        if self._low[node] != self._index[node]:
            return
        component = []
        while not component or component[-1] != node:
            member = self._stack.pop()
            self._on_stack.discard(member)
            component.append(member)
        self.components.append(component)


def find_cycles(graph):
    """Находит группы пакетов, зависящих друг от друга по кругу.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Список циклов; каждый цикл - список имен пакетов в порядке
        обнаружения обходом в ширину. Пакет, зависящий от самого себя,
        образует цикл из одного элемента.
    """
    order = {name: index for index, name in enumerate(graph.versions)}
    cycles = []
    for component in TarjanSearch(graph.edges).run(graph.versions):
        if component[1:] or component[0] in graph.edges[component[0]]:
            cycles.append(sorted(component, key=order.get))
    return sorted(cycles, key=lambda cycle: order[cycle[0]])


def cycle_edges(graph):
    """Находит связи, лежащие на циклах.

    Args:
        graph: объект ``DependencyGraph``.

    Returns:
        Множество пар (источник, цель): обе вершины связи входят в один
        цикл, либо связь - зависимость пакета от самого себя.
    """
    group = {}
    for index, cycle in enumerate(find_cycles(graph)):
        for name in cycle:
            group[name] = index
    return {
        (source, target)
        for source, targets in graph.edges.items()
        for target in targets
        if source in group and group.get(target) == group[source]
    }
