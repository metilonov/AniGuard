from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.v55_models import VillageWarV55


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class VillageWarService:
    async def active(self, session: AsyncSession) -> list[VillageWarV55]:
        return list((await session.scalars(select(VillageWarV55).where(VillageWarV55.status.in_(["mobilizing", "active"])))).all())

    async def start(self, session: AsyncSession, attacker: str, defender: str, *, hours: int = 24) -> VillageWarV55:
        attacker, defender = attacker.casefold(), defender.casefold()
        if attacker == defender:
            raise ValueError("Деревня не может воевать сама с собой")
        existing = await session.scalar(
            select(VillageWarV55).where(
                VillageWarV55.status.in_(["mobilizing", "active"]),
                VillageWarV55.attacker.in_([attacker, defender]),
                VillageWarV55.defender.in_([attacker, defender]),
            )
        )
        if existing:
            return existing
        war = VillageWarV55(
            attacker=attacker,
            defender=defender,
            status="mobilizing",
            fronts={"border": {"attacker": 0, "defender": 0}},
            logistics={attacker: 100, defender: 100},
            ends_at=utcnow() + timedelta(hours=max(1, min(hours, 168))),
        )
        session.add(war)
        await session.flush()
        return war

    async def contribute(self, session: AsyncSession, war_id: int, village: str, *, power: int, kind: str = "front") -> dict[str, Any]:
        war = await session.get(VillageWarV55, war_id)
        if not war or war.status not in {"mobilizing", "active"}:
            raise ValueError("Активная война не найдена")
        village = village.casefold()
        if village not in {war.attacker, war.defender}:
            raise ValueError("Эта деревня не участвует в войне")
        war.status = "active"
        side = "attacker" if village == war.attacker else "defender"
        enemy_side = "defender" if side == "attacker" else "attacker"
        logistics = dict(war.logistics or {})
        fronts = dict(war.fronts or {})
        border = dict(fronts.get("border", {"attacker": 0, "defender": 0, "intel_attacker": 0, "intel_defender": 0}))
        base_points = max(1, min(500, int(power // 10)))

        if kind == "logistics":
            gain = max(3, min(35, int(power // 180)))
            logistics[village] = min(200, int(logistics.get(village, 100)) + gain)
            war.logistics = logistics
            return {
                "war_id": war.id, "kind": kind, "points": 0, "supply": gain,
                "logistics": int(logistics[village]),
                "attacker_score": war.attacker_score, "defender_score": war.defender_score,
            }

        if kind == "recon":
            intel_key = f"intel_{side}"
            intel = max(1, min(20, int(power // 300)))
            border[intel_key] = min(100, int(border.get(intel_key, 0)) + intel)
            fronts["border"] = border
            war.fronts = fronts
            return {
                "war_id": war.id, "kind": kind, "points": 0, "intel": intel,
                "intel_total": int(border[intel_key]),
                "attacker_score": war.attacker_score, "defender_score": war.defender_score,
            }

        supply = int(logistics.get(village, 100))
        if supply <= 0:
            raise ValueError("Снабжение деревни исчерпано. Сначала используйте вклад logistics.")
        intel_bonus = min(0.15, int(border.get(f"intel_{side}", 0)) / 500.0)
        enemy_intel = min(0.08, int(border.get(f"intel_{enemy_side}", 0)) / 800.0)
        supply_factor = max(0.55, min(1.10, supply / 100.0))
        points = max(1, min(550, int(base_points * supply_factor * (1.0 + intel_bonus - enemy_intel))))
        spent = max(1, min(12, points // 35 + 1))
        logistics[village] = max(0, supply - spent)
        war.logistics = logistics
        if side == "attacker":
            war.attacker_score += points
        else:
            war.defender_score += points
        border[side] = int(border.get(side, 0)) + points
        fronts["border"] = border
        war.fronts = fronts
        return {
            "war_id": war.id, "kind": "front", "points": points, "supply_spent": spent,
            "logistics": int(logistics[village]),
            "attacker_score": war.attacker_score, "defender_score": war.defender_score,
        }

    async def resolve_due(self, session: AsyncSession) -> list[dict[str, Any]]:
        now = utcnow()
        wars = list((await session.scalars(select(VillageWarV55).where(VillageWarV55.status.in_(["mobilizing", "active"])))).all())
        resolved = []
        for war in wars:
            ends = war.ends_at
            if ends and ends.tzinfo is None:
                ends = ends.replace(tzinfo=timezone.utc)
            if not ends or ends > now:
                continue
            war.status = "peace"
            war.resolved_at = now
            winner = war.attacker if war.attacker_score > war.defender_score else war.defender if war.defender_score > war.attacker_score else "draw"
            resolved.append({"war_id": war.id, "winner": winner})
        return resolved


village_war_service = VillageWarService()
