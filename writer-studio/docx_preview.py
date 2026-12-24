"""Создаёт PDF для просмотра DOCX, если на компьютере есть LibreOffice."""

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_PREVIEW_SIZE = 16 * 1024 * 1024


def find_libreoffice():
    executable = shutil.which('soffice') or shutil.which('libreoffice')
    if executable:
        return executable
    for root in (os.getenv('ProgramFiles'), os.getenv('ProgramFiles(x86)')):
        if root:
            candidate = Path(root) / 'LibreOffice' / 'program' / 'soffice.exe'
            if candidate.is_file():
                return str(candidate)
    mac = Path('/Applications/LibreOffice.app/Contents/MacOS/soffice')
    return str(mac) if mac.is_file() else None


def render_docx_preview(source_path):
    executable = find_libreoffice()
    if not executable:
        return None
    # Отдельный профиль не зависит от уже открытого окна LibreOffice.
    with TemporaryDirectory(prefix='writer-docx-preview-') as temporary_directory:
        work = Path(temporary_directory)
        local_source = work / 'chapter.docx'
        shutil.copyfile(source_path, local_source)
        try:
            result = subprocess.run(
                [executable, '-env:UserInstallation=' + (work / 'profile').as_uri(),
                 '--headless', '--convert-to', 'pdf:writer_pdf_Export',
                 '--outdir', str(work), str(local_source)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                timeout=35, check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            output = work / 'chapter.pdf'
            if result.returncode == 0 and output.is_file() and 0 < output.stat().st_size <= MAX_PREVIEW_SIZE:
                return output.read_bytes()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None
