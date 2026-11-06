"""Разовые фиксы ruff: raise from, unused vars, undefined name."""

from __future__ import annotations

from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"


def patch(rel: str, old: str, new: str) -> None:
    path = BACKEND / rel
    text = path.read_text(encoding="utf-8")
    if old in text:
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"patched {rel}")
    else:
        print(f"NOT FOUND in {rel}: {old[:60]!r}")


patch("src/calsnap/api/bff.py",
      'raise HTTPException(status_code=401, detail="invalid init data")',
      'raise HTTPException(status_code=401,\n'
      '                            detail="invalid init data") from None')

patch("src/calsnap/api/bff.py",
      'raise HTTPException(status_code=409,\n'
      '                                detail="TON rail is not configured")',
      'raise HTTPException(status_code=409,\n'
      '                                detail="TON rail is not configured") from None')

patch("src/calsnap/api/bff.py",
      'raise HTTPException(status_code=422,\n'
      '                                detail=f"cannot parse text: {exc}")',
      'raise HTTPException(status_code=422,\n'
      '                                detail=f"cannot parse text: {exc}") from exc')

patch("src/calsnap/bot/webappauth.py",
      'raise InitDataError("user_missing")',
      'raise InitDataError("user_missing") from None')

patch("src/calsnap/bot/meal_handlers.py",
      'meal_id = await _save_product_meal(repo, call.from_user.id,\n'
      '                                               product, grams)',
      'await _save_product_meal(repo, call.from_user.id,\n'
      '                                            product, grams)')

patch("src/calsnap/db/repository.py",
      'user = await self.get_or_create_user(user_id)\n'
      '        await self.set_profile(user_id, **fields)',
      'await self.set_profile(user_id, **fields)\n'
      '        user = await self.get_or_create_user(user_id)')

patch("tests/test_format.py",
      'total = 28 * 4 + 26 * 9 + 74 * 4  # 642\n',
      '# 28*4 + 26*9 + 74*4 = 642 ккал\n')

patch("tests/pytest/test_dialogs.py",
      'from aiogram.methods.base import TelegramMethod',
      'from aiogram.methods.base import TelegramMethod  # noqa: F401')

patch("migrations/versions/de5dfe480d10_initial_schema.py",
      'Revision ID: de5dfe480d10\n',
      'Revision ID: de5dfe480d10\n')
