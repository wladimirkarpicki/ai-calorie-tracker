"""Платёжныe хендлеры: тарифы, Stars-инвойсы, pre_checkout, успешная
оплата, выплата Pro. Крипто-рейл подключается после research
(docs/16) тем же контурактом через PaymentService.apply_event.
"""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    KeyboardButton,
)

from calsnap.bot import i18n
from calsnap.bot.config import Settings
from calsnap.payments.base import PaymentEvent, PaymentStatus, PlanKind
from calsnap.payments.stars import StarsRail, stars_price
from calsnap.bot.handlers import paywall_keyboard


def tariff_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return paywall_keyboard(lang)


def build_payment_router(settings: Settings, service_factory) -> Router:
    """service_factory: async context manager -> PaymentService."""
    router = Router(name="payments")

    @router.message(Command("tariff"))
    @router.message(F.text.in_(_tariff_texts()))
    async def cmd_tariff(message: Message) -> None:
        lang = "ru"
        if message.from_user and message.from_user.language_code:
            lang = i18n.normalize(message.from_user.language_code)
        await message.answer(
            i18n.t(lang, "paywall_price_before"),
            reply_markup=tariff_keyboard(lang),
        )

    @router.message(F.text.in_(_pro_texts()))
    async def cmd_pro(message: Message) -> None:
        lang = "ru"
        if message.from_user and message.from_user.language_code:
            lang = i18n.normalize(message.from_user.language_code)
        plan = PlanKind.PRO_MONTH if i18n.t(lang, "pro_month") == message.text \
            else PlanKind.PRO_YEAR
        async with service_factory() as service:
            from calsnap.payments.service import default_service

            # rail выбора: stars по умолчанию (ToS 6.2)
            payment, invoice = await service.create_payment(
                message.from_user.id, plan, "stars",
                "CalSnap Pro " + ("month" if plan == PlanKind.PRO_MONTH else "year"),
            )
            price = stars_price(plan)
            await message.answer_invoice(
                title="CalSnap Pro",
                description=invoice.description,
                payload=invoice.reference,
                provider_token="",                       # Stars: пустая строка
                currency="XTR",
                prices=[LabeledPrice(label=invoice.description,
                                     amount=price.amount_minor)],
            )
            if "ton" in service.rails:
                _, ton = await service.create_payment(
                    message.from_user.id, plan, "ton",
                    "CalSnap Pro " + ("month" if plan == PlanKind.PRO_MONTH else "year"),
                )
                payload = ton.payload or {}
                memo = str(payload.get("memo", ""))[:8]
                await message.answer(
                    ("Или USDT в TON: переведите " if lang == "ru"
                     else "Or USDT on TON: send ")
                    + f"{payload.get('amount_usd')} USDT "
                    + ("с комментарием " if lang == "ru" else "with comment ")
                    + f"{memo}... " +
                    ("(скопируй полный комментарий из Mini App)"
                     if lang == "ru" else "(full comment in the Mini App)"),
                    reply_markup=_ton_link_keyboard(ton.deep_link, lang),
                )

    @router.pre_checkout_query()
    async def pre_checkout(query: PreCheckoutQuery) -> None:
        # Пока всегда подтверждаем: оплата в Stars уже означает намерение,
        # проверку платежа делаем по successful_payment с идемпотентностью.
        await query.answer(ok=True)

    @router.message(F.successful_payment)
    async def successful_payment(message: Message) -> None:
        payment = message.successful_payment
        if payment is None:
            return
        async with service_factory() as service:
            result = await service.apply_event(PaymentEvent(
                reference=payment.invoice_payload,
                status=PaymentStatus.PAID,
                rail="stars",
                provider_charge_id=payment.telegram_payment_charge_id,
                payload={"total_amount": payment.total_amount},
            ))
        if result in ("paid", "duplicate"):
            await message.answer("Pro активирован. Спасибо!")
        else:
            await message.answer("Платёж получен, но не распознан. "
                                 "Напиши в поддержку /paysupport.")

    return router


def _tariff_texts() -> set[str]:
    return {i18n.RU["menu_tariff"], i18n.EN["menu_tariff"]}


def _pro_texts() -> set[str]:
    return {i18n.RU["pro_month"], i18n.RU["pro_year"],
            i18n.EN["pro_month"], i18n.EN["pro_year"]}


def _ton_link_keyboard(url: str, lang: str) -> InlineKeyboardMarkup:
    from aiogram.types import InlineKeyboardButton

    label = "Открыть TON-кошелёк" if lang == "ru" else "Open TON wallet"
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, url=url)]]
    )
