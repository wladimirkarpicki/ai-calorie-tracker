"""Зависимости FastAPI: сессия и репозиторий на каждый запрос."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import async_sessionmaker

from calsnap.db.repository import Repository


def repository_dependency(
    factory: async_sessionmaker,
):
    async def get_repo() -> AsyncIterator[Repository]:
        async with factory() as session:
            repo = Repository(session)
            try:
                yield repo
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    return get_repo
