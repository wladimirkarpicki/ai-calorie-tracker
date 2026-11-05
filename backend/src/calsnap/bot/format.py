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


def render_day(progress: DayProgress, lang: str) -> str:
    from calsnap.bot import i18n
    s = progress.summary
    return i18n.fmt(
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
