"""Выбор самого строгого требования к версии пакета.

Строгость диапазона измеряется его шириной: расстоянием между нижней
и верхней границами, где версия кодируется числом
``(major * BASE + minor) * BASE + patch``. Точная версия имеет ширину 0,
``~1.2.0`` - ``BASE``, ``^1.2.0`` - около ``BASE ** 2``, диапазон без
верхней границы (``>=1``, ``*``) - бесконечность. Ширина объединения
(``||``) - сумма ширин. Самое строгое требование - с наименьшей шириной.
Метод не обращается к реестру, поэтому работает и в тестовом режиме.
"""

from depviz.semver import parse_range

BASE = 10**6
ANY_VERSION = "*"
INFINITE = float("inf")
LOWER_OPERATORS = (">", ">=")
UPPER_OPERATORS = ("<", "<=")


def normalize(spec):
    """Приводит требование к виду для показа пользователю.

    Args:
        spec: текст требования; пустая строка означает любую версию.

    Returns:
        Требование без пробелов по краям либо ``*`` для пустого.
    """
    return spec.strip() or ANY_VERSION


def _encode(version):
    """Кодирует версию числом, сохраняющим порядок.

    Args:
        version: объект ``Version``.

    Returns:
        Целое число для вычисления расстояний между версиями.
    """
    return (version.major * BASE + version.minor) * BASE + version.patch


def _set_width(comparators):
    """Считает ширину одного набора условий.

    Args:
        comparators: список ``Comparator``, выполняемых одновременно.

    Returns:
        Расстояние между границами (не меньше нуля) либо бесконечность.
    """
    low, high = 0, INFINITE
    for item in comparators:
        value = _encode(item.version)
        if item.op not in UPPER_OPERATORS:
            low = max(low, value)
        if item.op not in LOWER_OPERATORS:
            high = min(high, value)
    return max(high - low, 0)


def range_width(spec):
    """Вычисляет ширину диапазона версий.

    Args:
        spec: требование к версии, например ``^1.2.0``.

    Returns:
        Ширина диапазона; бесконечность, если диапазон не ограничен
        сверху или не является диапазоном SemVer (например, тег).
    """
    try:
        ranges = parse_range(spec)
    except ValueError:
        return INFINITE
    return sum(_set_width(item) for item in ranges)


def strictest(specs):
    """Выбирает самое строгое требование из набора.

    Args:
        specs: итерируемый набор текстов требований.

    Returns:
        Самое строгое требование (при равенстве - по алфавиту, чтобы
        результат не зависел от порядка) либо ``*``, если набор пуст.
    """
    unique = {normalize(spec) for spec in specs}
    if not unique:
        return ANY_VERSION
    return min(unique, key=lambda spec: (range_width(spec), spec))
