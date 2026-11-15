"""Выбор источника данных о пакетах по конфигурации."""

from depviz.filerepo import FileRepository
from depviz.npm import NpmRepository


def open_repository(config):
    """Создает репозиторий в соответствии с режимом работы.

    Args:
        config: объект ``Config``.

    Returns:
        ``FileRepository`` в тестовом режиме, иначе ``NpmRepository``.

    Raises:
        RepositoryError: если файл тестового репозитория некорректен.
    """
    if config.test_mode:
        return FileRepository.from_file(config.repository)
    return NpmRepository(config.repository)
