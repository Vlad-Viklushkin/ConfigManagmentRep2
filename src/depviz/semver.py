"""Версии и диапазоны версий SemVer в нотации npm.

Поддержаны операторы ``^``, ``~``, ``>``, ``>=``, ``<``, ``<=``, ``=``,
x-диапазоны (``1.x``, ``1.2.*``), дефисные диапазоны (``1.2 - 2.3``),
объединения через ``||`` и правило prerelease-версий npm.
"""

import operator
import re
from dataclasses import dataclass

VERSION_RE = re.compile(
    r"(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
PARTIAL_RE = re.compile(
    r"[v=]*(?P<major>[xX*]|\d+)"
    r"(?:\.(?P<minor>[xX*]|\d+)"
    r"(?:\.(?P<patch>[xX*]|\d+)"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?"
    r"(?:\+[0-9A-Za-z.-]+)?)?)?"
)
OPERATOR_RE = re.compile(r"(\^|~>?|>=|<=|>|<|=)")
HYPHEN_RE = re.compile(r"(?P<low>\S+)\s+-\s+(?P<high>\S+)")
WILDCARDS = ("x", "X", "*")
OPERATORS = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=": operator.eq,
}
INVALID_RANGE = "недопустимый диапазон версий"


def _pre_key(identifier):
    """Ключ сравнения одного идентификатора prerelease.

    Args:
        identifier: идентификатор, например ``"beta"`` или ``"2"``.

    Returns:
        Кортеж, в котором числовые идентификаторы меньше буквенных.
    """
    if identifier.isdigit():
        return (0, int(identifier), "")
    return (1, 0, identifier)


@dataclass(frozen=True)
class Version:
    """Версия пакета.

    Attributes:
        major: старшая часть.
        minor: средняя часть.
        patch: младшая часть.
        pre: идентификаторы prerelease (пусто для обычных версий).
    """

    major: int
    minor: int
    patch: int
    pre: tuple = ()

    @property
    def core(self):
        """Кортеж (major, minor, patch)."""
        return (self.major, self.minor, self.patch)

    def sort_key(self):
        """Ключ сортировки по правилам SemVer.

        Returns:
            Кортеж; обычная версия старше prerelease той же версии.
        """
        pre = tuple(_pre_key(item) for item in self.pre)
        return (self.core, not self.pre, pre)


def parse_version(text):
    """Разбирает точную версию.

    Args:
        text: строка вида ``1.2.3``, ``1.0.0-beta.1`` или ``1.0.0+b5``.

    Returns:
        Объект ``Version``.

    Raises:
        ValueError: если строка не является версией SemVer.
    """
    match = VERSION_RE.fullmatch(text)
    if not match:
        raise ValueError("недопустимая версия")
    pre = match.group("pre")
    return Version(
        int(match.group("major")),
        int(match.group("minor")),
        int(match.group("patch")),
        tuple(pre.split(".")) if pre else (),
    )


@dataclass(frozen=True)
class Comparator:
    """Условие вида "версия <оператор> граница".

    Attributes:
        op: один из ``<``, ``<=``, ``>``, ``>=``, ``=``.
        version: граничная версия.
    """

    op: str
    version: Version

    def test(self, version):
        """Проверяет версию.

        Args:
            version: проверяемая версия.

        Returns:
            ``True``, если условие выполняется.
        """
        return OPERATORS[self.op](version.sort_key(), self.version.sort_key())


@dataclass(frozen=True)
class Partial:
    """Неполная версия; ``None`` означает "любое значение".

    Attributes:
        major: старшая часть или ``None``.
        minor: средняя часть или ``None``.
        patch: младшая часть или ``None``.
        pre: идентификаторы prerelease.
    """

    major: object
    minor: object
    patch: object
    pre: tuple = ()


def _number(text):
    """Переводит компонент версии в число.

    Args:
        text: цифры, ``x``, ``X``, ``*`` или ``None``.

    Returns:
        Число либо ``None`` для подстановочного знака.
    """
    if text is None or text in WILDCARDS:
        return None
    return int(text)


def parse_partial(text):
    """Разбирает неполную версию, например ``1``, ``1.2`` или ``1.x``.

    Args:
        text: строка с версией.

    Returns:
        Объект ``Partial``; после первого подстановочного компонента
        все следующие также считаются подстановочными.

    Raises:
        ValueError: если строка не является версией.
    """
    match = PARTIAL_RE.fullmatch(text)
    if not match:
        raise ValueError(INVALID_RANGE)
    parts = [
        _number(match.group(key)) for key in ("major", "minor", "patch")
    ]
    for index, value in enumerate(parts):
        if value is None:
            parts[index:] = [None] * len(parts[index:])
            break
    pre = match.group("pre")
    return Partial(*parts, tuple(pre.split(".")) if pre else ())


def _floor(partial):
    """Наименьшая версия, подходящая под неполную версию.

    Args:
        partial: объект ``Partial``.

    Returns:
        ``Version``, где пропущенные компоненты заменены нулями.
    """
    return Version(
        partial.major or 0,
        partial.minor or 0,
        partial.patch or 0,
        partial.pre,
    )


def _next_after(partial):
    """Первая версия после диапазона, заданного неполной версией.

    Args:
        partial: ``Partial`` без младшей или без средней части.

    Returns:
        ``Version``: следующий minor либо следующий major.
    """
    if partial.minor is None:
        return Version(partial.major + 1, 0, 0)
    return Version(partial.major, partial.minor + 1, 0)


