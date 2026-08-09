from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PremiumInvoiceIntent


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def register_premium_invoice_intent(
    session: AsyncSession,
    *,
    payload: str,
    user_id: int,
    chat_id: int,
    plan_code: str,
    stars: int,
) -> PremiumInvoiceIntent:
    existing = await session.scalar(
        select(PremiumInvoiceIntent).where(PremiumInvoiceIntent.invoice_payload == payload)
    )
    if existing is not None:
        if (
            existing.user_id != int(user_id)
            or existing.chat_id != int(chat_id)
            or existing.plan_code != plan_code
            or existing.stars != int(stars)
        ):
            raise ValueError("Коллизия защищённого счёта")
        return existing

    row = PremiumInvoiceIntent(
        invoice_payload=payload,
        user_id=int(user_id),
        chat_id=int(chat_id),
        plan_code=plan_code,
        stars=int(stars),
        status="created",
    )
    session.add(row)
    await session.flush()
    return row


async def reserve_premium_invoice(
    session: AsyncSession,
    *,
    payload: str,
    user_id: int,
    chat_id: int,
    plan_code: str,
    stars: int,
) -> PremiumInvoiceIntent:
    row = await session.scalar(
        select(PremiumInvoiceIntent)
        .where(PremiumInvoiceIntent.invoice_payload == payload)
        .with_for_update()
    )
    if row is None:
        raise ValueError("Счёт не зарегистрирован AniGuard. Создайте новый счёт")
    if (
        row.user_id != int(user_id)
        or row.chat_id != int(chat_id)
        or row.plan_code != plan_code
        or row.stars != int(stars)
    ):
        raise ValueError("Параметры счёта не совпадают")
    if row.status == "paid":
        raise ValueError("Этот счёт уже оплачен")
    if row.status != "created":
        raise ValueError("Этот счёт уже находится в обработке. Создайте новый счёт")

    row.status = "prechecked"
    row.prechecked_at = utcnow()
    await session.flush()
    return row


async def consume_premium_invoice(
    session: AsyncSession,
    *,
    payload: str,
    user_id: int,
    chat_id: int,
    plan_code: str,
    stars: int,
    charge_id: str,
) -> tuple[PremiumInvoiceIntent, bool]:
    if not charge_id or len(charge_id) > 255:
        raise ValueError("Некорректный идентификатор платежа")

    row = await session.scalar(
        select(PremiumInvoiceIntent)
        .where(PremiumInvoiceIntent.invoice_payload == payload)
        .with_for_update()
    )
    if row is None:
        raise ValueError("Счёт не зарегистрирован AniGuard")
    if (
        row.user_id != int(user_id)
        or row.chat_id != int(chat_id)
        or row.plan_code != plan_code
        or row.stars != int(stars)
    ):
        raise ValueError("Параметры подтверждённого счёта не совпадают")

    same_charge = row.telegram_payment_charge_id == charge_id
    if row.status == "paid":
        if not same_charge:
            raise ValueError("Счёт уже оплачен другим платежом")
        return row, True

    if row.status != "prechecked":
        raise ValueError("Платёж не прошёл предварительную проверку")

    used_charge = await session.scalar(
        select(PremiumInvoiceIntent)
        .where(PremiumInvoiceIntent.telegram_payment_charge_id == charge_id)
        .with_for_update()
    )
    if used_charge is not None and used_charge.id != row.id:
        raise ValueError("Идентификатор платежа уже использован")

    row.telegram_payment_charge_id = charge_id
    row.status = "paid"
    row.paid_at = utcnow()
    await session.flush()
    return row, False
