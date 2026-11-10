"""Общий conftest async-тестов.

Один оверрайд, и только для песочницы: на Windows-сессиях DSH штатный
tmp_path_factory смотрит в системный temp, куда дочернему процессу
запрещено писать (os.mkdir -> WinError 5), и 10 тестов падали на
setup. Переменная CALSNAP_SANDBOX_TMP_DIR указывает на корень внутри
проекта (само существование корня обеспечивает инструмент, не python;
per-test каталог фикстура создаёт и чистит сама). Без переменной
поведение ровно как у встроенной фикстуры pytest: уникальный каталог
на тест. CI и обычные прогоны переменную не задают.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from pathlib import Path

import pytest


def _slug(nodeid: str) -> str:
    """Стабильное имя каталога для nodeid (создаётся инструментом)."""
    clean = re.sub(r"[^0-9A-Za-z_.-]", "_", nodeid)[:80]
    return f"{clean}-{hashlib.sha1(nodeid.encode()).hexdigest()[:8]}"


@pytest.fixture
def tmp_path(tmp_path_factory, request):
    override = os.getenv("CALSNAP_SANDBOX_TMP_DIR")
    if override:
        per_test = Path(override) / _slug(request.node.nodeid)
        # Каталог создаём сами: в песочнице корень оверрайда лежит внутри
        # проекта (туда дочерний процесс писать может), а встроенный
        # tmp_path_factory смотрит в системный temp, который запрещён.
        per_test.mkdir(parents=True, exist_ok=True)
        # Изоляция tmp_path: содержимое прошлого запуска не течёт в тест.
        for entry in per_test.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
        return per_test
    return tmp_path_factory.mktemp(request.node.name)
