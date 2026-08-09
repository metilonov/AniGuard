from __future__ import annotations

import random
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.content import ITEMS
from app.naruto_game.models import NinjaItem, NinjaProfile
from .models import LegendaryRelicV60, WorldChronicleV60, WorldStateV60, utcnow

QUALITY = (
    (0.58, "Обычное", 1.00),
    (0.78, "Хорошее", 1.08),
    (0.91, "Превосходное", 1.17),
    (0.985, "Мастерское", 1.30),
    (1.00, "Легендарное", 1.48),
)

RELICS = {
    "samehada": "Самехада",
    "gunbai": "Гунбай Учиха",
    "kusanagi": "Кусанаги",
    "bashosen": "Башосэн",
    "benihisago": "Бенихисаго",
}

REGIONAL_MULTIPLIER = {
    "konoha": {"herb": 0.84, "seal_paper": 0.92, "metal": 1.05},
    "suna": {"poison_gland": 0.78, "herb": 1.18, "metal": 1.06},
    "kiri": {"river_fish": 0.72, "metal": 0.96, "herb": 1.08},
    "kumo": {"metal": 0.82, "chakra_crystal": 0.96},
    "iwa": {"metal": 0.75, "chakra_crystal": 0.84, "cloth": 1.10},
}


def regional_price(item_key: str, village: str, world: WorldStateV60) -> int:
    item = ITEMS.get(item_key)
    if not item:
        raise ValueError("Неизвестный предмет.")
    base = int(item.get("price", 100))
    regional = float(REGIONAL_MULTIPLIER.get(village, {}).get(item_key, 1.0))
    supply = max(25, int(dict(world.village_supply or {}).get(village, 100)))
    supply_factor = 100 / supply
    conflict_factor = 1.0
    for event in list(world.active_events or []):
        if event.get("регион") == village and event.get("название") in {"пограничный конфликт", "дефицит лекарств", "нападение нукенинов"}:
            conflict_factor += 0.12
    agreements = list(world.trade_agreements or [])
    agreement_factor = 0.96 if any(village in {a.get("первая"), a.get("вторая")} and a.get("статус") == "действует" for a in agreements) else 1.0
    return max(1, int(base * regional * supply_factor * conflict_factor * agreement_factor))


def craft_quality(mastery: int, chakra_control: int) -> tuple[str, float]:
    bonus = min(0.24, mastery / 500.0 + chakra_control / 1000.0)
    roll = min(0.999, random.random() - bonus)
    for threshold, label, multiplier in QUALITY:
        if roll <= threshold:
            return label, multiplier
    return "Обычное", 1.0


async def apply_craft_signature(session: AsyncSession, profile: NinjaProfile, item_key: str, *, mastery: int) -> NinjaItem:
    row = await session.scalar(select(NinjaItem).where(NinjaItem.user_id == profile.user_id, NinjaItem.item_key == item_key))
    if row is None:
        row = NinjaItem(user_id=profile.user_id, item_key=item_key, quantity=1)
        session.add(row)
    quality, mult = craft_quality(mastery, profile.chakra_control)
    row.quality = quality.casefold()
    row.crafted_by = profile.user_id
    extra = dict(row.extra_stats or {})
    extra.update({"качество": quality, "множитель": mult, "мастер": profile.name})
    row.extra_stats = extra
    await session.flush()
    return row


async def ensure_relics(session: AsyncSession) -> None:
    existing = {row.relic_key for row in (await session.scalars(select(LegendaryRelicV60))).all()}
    for key, name in RELICS.items():
        if key not in existing:
            session.add(LegendaryRelicV60(relic_key=key, name=name, hidden_properties=["неизвестное свойство"], revealed_properties=[], history=[]))
    await session.flush()


async def transfer_relic(session: AsyncSession, relic_key: str, *, user_id: int, reason: str) -> LegendaryRelicV60:
    await ensure_relics(session)
    row = await session.scalar(select(LegendaryRelicV60).where(LegendaryRelicV60.relic_key == relic_key))
    if row is None:
        raise ValueError("Легендарная реликвия не найдена.")
    previous = row.owner_user_id
    history = list(row.history or [])
    history.append({"дата": utcnow().isoformat(), "от": previous, "к": user_id, "причина": reason[:180]})
    row.history = history[-100:]
    row.owner_user_id = user_id
    session.add(WorldChronicleV60(category="реликвия", title=f"Новый владелец: {row.name}", text=f"Легендарная реликвия «{row.name}» сменила владельца. Причина: {reason}", actors=[x for x in (previous, user_id) if x]))
    return row


def reveal_relic_property(row: LegendaryRelicV60) -> str | None:
    hidden = list(row.hidden_properties or [])
    if not hidden:
        return None
    prop = hidden.pop(0)
    revealed = list(row.revealed_properties or [])
    if prop not in revealed:
        revealed.append(prop)
    row.hidden_properties = hidden
    row.revealed_properties = revealed
    return prop


def caravan_outcome(*, route_danger: int, escort_power: int, raider_power: int = 0) -> dict[str, Any]:
    defense = escort_power + random.randint(0, 80)
    attack = raider_power + route_danger * 25 + random.randint(0, 70)
    success = defense >= attack
    if success:
        return {"success": True, "text": "Караван дошёл до деревни. Снабжение и цены стабилизируются.", "supply_delta": 8}
    return {"success": False, "text": "Караван разграблен нукенинами. Снабжение падает, цены растут.", "supply_delta": -12}


def set_trade_agreement(world: WorldStateV60, first: str, second: str, *, enabled: bool) -> dict[str, Any]:
    if first == second:
        raise ValueError("Договор между одной и той же деревней невозможен.")
    agreements = [a for a in list(world.trade_agreements or []) if {a.get("первая"), a.get("вторая")} != {first, second}]
    row = {"первая": first, "вторая": second, "статус": "действует" if enabled else "расторгнут", "обновлено": utcnow().isoformat()}
    agreements.append(row)
    world.trade_agreements = agreements[-50:]
    return row
