"""Модели SQLAlchemy 2.0 (async). Соответствуют docs/07."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    lang: Mapped[str] = mapped_column(String(5), default="ru")
    tz: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sex: Mapped[str | None] = mapped_column(String(10))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    height_cm: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    activity: Mapped[str | None] = mapped_column(String(16))
    goal: Mapped[str | None] = mapped_column(String(16))
    norm_kcal: Mapped[int | None] = mapped_column(Integer)
    tariff: Mapped[str] = mapped_column(String(16), default="free")
    tariff_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_pd_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_photo_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    reminders_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_time: Mapped[str] = mapped_column(String(5), default="12:00")
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))

    meals: Mapped[list[Meal]] = relationship(back_populates="user",
                                               cascade="all, delete-orphan")


class Meal(Base):
    __tablename__ = "meals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    eaten_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    meal_type: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))          # photo|voice|text|barcode|manual
    photo_file_id: Mapped[str | None] = mapped_column(String(256))
    photo_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))          # recognized|corrected|manual|deleted
    kcal_min: Mapped[int | None] = mapped_column(Integer)
    kcal_max: Mapped[int | None] = mapped_column(Integer)
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    carbs_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    alcohol_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    model: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="meals")
    items: Mapped[list[MealItem]] = relationship(back_populates="meal",
                                                   cascade="all, delete-orphan")


class MealItem(Base):
    __tablename__ = "meal_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id", ondelete="CASCADE"))
    name_raw: Mapped[str] = mapped_column(String(160))
    name_matched: Mapped[str | None] = mapped_column(String(160))
    grams: Mapped[Decimal] = mapped_column(Numeric(8, 1))
    kcal_min: Mapped[int | None] = mapped_column(Integer)
    kcal_max: Mapped[int | None] = mapped_column(Integer)
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    carbs_g: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    correction_note: Mapped[str | None] = mapped_column(Text)

    meal: Mapped[Meal] = relationship(back_populates="items")


class DailyRollup(Base):
    __tablename__ = "daily_rollups"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    kcal: Mapped[int] = mapped_column(Integer, default=0)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(8, 1), default=0)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(8, 1), default=0)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(8, 1), default=0)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)


class Weight(Base):
    """Ежедневный вес: обратная связь для корректировки нормы."""

    __tablename__ = "weights"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    kg: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Event(Base):
    """События воронки (issue #11, docs/24): start, onboarding_complete,
    first_meal, paid. Спор бот vs приложение решается этими цифрами."""

    __tablename__ = "events"
    # Индекс из миграции b2c3d4e5f6a7: выборки воронки идут по
    # (user_id, name); без него в модели create_all и alembic расходятся.
    __table_args__ = (
        Index("ix_events_user_name", "user_id", "name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id",
                                                    ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(32))
    meta: Mapped[str | None] = mapped_column(String(128))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FoodRef(Base):
    __tablename__ = "food_ref"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(16))         # perekus|off|usda|custom
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    kcal_100g: Mapped[Decimal] = mapped_column(Numeric(8, 1))
    protein_100g: Mapped[Decimal] = mapped_column(Numeric(8, 1))
    fat_100g: Mapped[Decimal] = mapped_column(Numeric(8, 1))
    carbs_100g: Mapped[Decimal] = mapped_column(Numeric(8, 1))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Payment(Base):
    __tablename__ = "payments"
    # Один провайдерный charge = одна выдача Pro: уникальный индекс
    # закрывает гонку параллельных вебхуков на уровне БД (аудит H-4).
    __table_args__ = (
        Index("uq_payments_provider_charge_id", "provider_charge_id",
              unique=True),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(24))       # stars|ton|crypto_gateway
    sku: Mapped[str] = mapped_column(String(24))           # pro_month|pro_year
    amount_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="XTR")
    status: Mapped[str] = mapped_column(String(16))        # pending|paid|failed|refunded
    provider_charge_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    memo: Mapped[str | None] = mapped_column(String(64))    # TON: UUID комментарий
    chain_wallet: Mapped[str | None] = mapped_column(String(128))  # jetton-кошелёк
    chain_amount_units: Mapped[int | None] = mapped_column(BigInteger)  # элементарные единицы
    chain_master: Mapped[str | None] = mapped_column(String(128))  # allowlist
