"""Описание прямой зависимости пакета."""

from typing import NamedTuple, Optional


class Dependency(NamedTuple):
    """Прямая зависимость пакета.

    Attributes:
        name: имя пакета-зависимости.
        version: выбранная версия (``None`` в тестовом репозитории).
        spec: требование зависящего пакета к версии, например ``^1.2.0``;
            ``*``, если требование не задано.
    """

    name: str
    version: Optional[str]
    spec: str
