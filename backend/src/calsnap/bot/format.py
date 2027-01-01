"""Формирование текстов карточек и сводок (docs/05)."""

from __future__ import annotations

from dataclasses import dataclass

from calsnap.core.digest import Digest, is_low_confidence
from calsnap.core.nutrition import apply_range, energy_from_macros
from calsnap.db.rollup import DayProgress


@dataclass(frozen=True)
class MacrosOut:
    protein_g: float
    fat_g: float
    carbs_g: float
    alcohol_g: float
    kcal_estimate: int


def digest_energy(digest: Digest, macros: MacrosOut) -> tuple[int, int]:
    energy = energy_from_macros(
        type("M", (), {
            "protein_g": macros.protein_g,
            "fat_g": macros.fat_g,
            "carbs_g": macros.carbs_g,
            "alcohol_g": macros.alcohol_g,
        })()
    )
    return apply_range(energy.kcal, digest.range_pct)


def render_meal_card(digest: Digest, macros: MacrosOut, lang: str) -> str:
    from calsnap.bot import i18n
    kcal_min, kcal_max = digest_energy(digest, macros)
    text = i18n.fmt(
        lang,
        "meal_card",
        dish=digest.dish,
        kcal_min=kcal_min,
        kcal_max=kcal_max,
        grams=int(round(digest.total_grams)),
        protein=int(round(macros.protein_g)),
        fat=int(round(macros.fat_g)),
        carbs=int(round(macros.carbs_g)),
    )
    if is_low_confidence(digest):
        text += i18n.t(lang, "meal_low_confidence")
    text += i18n.t(lang, "meal_reference_hint")
    return text


def render_day(progress: DayProgress, lang: str,
               saved: bool = False) -> str:
    """saved: сводка идёт ответом на запись приёма, а не на просмотр дня."""
    from calsnap.bot import i18n
    s = progress.summary
    prefix = i18n.t(lang, "day_saved") if saved else ""
    return prefix + i18n.fmt(
        lang,
        "day_summary",
        eaten=progress.eaten,
        norm=progress.norm_kcal,
        pct=progress.pct,
        protein=int(round(float(s.protein_g))),
        fat=int(round(float(s.fat_g))),
        carbs=int(round(float(s.carbs_g))),
        left=progress.left,
    )


GOAL_KEYS = {
    "weight_loss": "onboarding_goal_loss",
    "maintain": "onboarding_goal_keep",
    "mass": "onboarding_goal_mass",
}


def render_stats(payload: dict, lang: str) -> str:
    """Сводка за период из stats_payload.

    Среднее считаем по дням с записями: avg_kcal из payload делит на все
    дни периода, и у нового пользователя выходит почти ноль.
    """
    from calsnap.bot import i18n
    bars = payload["bars"]
    logged = [bar["kcal"] for bar in bars if bar["kcal"] > 0]
    if not logged:
        return i18n.fmt(lang, "stats_empty", days=len(bars))
    lines = [i18n.fmt(
        lang, "stats_summary", days=len(bars),
        avg=round(sum(logged) / len(logged)), norm=payload["norm_kcal"],
        logged=len(logged), in_goal=payload["days_in_goal"],
        streak=payload["streak"])]
    top = sorted(payload["top"], key=lambda row: -row["kcal"])[:3]
    if top:
        lines.append(i18n.t(lang, "stats_top"))
        lines.extend(i18n.fmt(lang, "stats_top_row", dish=row["dish"],
                              kcal=round(row["kcal"])) for row in top)
    return "\n".join(lines)


def render_profile(payload: dict, lang: str) -> str:
    """Карточка профиля из profile_payload."""
    from calsnap.bot import i18n
    weight = payload["weight_kg"]
    return i18n.fmt(
        lang, "profile_card",
        goal=i18n.t(lang, GOAL_KEYS[payload["goal"]]),
        activity=i18n.t(lang, f"activity_{payload['activity']}"),
        weight=(i18n.fmt(lang, "profile_weight", kg=weight) if weight
                else i18n.t(lang, "profile_weight_unknown")),
        norm=payload["norm_kcal"],
        tariff=payload["tariff"].capitalize())