def _bare(partial):
    """Условия для версии без оператора.

    Args:
        partial: объект ``Partial``.

    Returns:
        Список условий (пустой, если подходит любая версия).
    """
    if partial.major is None:
        return []
    low = _floor(partial)
    if partial.patch is None:
        return [Comparator(">=", low), Comparator("<", _next_after(partial))]
    return [Comparator("=", low)]


def _caret_upper(partial):
    """Верхняя граница (не включая) для оператора ``^``.

    Args:
        partial: ``Partial`` с заданной старшей частью.

    Returns:
        ``Version``: первая несовместимая версия.
    """
    if partial.major or partial.minor is None:
        return Version(partial.major + 1, 0, 0)
    if partial.minor or partial.patch is None:
        return Version(0, partial.minor + 1, 0)
    return Version(0, 0, partial.patch + 1)


def _caret(partial):
    """Условия для оператора ``^`` (совместимость по старшей части).

    Args:
        partial: объект ``Partial``.

    Returns:
        Список условий.
    """
    if partial.major is None:
        return []
    return [
        Comparator(">=", _floor(partial)),
        Comparator("<", _caret_upper(partial)),
    ]


def _tilde(partial):
    """Условия для оператора ``~`` (совместимость по средней части).

    Args:
        partial: объект ``Partial``.

    Returns:
        Список условий.
    """
    if partial.major is None:
        return []
    if partial.minor is None:
        upper = Version(partial.major + 1, 0, 0)
    else:
        upper = Version(partial.major, partial.minor + 1, 0)
    return [Comparator(">=", _floor(partial)), Comparator("<", upper)]


def _primitive(op, partial):
    """Условия для операторов ``>``, ``>=``, ``<``, ``<=``.

    Args:
        op: оператор сравнения.
        partial: объект ``Partial``.

    Returns:
        Список условий.

    Raises:
        ValueError: для сравнения с полностью неопределенной версией.
    """
    if partial.major is None:
        if op in (">=", "<="):
            return []
        raise ValueError(INVALID_RANGE)
    if op == ">=" or op == "<" or partial.patch is not None:
        return [Comparator(op, _floor(partial))]
    border = Comparator(">=" if op == ">" else "<", _next_after(partial))
    return [border]


def _hyphen(low_text, high_text):
    """Условия для дефисного диапазона ``a - b``.

    Args:
        low_text: нижняя граница (включительно).
        high_text: верхняя граница.

    Returns:
        Список условий.
    """
    low, high = parse_partial(low_text), parse_partial(high_text)
    result = [Comparator(">=", _floor(low))]
    if high.major is None:
        return result
    if high.patch is None:
        return result + [Comparator("<", _next_after(high))]
    return result + [Comparator("<=", _floor(high))]


def _token(token):
    """Разбирает один элемент диапазона: оператор и версию.

    Args:
        token: строка вроде ``^1.2.3`` или ``>=2``.

    Returns:
        Список условий.
    """
    match = OPERATOR_RE.match(token)
    op = match.group(1) if match else ""
    partial = parse_partial(token[len(op):])
    if op == "^":
        return _caret(partial)
    if op in ("~", "~>"):
        return _tilde(partial)
    if op in ("", "="):
        return _bare(partial)
    return _primitive(op, partial)


def _comparator_set(text):
    """Разбирает диапазон без ``||``.

    Args:
        text: например ``>=1.2.0 <2.0.0`` или ``1.2.3 - 2.3.4``.

    Returns:
        Список условий, которые должны выполняться одновременно.
    """
    text = text.strip()
    hyphen = HYPHEN_RE.fullmatch(text)
    if hyphen:
        return _hyphen(hyphen.group("low"), hyphen.group("high"))
    text = re.sub(r"(\^|~>?|>=|<=|>|<|=)\s+", r"\1", text)
    result = []
    for token in text.split():
        result += _token(token)
    return result


def parse_range(text):
    """Разбирает диапазон версий npm.

    Args:
        text: строка диапазона, например ``^1.2.3 || >=3``.

    Returns:
        Список наборов условий; версия подходит, если удовлетворяет
        всем условиям хотя бы одного набора.

    Raises:
        ValueError: если диапазон не удается разобрать.
    """
    return [_comparator_set(part) for part in text.split("||")]


def _set_matches(comparators, version):
    """Проверяет версию по одному набору условий.

    Args:
        comparators: список условий.
        version: проверяемая версия.

    Returns:
        ``True``, если все условия выполнены; версия prerelease
        допускается, только если сама граница - prerelease той же
        версии (правило npm).
    """
    if not all(item.test(version) for item in comparators):
        return False
    if not version.pre:
        return True
    return any(
        item.version.pre and item.version.core == version.core
        for item in comparators
    )


def satisfies(version, ranges):
    """Проверяет, подходит ли версия под диапазон.

    Args:
        version: объект ``Version``.
        ranges: результат ``parse_range``.

    Returns:
        ``True``, если версия удовлетворяет диапазону.
    """
    return any(_set_matches(item, version) for item in ranges)


def max_satisfying(candidates, range_text):
    """Выбирает наибольшую версию, подходящую под диапазон.

    Args:
        candidates: итерируемый набор строк с версиями; строки, не
            являющиеся версиями SemVer, пропускаются.
        range_text: диапазон версий npm.

    Returns:
        Строка с лучшей версией или ``None``, если подходящих нет.

    Raises:
        ValueError: если диапазон не удается разобрать.
    """
    ranges = parse_range(range_text)
    best = None
    for text in candidates:
        try:
            version = parse_version(text)
        except ValueError:
            continue
        if not satisfies(version, ranges):
            continue
        if best is None or version.sort_key() > best[0]:
            best = (version.sort_key(), text)
    return best[1] if best else None
