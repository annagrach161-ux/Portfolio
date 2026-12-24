"""Собирает «Писательская студия.exe» — программу, которой не нужен установленный Python и Flask.

Запуск: двойной щелчок по «Собрать exe.bat» в папке tools или python tools/build_exe.py
Собирать нужно на Windows: .exe для Windows получается только там. Сборка занимает 1–3 минуты.

Готовый .exe появляется в этой же папке. Шаблоны, стили и демо-картинки упакованы внутрь него,
а база и загруженные картинки при запуске создаются рядом с .exe (папки instance и uploads).
Поэтому .exe можно скопировать на другой компьютер одним файлом — там он создаст свою базу с демо-данными.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = 'Писательская студия'
BUNDLE = ['templates', 'static', 'demo_files']  # папки, которые кладутся внутрь .exe


# Параметры PyInstaller. Все пути абсолютные: так
# сборка не зависит от того, откуда её запустили.
def pyinstaller_args(build_directory):
    build_directory = Path(build_directory)
    build_arguments = [
        str(ROOT / 'launcher.py'),
        '--onefile',  # один файл .exe
        '--windowed',  # без чёрного окна терминала
        '--noconfirm',
        '--name',
        'WriterStudio',  # латиницей — так надёжнее; ниже файл переименовывается
        '--icon',
        str(ROOT / 'static' / 'icon.ico'),
        '--paths',
        str(ROOT),
        '--paths',
        str(ROOT / 'vendor'),
        '--collect-all',
        'pypdf',
        '--collect-all',
        'pymupdf',
        '--distpath',
        str(build_directory / 'dist'),
        '--workpath',
        str(build_directory / 'build'),
        '--specpath',
        str(build_directory),
    ]
    for folder in BUNDLE:
        build_arguments += ['--add-data', f'{ROOT / folder}{os.pathsep}{folder}']
    return build_arguments


# Подготавливает необходимые ресурсы и запускает
# программу. При ошибке сообщает причину завершения.
def main():
    if sys.platform != 'win32':
        print('Собирать .exe нужно на Windows (например, в Parallels). Здесь .exe не получится.')
        return 1
    try:
        # Сборщик нужен только на Windows, не при обычном запуске сайта.
        import PyInstaller.__main__
    except ImportError:
        print('Не найден PyInstaller. Установите его командой:  python -m pip install pyinstaller')
        return 1

    executable_path = ROOT / f'{NAME}.exe'
    if executable_path.exists():
        try:
            executable_path.unlink()  # старая сборка
        except PermissionError:
            print(
                f'«{executable_path.name}» сейчас открыт. Закройте его окно и запустите сборку ещё раз.'
            )
            return 1

    build_directory = Path(tempfile.mkdtemp(prefix='writer_studio_build_'))
    try:
        PyInstaller.__main__.run(pyinstaller_args(build_directory))
        shutil.move(str(build_directory / 'dist' / 'WriterStudio.exe'), str(executable_path))
    finally:
        shutil.rmtree(build_directory, ignore_errors=True)
    print(f'\nГотово: «{executable_path.name}» лежит в папке {ROOT}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
