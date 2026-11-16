"""Запись D2-описания и получение PNG-изображения средствами D2."""

import shutil
import subprocess

from depviz.errors import RenderError

D2_COMMAND = "d2"
RENDER_TIMEOUT_SECONDS = 300
INSTALL_HINT = "curl -fsSL https://d2lang.com/install.sh | sh -s --"


def write_text(path, text):
    """Записывает текстовый файл.

    Args:
        path: путь к файлу.
        text: содержимое.

    Raises:
        RenderError: если файл записать не удалось.
    """
    try:
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as exc:
        raise RenderError(f"не удалось записать {path}: {exc}") from None


def render_png(d2_path, png_path, runner=subprocess.run, which=shutil.which):
    """Преобразует D2-файл в PNG программой ``d2``.

    Args:
        d2_path: путь к D2-файлу.
        png_path: путь к создаваемому изображению.
        runner: функция запуска процессов (подменяется в тестах).
        which: функция поиска программы в PATH (подменяется в тестах).

    Raises:
        RenderError: если ``d2`` не установлен, завис или вернул ошибку.
    """
    executable = which(D2_COMMAND)
    if not executable:
        raise RenderError(
            f"программа {D2_COMMAND} не найдена. Установка: {INSTALL_HINT}"
        )
    try:
        result = runner(
            [executable, d2_path, png_path],
            capture_output=True,
            text=True,
            check=False,
            timeout=RENDER_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise RenderError("d2 не завершился вовремя") from None
    if result.returncode:
        raise RenderError(f"d2 завершился с ошибкой: {result.stderr}")
