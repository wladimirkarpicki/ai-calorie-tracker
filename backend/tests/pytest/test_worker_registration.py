"""Тест регистрации задач worker-а.

Фиксирует баг: голосовые сообщения уходили в очередь arq, но
analyze_voice не была зарегистрирована в functions, и job терялся.
"""

from __future__ import annotations

import ast
from pathlib import Path


def _functions_from_source() -> list[str]:
    """Достаём имена из functions=[...] в worker_main.py."""
    source = Path(__file__).resolve().parents[2] / \
        "src" / "calsnap" / "worker_main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg != "functions":
                continue
            names = []
            for element in keyword.value.elts:
                if isinstance(element, ast.Name):
                    names.append(element.id)
            return names
    raise AssertionError("functions=[...] not found in worker_main.py")


def test_worker_functions_registered():
    names = _functions_from_source()
    # все три задачи, которые ставит бот в очередь
    assert "analyze_photo" in names, "фото не обрабатывается"
    assert "analyze_voice" in names, "голос не обрабатывается (баг)"
    assert "reconcile_job" in names, "сверка платежей не запускается"


def test_worker_imports_match_functions():
    source = Path(__file__).resolve().parents[2] / \
        "src" / "calsnap" / "worker_main.py"
    text = source.read_text(encoding="utf-8")
    for name in ("analyze_photo", "analyze_voice"):
        assert name in text, f"{name} не импортирован"
