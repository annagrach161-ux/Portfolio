"""Двойной щелчок по этому файлу запускает «Писательскую студию» без окна терминала.

Файл с расширением .pyw Windows открывает через pythonw — Python без чёрного окна.
Вся логика запуска — в launcher.py.
"""
import sys

import launcher

sys.exit(launcher.main())
