"""Репозиторий: единая точка доступа к данным для бота и BFF.

Методы соответствуют контрактам handlers.py и api/bff.py. Время:
timestamptz в UTC, день пользователя считается в его таймзоне.
"""

from __future__ import annotations

# TTL ссылки на фото (0 = снимать сразу после анализа, предпочтение заказчика)
import os as _os
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from calsnap.core.digest import Digest, DigestError
from calsnap.core.export import ExportItem
from calsnap.core.limits import FREE_DAILY_LIMIT, PRO_FAIR_USE_DAILY
from calsnap.core.norm import Profile, daily_norm_kcal
from calsnap.core.top import top_dishes
from calsnap.core.weekly import DayFact, analyze_week, task_texts
from calsnap.core.weights import WeightPoint
from calsnap.db.models import (
    DailyRollup,
    Meal,
    MealItem,
    User,
    Weight,
)
from calsnap.db.rollup import MealRow, progress

PHOTO_TTL_HOURS = int(_os.getenv("PHOTO_TTL_HOURS", "0"))


@dataclass(frozen=True)
class QuotaView:
    used_today: int
    tariff: str


@dataclass(frozen=True)
class RecentMeal:
    """Приём из истории для быстрого повтора (бот и Mini App)."""

    meal_id: int
    title: str
    items_count: int
    kcal_mid: int
    day: str


class Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ---------- пользователи ----------

    async def get_or_create_user(self, user_id: int, lang: str = "ru",
                                 tz: str = "Europe/Moscow") -> User:
        user = await self.session.get(User, user_id)
        if user is None:
            user = User(id=user_id, lang=lang, tz=tz,
                        created_at=datetime.now(UTC))
            self.session.add(user)
            await self.session.flush()
        elif user.is_blocked:
            # 152-ФЗ: после /delete_me данные удалены, аккаунт обезличен.
            # Возврат пользователя = регистрация заново (аудит H-2: раньше
            # флаг игнорировался и дневник/профиль продолжали работать).
            self._reset_user(user, lang, tz)
        return user

    @staticmethod
    def _reset_user(user: User, lang: str, tz: str) -> None:
        """Обезличивание строки пользователя (платежи остаются как учёт)."""
        user.lang = lang
        user.tz = tz
        user.sex = None
        user.birth_year = None
        user.height_cm = None
        user.weight_kg = None
        user.activity = None
        user.goal = None
        user.norm_kcal = None
        user.tariff = "free"
        user.tariff_until = None
        user.consent_pd_at = None
        user.consent_photo_at = None
        user.reminders_enabled = False
        user.reminder_time = "12:00"
        user.reminder_sent_at = None
        user.is_blocked = False

    async def set_profile(self, user_id: int, **fields) -> User:
        user = await self.get_or_create_user(user_id)
        for key, value in fields.items():
            if hasattr(user, key):
                setattr(user, key, value)
        if all(getattr(user, k) is not None for k in
               ("sex", "birth_year", "height_cm", "weight_kg",
                "activity", "goal")):
            age = max(date.today().year - user.birth_year, 10)
            profile = Profile(
                sex=user.sex,
                age=age,
                height_cm=float(user.height_cm),
                weight_kg=float(user.weight_kg),
                activity=user.activity,
                goal=user.goal,
            )
            user.norm_kcal = daily_norm_kcal(profile)
        await self.session.flush()
        return user

    async def lang_of(self, user_id: int) -> str:
        """Язык пользователя: кеш на уровне репозитория, затем БД.

        Раньше читался только per-instance кеш, который вне онбординга
        никто не заполнял: новый Repository создаётся на каждый апдейт,
        поэтому все ответы бота уезжали на русском (баг найден в раунде
        политики 152-ФЗ: EN-пользователь получал RU-текст /privacy).
        """
        cached = getattr(self, "_langs", {})
        if user_id in cached:
            return cached[user_id]
        user = await self.session.get(User, user_id)
        lang = (user.lang if user and user.lang else "ru")
        self.remember_lang(user_id, lang)
        return lang

    def remember_lang(self, user_id: int, lang: str) -> None:
        if not hasattr(self, "_langs"):
            self._langs = {}
        self._langs[user_id] = lang

    # ---------- лимиты ----------

    async def _meals_today(self, user: User) -> int:
        start = self._local_day_start(user)
        result = await self.session.execute(
            select(func.count(Meal.id)).where(
                Meal.user_id == user.id,
                Meal.status != "deleted",
                Meal.eaten_at >= start,
            )
        )
        return int(result.scalar() or 0)

    async def quota_of(self, user_id: int) -> QuotaView:
        user = await self.get_or_create_user(user_id)
        used = await self._meals_today(user)
        return QuotaView(used_today=used, tariff=user.tariff)

    async def consume_quota(self, user_id: int) -> bool:
        # учёт идёт через факт записи приёма (meals), отдельный счётчик
        # не нужен: лимит = количество приёмов за день.
        return True

    # ---------- приёмы ----------

    async def save_meal_from_digest(
            self, user_id: int, digest: Digest, model: str,
            photo_file_id: str | None = None, photo_ttl_hours: int = 24,
            drop_photo_immediately: bool = False,
            source_override: str | None = None) -> int:
        from calsnap.bot.format import digest_energy

        user = await self.get_or_create_user(user_id)
        # воронка (issue #11): приём, которым у пользователя всё началось
        first_meal = await self._is_first_meal_ever(user_id)
        # КБЖУ компонентов: пока берём оценку из ответа (база подключается
        # на неделе 2, docs/08).
        # КБЖУ: берём макросы из ответа модели, если она их дала,
        # иначе распознаём по доле от веса (грубая оценка на случай отказа).
        protein = sum(i.protein_g if i.protein_g is not None else i.grams * 0.08
                      for i in digest.items)
        fat = sum(i.fat_g if i.fat_g is not None else i.grams * 0.06
                  for i in digest.items)
        carbs = sum(i.carbs_g if i.carbs_g is not None else i.grams * 0.15
                    for i in digest.items)
        kcal_min, kcal_max = digest_energy(
            digest,
            type("M", (), {"protein_g": protein, "fat_g": fat,
                           "carbs_g": carbs, "alcohol_g": digest.alcohol_grams})(),
        )
        now = datetime.now(UTC)
        keep_until = None if drop_photo_immediately else now + timedelta(
            hours=photo_ttl_hours if photo_ttl_hours > 0 else 0)
        meal = Meal(
            user_id=user.id,
            eaten_at=now,
            meal_type="snack",
            source=source_override or "photo",
            photo_file_id=None if drop_photo_immediately else photo_file_id,
            photo_expires_at=keep_until,
            status="recognized",
            kcal_min=kcal_min,
            kcal_max=kcal_max,
            protein_g=Decimal(str(round(protein, 1))),
            fat_g=Decimal(str(round(fat, 1))),
            carbs_g=Decimal(str(round(carbs, 1))),
            alcohol_g=Decimal(str(digest.alcohol_grams)),
            confidence=Decimal(str(digest.confidence)),
            model=model,
            created_at=now,
        )
        self.session.add(meal)
        await self.session.flush()
        for item in digest.items:
            self.session.add(MealItem(
                meal_id=meal.id,
                name_raw=item.name,
                grams=item.grams,
                hidden=item.hidden,
                confidence=item.confidence,
                protein_g=item.protein_g,
                fat_g=item.fat_g,
                carbs_g=item.carbs_g,
            ))
        if first_meal:
            await self.log_event(user_id, "first_meal")
        await self._refresh_rollup(user.id)
        return meal.id

    async def _is_first_meal_ever(self, user_id: int) -> bool:
        result = await self.session.execute(
            select(func.count(Meal.id)).where(
                Meal.user_id == user_id,
                Meal.status != "deleted",
            )
        )
        return int(result.scalar() or 0) == 0

    async def confirm_last_meal(self, user_id: int) -> None:
        meal = await self._last_meal(user_id)
        if meal and meal.status == "recognized":
            meal.status = "corrected"
        await self._refresh_rollup(user_id)

    async def scale_last_meal(self, user_id: int, factor: float) -> None:
        meal = await self._last_meal(user_id)
        if meal is None:
            return
        k = Decimal(str(factor))
        meal.kcal_min = int(Decimal(str(meal.kcal_min)) * k)
        meal.kcal_max = int(Decimal(str(meal.kcal_max)) * k)
        meal.protein_g = (meal.protein_g or Decimal(0)) * k
        meal.fat_g = (meal.fat_g or Decimal(0)) * k
        meal.carbs_g = (meal.carbs_g or Decimal(0)) * k
        meal.alcohol_g = (meal.alcohol_g or Decimal(0)) * k
        meal.status = "corrected"
        await self._refresh_rollup(user_id)

    async def delete_meal(self, user_id: int, meal_id: int) -> None:
        meal = await self.session.get(Meal, meal_id)
        if meal and meal.user_id == user_id:
            meal.status = "deleted"
        await self._refresh_rollup(user_id)

    async def digest_macros(self, meal_id: int) -> dict:
        meal = await self.session.get(Meal, meal_id)
        if meal is None:
            raise DigestError("meal_missing", "meal not found")
        return {
            "protein_g": float(meal.protein_g or 0),
            "fat_g": float(meal.fat_g or 0),
            "carbs_g": float(meal.carbs_g or 0),
            "alcohol_g": float(meal.alcohol_g or 0),
        }

    # ---------- повтор приёма ----------

    async def recent_meals(self, user_id: int,
                           limit: int = 5) -> list[RecentMeal]:
        """Последние приёмы пользователя для быстрого повтора.

        Повтор еды - самый частый случай дневника, и тратить на него
        распознавание (квоту провайдеров и время) незачем: выбираем
        приём из истории и копируем состав. Удалённые приёмы сюда не
        попадают; чужие приёмы недоступны по конструкции (user_id в
        WHERE). Форматирование кнопок - на стороне бота/BFF.
        """
        user = await self.get_or_create_user(user_id)
        result = await self.session.execute(
            select(Meal)
            .options(selectinload(Meal.items))
            .where(Meal.user_id == user.id, Meal.status != "deleted")
            .order_by(Meal.eaten_at.desc())
            .limit(limit)
        )
        recent: list[RecentMeal] = []
        for meal in result.scalars().all():
            names = [i.name_raw for i in meal.items if not i.hidden]
            if not names:
                names = [i.name_raw for i in meal.items]
            title = names[0] if names else "-"
            if len(names) > 1:
                title = f"{title} +{len(names) - 1}"
            kcal = meal.kcal_min or meal.kcal_max or 0
            if meal.kcal_min is not None and meal.kcal_max is not None:
                kcal = int((meal.kcal_min + meal.kcal_max) / 2)
            day, _ = self._local_stamp(user, meal.eaten_at)
            recent.append(RecentMeal(
                meal_id=meal.id, title=title, items_count=len(names),
                kcal_mid=kcal, day=day))
        return recent

    async def repeat_meal(self, user_id: int, meal_id: int) -> int:
        """Копирует приём из истории в текущий момент (без LLM и фото).

        Состав и КБЖУ переносятся как есть: оценка модели за этот
        приём уже есть, новая не нужна. Фото не переносится: ссылка
        живёт не дольше TTL, повтор не воскрешает её (privacy_note).
        Статус "corrected": повтор - оценка, подтверждённая
        пользователем. Чужой или удалённый приём не повторяется.
        """
        result = await self.session.execute(
            select(Meal)
            .options(selectinload(Meal.items))
            .where(Meal.id == meal_id)
        )
        source = result.scalar_one_or_none()
        if (source is None or source.user_id != user_id
                or source.status == "deleted"):
            raise DigestError("meal_missing", "meal not found")
        now = datetime.now(UTC)
        meal = Meal(
            user_id=user_id,
            eaten_at=now,
            meal_type=source.meal_type,
            source=source.source,
            status="corrected",
            kcal_min=source.kcal_min,
            kcal_max=source.kcal_max,
            protein_g=source.protein_g,
            fat_g=source.fat_g,
            carbs_g=source.carbs_g,
            alcohol_g=source.alcohol_g,
            confidence=source.confidence,
            model=source.model,
            created_at=now,
        )
        self.session.add(meal)
        await self.session.flush()
        for item in source.items:
            self.session.add(MealItem(
                meal_id=meal.id,
                name_raw=item.name_raw,
                name_matched=item.name_matched,
                grams=item.grams,
                kcal_min=item.kcal_min,
                kcal_max=item.kcal_max,
                protein_g=item.protein_g,
                fat_g=item.fat_g,
                carbs_g=item.carbs_g,
                confidence=item.confidence,
                hidden=item.hidden,
                correction_note=item.correction_note,
            ))
        await self._refresh_rollup(user_id)
        return meal.id

    # ---------- сводки ----------

    async def _last_meal(self, user_id: int) -> Meal | None:
        result = await self.session.execute(
            select(Meal)
            .where(Meal.user_id == user_id, Meal.status != "deleted")
            .order_by(Meal.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _day_meals(self, user: User, day: date) -> list[Meal]:
        start, end = self._local_bounds(user, day)
        result = await self.session.execute(
            select(Meal)
            .options(selectinload(Meal.items))
            .where(
                Meal.user_id == user.id,
                Meal.status != "deleted",
                Meal.eaten_at >= start,
                Meal.eaten_at < end,
            )
            .order_by(Meal.eaten_at)
        )
        return list(result.scalars().all())

    async def _refresh_rollup(self, user_id: int) -> None:
        user = await self.session.get(User, user_id)
        if user is None:
            return
        today = self._today(user)
        meals = await self._day_meals(user, today)
        summary = progress(
            0,
            [MealRow(Decimal(str((m.kcal_min + m.kcal_max) / 2)),
                     m.protein_g or Decimal(0),
                     m.fat_g or Decimal(0),
                     m.carbs_g or Decimal(0),
                     m.alcohol_g or Decimal(0)) for m in meals],
        ).summary
        rollup = await self.session.get(DailyRollup, (user_id, today))
        if rollup is None:
            rollup = DailyRollup(user_id=user_id, day=today)
            self.session.add(rollup)
        rollup.kcal = summary.eaten_kcal and int(round(float(summary.eaten_kcal))) or 0
        rollup.protein_g = summary.protein_g
        rollup.fat_g = summary.fat_g
        rollup.carbs_g = summary.carbs_g
        await self.session.flush()

    async def render_today(self, user_id: int, lang: str,
                           saved: bool = False) -> str:
        from calsnap.bot.format import render_day
        user = await self.get_or_create_user(user_id)
        meals = await self._day_meals(user, self._today(user))
        p = progress(user.norm_kcal or 2000, [
            MealRow(Decimal(str((m.kcal_min + m.kcal_max) / 2)),
                    m.protein_g or Decimal(0),
                    m.fat_g or Decimal(0),
                    m.carbs_g or Decimal(0),
                    m.alcohol_g or Decimal(0)) for m in meals])
        return render_day(p, lang, saved=saved)

    async def render_pending_meal(self, user_id: int, lang: str) -> str:
        meal = await self._last_meal(user_id)
        if meal is None:
            return ""
        return f"{meal.kcal_min}-{meal.kcal_max} kcal"

    # ---------- таймзона ----------

    def _today(self, user: User) -> date:
        """Локальная дата пользователя (для отчётности)."""
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(user.tz or "UTC")).date()

    def _local_bounds(self, user: User, day: date) -> tuple[datetime, datetime]:
        """Границы локального дня, приведённые к UTC.

        QA-фикс 07.11.2026: SQLite отбрасывает tz-оффсет, поэтому
        локальные границы сравнивались как wall-time и приёмы с 00:00
        до 03:00 при UTC+3 попадали в чужой день. Возвращаем UTC-инстанты.
        """
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(user.tz or "UTC")
        start = datetime.combine(day, datetime.min.time(), tzinfo=tz)
        end = start + timedelta(days=1)
        return start.astimezone(UTC), end.astimezone(UTC)

    def _local_day_start(self, user: User) -> datetime:
        return self._local_bounds(user, self._today(user))[0]

    # ---------- BFF payloads ----------

    async def today_payload(self, user_id: int, lang: str) -> dict:
        user = await self.get_or_create_user(user_id)
        meals = await self._day_meals(user, self._today(user))
        used = await self._meals_today(user)
        rows = [MealRow(Decimal(str((m.kcal_min + m.kcal_max) / 2)),
                        m.protein_g or Decimal(0),
                        m.fat_g or Decimal(0),
                        m.carbs_g or Decimal(0),
                        m.alcohol_g or Decimal(0)) for m in meals]
        p = progress(user.norm_kcal or 2000, rows)
        limit = FREE_DAILY_LIMIT if user.tariff == "free" else PRO_FAIR_USE_DAILY
        return {
            "norm_kcal": user.norm_kcal or 2000,
            "eaten": p.eaten,
            "left": p.left,
            "protein_g": float(p.summary.protein_g),
            "fat_g": float(p.summary.fat_g),
            "carbs_g": float(p.summary.carbs_g),
            "quota": {"used": used, "limit": limit, "tariff": user.tariff},
            "meals": [{
                "id": m.id,
                "dish": _meal_title(m),
                "kcal_min": m.kcal_min or 0,
                "kcal_max": m.kcal_max or 0,
                "grams": sum(float(i.grams) for i in m.items) or 0,
                "protein_g": float(m.protein_g or 0),
                "fat_g": float(m.fat_g or 0),
                "carbs_g": float(m.carbs_g or 0),
                "eaten_at": m.eaten_at.isoformat(),
                "source": m.source,
                "status": m.status,
            } for m in meals],
        }

    @staticmethod
    def _meal_item_rows(meal) -> list[dict]:
        """Строки «топ-блюд» одного приёма: блюдо, граммы, ккал доли.

        Ккал приёма делится между ингредиентами по граммам: доля
        калоража блюда в периоде — измеряемая, а не на глаз.
        Скрытые ингредиенты (как и в выгрузке 152-ФЗ) не идут.
        """
        grams_by_item = [float(i.grams or 0) for i in meal.items]
        total = sum(grams_by_item)
        if meal.kcal_min is None or meal.kcal_max is None:
            mid = 0.0
        else:
            mid = (float(meal.kcal_min) + float(meal.kcal_max)) / 2
        rows = []
        for item, grams in zip(meal.items, grams_by_item, strict=True):
            if item.hidden:
                continue
            kcal = mid * grams / total if total > 0 else 0.0
            rows.append({
                "dish": item.name_matched or item.name_raw,
                "grams": grams,
                "kcal": kcal,
            })
        return rows

    async def stats_payload(self, user_id: int, period: str, lang: str) -> dict:
        user = await self.get_or_create_user(user_id)
        days = {"day": 1, "week": 7, "month": 30}[period]
        bars = []
        top_items: list[dict] = []
        for offset in range(days - 1, -1, -1):
            day = self._today(user) - timedelta(days=offset)
            meals = await self._day_meals(user, day)
            for meal in meals:
                top_items.extend(self._meal_item_rows(meal))
            kcal = int(round(float(sum(
                (m.kcal_min + m.kcal_max) / 2 for m in meals))))
            bars.append({"day": day.isoformat(), "kcal": kcal})
        avg = int(sum(b["kcal"] for b in bars) / max(len(bars), 1))
        norm = user.norm_kcal or 2000
        return {
            "period": period,
            "avg_kcal": avg,
            "days_in_goal": sum(1 for b in bars if 0 < b["kcal"] <= norm),
            "streak": max_streak(bars, norm),
            "bars": bars,
            "norm_kcal": norm,
            "top": top_dishes(top_items),
        }

    async def profile_payload(self, user_id: int, lang: str) -> dict:
        user = await self.get_or_create_user(user_id)
        return {
            "norm_kcal": user.norm_kcal or 2000,
            "goal": user.goal or "maintain",
            "activity": user.activity or "light",
            "weight_kg": float(user.weight_kg) if user.weight_kg else None,
            "lang": user.lang,
            "tariff": user.tariff,
        }

    async def update_profile_and_norm(self, user_id: int, payload: dict,
                                      norms=None) -> dict:
        """Обновление профиля с пересчётом нормы (Миффлин-Сан Жеору).

        Пересчёт происходит, только если хватает данных: пол, год
        рождения, рост, вес, активность и цель. Иначе норма остаётся
        прежней, а профиль всё равно сохраняется.
        """
        allowed = {k: payload[k] for k in
                   ("sex", "activity", "goal", "weight_kg", "height_cm",
                    "birth_year") if k in payload}
        await self.set_profile(user_id, **allowed)
        user = await self.get_or_create_user(user_id)
        has_all = all(getattr(user, k) is not None for k in
                      ("sex", "birth_year", "height_cm", "weight_kg",
                       "activity", "goal"))
        if has_all:
            age = max(date.today().year - user.birth_year, 10)
            profile = Profile(
                sex=user.sex,
                age=age,
                height_cm=float(user.height_cm),
                weight_kg=float(user.weight_kg),
                activity=user.activity,
                goal=user.goal,
            )
            user.norm_kcal = daily_norm_kcal(profile)
            await self.session.flush()
        return await self.profile_payload(user_id, "ru")

    async def quota_payload(self, user_id: int) -> dict:
        view = await self.quota_of(user_id)
        limit = FREE_DAILY_LIMIT if view.tariff == "free" else PRO_FAIR_USE_DAILY
        return {
            "used": view.used_today,
            "limit": limit,
            "left": max(limit - view.used_today, 0),
            "tariff": view.tariff,
        }

    async def purge_expired_photos(self) -> int:
        """Снимает ссылки на фото с истёкшим TTL.

        Хранится не само фото, а file_id в Telegram. PHOTO_TTL_HOURS=0
        (по умолчанию) = ссылка снимается сразу после анализа.
        """
        from sqlalchemy import update

        if PHOTO_TTL_HOURS <= 0:
            # немедленное удаление: все оставшиеся ссылки снимаем
            result = await self.session.execute(
                update(Meal)
                .where(Meal.photo_file_id.isnot(None))
                .values(photo_file_id=None, photo_expires_at=None)
            )
        else:
            threshold = datetime.now(UTC) - timedelta(hours=PHOTO_TTL_HOURS)
            result = await self.session.execute(
                update(Meal)
                .where(Meal.photo_expires_at.isnot(None),
                       Meal.photo_expires_at < threshold,
                       Meal.photo_file_id.isnot(None))
                .values(photo_file_id=None, photo_expires_at=None)
            )
        return result.rowcount or 0

    # ---------- воронка (issue #11, docs/24) ----------

    async def log_event(self, user_id: int, name: str,
                        meta: str | None = None) -> None:
        """Событие воронки: start, onboarding_complete, first_meal, paid."""
        from calsnap.db.models import Event

        self.session.add(Event(user_id=user_id, name=name, meta=meta,
                               ts=datetime.now(UTC)))
        await self.session.flush()

    async def funnel_summary(self, days: int = 30) -> dict:
        """Цифры воронки по distinguishable-пользователям.

        d1/d7 - возврат: любые события пользователя спустя 24ч/7 суток
        после его первого события (start == первое событие у всех).
        """
        from datetime import timedelta

        from calsnap.db.models import Event, User

        since = datetime.now(UTC) - timedelta(days=days)
        rows = (await self.session.execute(
            select(Event.user_id, Event.name, Event.ts)
            .where(Event.ts >= since))).all()
        starts: dict[int, list[datetime]] = {}
        counts: dict[str, set[int]] = {}
        for user_id, name, ts in rows:
            counts.setdefault(name, set()).add(user_id)
            if name == "start":
                starts.setdefault(user_id, []).append(ts)
        d1 = {u for u, tss in starts.items()
              if any(t >= min(tss) + timedelta(days=1) for t in tss)}
        d7 = {u for u, tss in starts.items()
              if any(t >= min(tss) + timedelta(days=7) for t in tss)}
        users = int((await self.session.execute(
            select(func.count(User.id)))).scalar() or 0)
        return {
            "days": days,
            "users": users,
            "started": len(counts.get("start", ())),
            "onboarded": len(counts.get("onboarding_complete", ())),
            "first_meal": len(counts.get("first_meal", ())),
            "paid": len(counts.get("paid", ())),
            "d1_returned": len(d1),
            "d7_returned": len(d7),
        }

    async def set_reminder(self, user_id: int, enabled: bool,
                          hhmm: str = "12:00") -> None:
        user = await self.get_or_create_user(user_id)
        user.reminders_enabled = enabled
        user.reminder_time = hhmm
        await self.session.flush()

    async def set_reminder_sent(self, user_id: int) -> None:
        user = await self.get_or_create_user(user_id)
        user.reminder_sent_at = datetime.now(UTC)
        await self.session.flush()

    async def reminder_candidates(self, hhmm: str, enabled: bool = True):
        from sqlalchemy import and_

        result = await self.session.execute(
            select(User).where(
                and_(User.reminders_enabled == enabled,
                     User.reminder_time == hhmm,
                     User.is_blocked == False)))  # noqa: E712
        return list(result.scalars().all())

    async def _all_users_with_reminders(self):
        from sqlalchemy import and_

        result = await self.session.execute(
            select(User).where(
                and_(User.reminders_enabled == True,  # noqa: E712
                     User.is_blocked == False)))  # noqa: E712
        return list(result.scalars().all())

    async def logged_after(self, user_id: int, hour: int) -> bool:
        """Есть ли записи за сегодня после указанного часа (локальный час)."""
        user = await self.get_or_create_user(user_id)
        day_start, _ = self._local_bounds(user, self._today(user))
        threshold = day_start + timedelta(hours=hour)
        result = await self.session.execute(
            select(func.count(Meal.id)).where(
                Meal.user_id == user_id,
                Meal.status != "deleted",
                Meal.eaten_at >= threshold))
        return (result.scalar() or 0) > 0

    async def _count_users(self) -> int:
        result = await self.session.execute(select(func.count(User.id)))
        return int(result.scalar() or 0)

    async def _pro_users_count(self) -> int:
        from sqlalchemy import and_

        result = await self.session.execute(
            select(func.count(User.id)).where(
                and_(User.tariff != "free", User.is_blocked == False)))  # noqa: E712
        return int(result.scalar() or 0)

    async def _meals_today_count(self) -> int:
        result = await self.session.execute(
            select(func.count(Meal.id)).where(Meal.status != "deleted"))
        return int(result.scalar() or 0)

    async def request_delete(self, user_id: int) -> None:
        """152-ФЗ: удаление аккаунта и персональных данных (аудит H-2).

        Раньше ставился только is_blocked=True, при этом еда, вес и
        профиль оставались в БД, а get_or_create_user игнорировал флаг.
        Теперь удаляем весь контент пользователя сразу и обезличиваем
        строку: платежи сохраняются как учётные записи (docs/16), но
        персональных данных в них нет.
        """
        from sqlalchemy import delete, select

        meal_ids = select(Meal.id).where(Meal.user_id == user_id)
        await self.session.execute(
            delete(MealItem).where(MealItem.meal_id.in_(meal_ids)))
        await self.session.execute(
            delete(Meal).where(Meal.user_id == user_id))
        await self.session.execute(
            delete(Weight).where(Weight.user_id == user_id))
        await self.session.execute(
            delete(DailyRollup).where(DailyRollup.user_id == user_id))
        user = await self.session.get(User, user_id)
        if user is None:
            await self.session.flush()
            return
        self._reset_user(user, user.lang or "ru", user.tz or "Europe/Moscow")
        user.created_at = datetime.now(UTC)
        user.is_blocked = True
        await self.session.flush()

    # ---------- вес: обратная связь диетолога ----------

    async def add_weight(self, user_id: int, kg: float,
                         today: date | None = None) -> Weight:
        """Запись веса. Повторная запись за тот же день обновляется.

        today - тестовый шв: по умолчанию локальный день пользователя
        (дневной баг UTC-server vs local-user, docs/24); явная дата
        делает вызовы детерминированными без параллели часов.
        """
        from datetime import UTC, datetime

        user = await self.get_or_create_user(user_id)
        day = today or self._today(user)
        existing = await self.session.get(Weight, (user_id, day))
        now = datetime.now(UTC)
        if existing is not None:
            existing.kg = Decimal(str(kg))
            existing.measured_at = now
        else:
            existing = Weight(user_id=user_id, day=day,
                              kg=Decimal(str(kg)), measured_at=now)
            self.session.add(existing)
        # вес в профиле тоже актуален
        user.weight_kg = Decimal(str(kg))
        await self.session.flush()
        return existing

    async def weight_points(self, user_id: int, days: int = 30,
                            today: date | None = None) -> list:
        user = await self.get_or_create_user(user_id)
        since = (today or self._today(user)) - timedelta(days=days)
        result = await self.session.execute(
            select(Weight)
            .where(Weight.user_id == user_id, Weight.day >= since)
            .order_by(Weight.day)
        )
        return [WeightPoint(day=w.day, kg=float(w.kg))
                for w in result.scalars().all()]

    async def weekly_payload(self, user_id: int, lang: str,
                             today: date | None = None) -> dict:
        """Недельный отчёт и задачи (ядро «диетолога»).

        today - тестовый шв (как в weight_points): по умолчанию
        локальный день пользователя.
        """
        user = await self.get_or_create_user(user_id)
        norm = user.norm_kcal or 2000
        goal = user.goal or "maintain"
        weight = float(user.weight_kg or 70)
        base_day = today or self._today(user)
        days = []
        for offset in range(6, -1, -1):
            day = base_day - timedelta(days=offset)
            meals = await self._day_meals(user, day)
            kcal = sum(((m.kcal_min or 0) + (m.kcal_max or 0)) / 2
                       for m in meals)
            days.append(DayFact(
                day=day.isoformat(),
                kcal=kcal,
                protein_g=float(sum(m.protein_g or 0 for m in meals)),
                is_full=bool(meals),
            ))
        rep = analyze_week(days, norm_kcal=norm, goal=goal,
                           weight_kg=weight)
        tasks = [{"code": c, "text": task_texts(c, rep.protein_goal_g,
                                                lang)}
                 for c in rep.codes]
        return {
            "week": [d.day for d in days],
            "norm_kcal": norm,
            "avg_kcal": rep.avg_kcal,
            "days_full": rep.days_full,
            "days_total": rep.days_total,
            "days_in_goal": rep.days_in_goal,
            "avg_protein_g": rep.avg_protein_g,
            "protein_goal_g": rep.protein_goal_g,
            "best_streak": rep.best_streak,
            "tasks": tasks,
            "disclaimer": "Нутриционные рекомендации, не медицинский "
                          "совет." if lang == "ru" else
                          "Nutritional advice, not medical advice.",
        }

    async def weight_trend_payload(self, user_id: int, lang: str) -> dict:
        """Тренд веса и рекомендация корректировки нормы."""
        from calsnap.core.weights import (
            detect_trend,
            recommend_norm_adjustment,
            weight_advice,
        )

        user = await self.get_or_create_user(user_id)
        points = await self.weight_points(user_id)
        goal = user.goal or "maintain"
        trend = detect_trend(points, goal)
        adjustment = recommend_norm_adjustment(
            trend, goal, adjustments_done=0)
        advices = weight_advice(trend, points, goal)
        return {
            "points": len(points),
            "last_kg": points[-1].kg if points else None,
            "trend": {
                "weekly_change_pct": trend.weekly_change_pct,
                "weekly_change_kg": trend.weekly_change_kg,
                "weeks_off_target": trend.weeks_off_target,
                "direction": trend.direction,
            },
            "adjustment": {
                "apply": adjustment.apply,
                "factor": adjustment.factor,
                "reason": adjustment.reason_en if lang == "en"
                else adjustment.reason_ru,
            },
            "advice": [{"code": code,
                        "text": text_en if lang == "en" else text_ru}
                       for code, text_ru, text_en in advices],
            "disclaimer": "Оценка по весу, не медицинский совет."
            if lang == "ru" else "Weight estimate, not medical advice.",
        }

    async def advice_payload(self, user_id: int, lang: str) -> dict:
        """Дневные рекомендации по итогам дня (core.advice)."""
        from calsnap.core.advice import DayInput, daily_advice

        user = await self.get_or_create_user(user_id)
        meals = await self._day_meals(user, self._today(user))
        eaten = sum(((m.kcal_min or 0) + (m.kcal_max or 0)) / 2 for m in meals)
        payload = DayInput(
            norm_kcal=user.norm_kcal or 2000,
            eaten_kcal=int(round(eaten)),
            protein_g=float(sum(m.protein_g or 0 for m in meals)),
            fat_g=float(sum(m.fat_g or 0 for m in meals)),
            carbs_g=float(sum(m.carbs_g or 0 for m in meals)),
            alcohol_g=float(sum(m.alcohol_g or 0 for m in meals)),
        )
        items = daily_advice(payload, lang)
        return {
            "day": self._today(user).isoformat(),
            "eaten": payload.eaten_kcal,
            "norm": payload.norm_kcal,
            "advice": [
                {"code": a.code,
                 "text": a.text_en if lang == "en" else a.text_ru}
                for a in items
            ],
        }

    # ---------- экспорт данных (152-ФЗ, ст. 20) ----------

    async def _all_meals(self, user_id: int) -> list[Meal]:
        """Все приёмы пользователя с составом (для выгрузки и аудита)."""
        result = await self.session.execute(
            select(Meal)
            .options(selectinload(Meal.items))
            .where(Meal.user_id == user_id, Meal.status != "deleted")
            .order_by(Meal.eaten_at, Meal.id)
        )
        return list(result.scalars().all())

    async def _all_weights(self, user_id: int) -> list[Weight]:
        result = await self.session.execute(
            select(Weight)
            .where(Weight.user_id == user_id)
            .order_by(Weight.day)
        )
        return list(result.scalars().all())

    async def export_items(self, user_id: int) -> list[ExportItem]:
        """Плоские строки CSV-дневника: одна на ингредиент приёма.

        Дата и время берутся в таймзоне пользователя: выгрузка читается
        глазами субъекта данных, а не серверным UTC.
        """
        user = await self.get_or_create_user(user_id)
        rows: list[ExportItem] = []
        for meal in await self._all_meals(user_id):
            local = self._local_stamp(user, meal.eaten_at)
            visible = [i for i in meal.items if not i.hidden]
            for item in visible:
                # у приёма из одного компонента макросы приёма и есть его
                only = meal if len(visible) == 1 else None
                rows.append(ExportItem(
                    day=local[0],
                    time=local[1],
                    eaten_at_utc=self._utc_stamp(meal.eaten_at),
                    meal_id=meal.id,
                    meal_type=meal.meal_type,
                    source=meal.source,
                    status=meal.status,
                    dish=item.name_matched or item.name_raw,
                    grams=float(item.grams or 0),
                    kcal_min=meal.kcal_min,
                    kcal_max=meal.kcal_max,
                    protein_g=item.protein_g if item.protein_g is not None
                    else getattr(only, "protein_g", None),
                    fat_g=item.fat_g if item.fat_g is not None
                    else getattr(only, "fat_g", None),
                    carbs_g=item.carbs_g if item.carbs_g is not None
                    else getattr(only, "carbs_g", None),
                    alcohol_g=None,
                    confidence=item.confidence,
                    model=meal.model,
                    photo_retained=bool(meal.photo_file_id),
                ))
            if not meal.items:
                # приём без состава (ручной ввод): всё равно попадает
                # в выгрузку одной строкой
                rows.append(ExportItem(
                    day=local[0],
                    time=local[1],
                    eaten_at_utc=self._utc_stamp(meal.eaten_at),
                    meal_id=meal.id,
                    meal_type=meal.meal_type,
                    source=meal.source,
                    status=meal.status,
                    dish="meal" if user.lang == "en" else "блюдо",
                    grams=0,
                    kcal_min=meal.kcal_min,
                    kcal_max=meal.kcal_max,
                    protein_g=meal.protein_g,
                    fat_g=meal.fat_g,
                    carbs_g=meal.carbs_g,
                    alcohol_g=meal.alcohol_g,
                    confidence=meal.confidence,
                    model=meal.model,
                    photo_retained=bool(meal.photo_file_id),
                ))
        return rows

    async def export_data(self, user_id: int, lang: str = "ru") -> dict:
        """Полный набор данных пользователя (CSV-дневник + JSON-архив).

        152-ФЗ ст. 20: субъект вправе получить информацию о своих данных
        и получить их в машиночитаемом виде. Удалённые приёмы
        (status="deleted") не выгружаются: они удалены и для субъекта,
        как и в дневнике. Платёжные записи остаются учётом (docs/16) и
        в выгрузку не входят.
        """
        user = await self.get_or_create_user(user_id)
        meals = await self._all_meals(user_id)
        weights = await self._all_weights(user_id)
        return {
            "generated_at": self._utc_stamp(datetime.now(UTC)),
            "profile": {
                "user_id": user_id,
                "lang": user.lang,
                "tz": user.tz,
                "created_at": self._utc_stamp(user.created_at),
                "sex": user.sex,
                "birth_year": user.birth_year,
                "height_cm": user.height_cm,
                "weight_kg": float(user.weight_kg) if user.weight_kg else None,
                "activity": user.activity,
                "goal": user.goal,
                "norm_kcal": user.norm_kcal,
                "tariff": user.tariff,
                "tariff_until": self._utc_stamp(user.tariff_until),
                "reminders_enabled": user.reminders_enabled,
                "reminder_time": user.reminder_time,
                "consent_pd_at": self._utc_stamp(user.consent_pd_at),
                "consent_photo_at": self._utc_stamp(user.consent_photo_at),
            },
            "meals": [{
                "id": m.id,
                "eaten_at_utc": self._utc_stamp(m.eaten_at),
                "meal_type": m.meal_type,
                "source": m.source,
                "status": m.status,
                "kcal_min": m.kcal_min,
                "kcal_max": m.kcal_max,
                "protein_g": m.protein_g,
                "fat_g": m.fat_g,
                "carbs_g": m.carbs_g,
                "alcohol_g": m.alcohol_g,
                "confidence": m.confidence,
                "model": m.model,
                "photo_retained": bool(m.photo_file_id),
                "items": [{
                    "dish": i.name_matched or i.name_raw,
                    "grams": i.grams,
                    "kcal_min": i.kcal_min,
                    "kcal_max": i.kcal_max,
                    "protein_g": i.protein_g,
                    "fat_g": i.fat_g,
                    "carbs_g": i.carbs_g,
                    "confidence": i.confidence,
                    "hidden": i.hidden,
                    "correction_note": i.correction_note,
                } for i in m.items],
            } for m in meals],
            "weights": [{
                "day": w.day.isoformat(),
                "kg": w.kg,
                "measured_at_utc": self._utc_stamp(w.measured_at),
                "source": "weight",
            } for w in weights],
            "note": ("Данные субъекта персональных данных (152-ФЗ ст. 20). "
                     "Платёжные записи - учёт, не ПД."
                     if lang == "ru" else
                     "Personal data of the data subject (152-FZ art. 20). "
                     "Payment records are accounting, not personal data."),
        }

    @staticmethod
    def _utc_stamp(value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat()

    def _local_stamp(self, user: User, value: datetime) -> tuple[str, str]:
        """Локальная дата и время приёма в таймзоне пользователя."""
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(user.tz or "UTC")
        stamp = value if value.tzinfo else value.replace(tzinfo=UTC)
        local = stamp.astimezone(tz)
        return local.date().isoformat(), local.strftime("%H:%M")


def _meal_title(meal) -> str:
    """Название приёма в ленте дня: первый видимый компонент и "+N"."""
    names = [i.name_raw for i in meal.items if not i.hidden]
    names = names or [i.name_raw for i in meal.items]
    if not names:
        return "-"
    return f"{names[0]} +{len(names) - 1}" if len(names) > 1 else names[0]


def max_streak(bars: list[dict], norm: int) -> int:
    best = 0
    run = 0
    for bar in bars:
        if 0 < bar["kcal"] <= norm:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best
