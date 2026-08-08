from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.game_systems import rating_service
from app.naruto_game.models import NinjaProfile
from app.naruto_game.v55_models import PvPRatingV55

PVP_MODES = {"1v1", "3v3", "clan"}


@dataclass(slots=True)
class MatchCandidate:
    user_id: int
    rating: int
    power: int
    score: float
    mode: str = "1v1"


def combat_power(profile: NinjaProfile) -> int:
    return int(
        profile.level * 35
        + profile.ninjutsu * 7
        + profile.taijutsu * 7
        + profile.genjutsu * 6
        + profile.defense * 5
        + profile.speed * 5
        + profile.chakra_control * 4
        + profile.max_hp * 0.5
        + profile.max_chakra * 0.4
    )


class PvPServiceV2:
    @staticmethod
    def _mode(value: str) -> str:
        mode = (value or "1v1").casefold()
        return mode if mode in PVP_MODES else "1v1"

    async def rating_row(self, session: AsyncSession, user_id: int, *, mode: str = "1v1", fallback: float = 1000.0) -> PvPRatingV55:
        mode = self._mode(mode)
        row = await session.scalar(
            select(PvPRatingV55).where(PvPRatingV55.user_id == user_id, PvPRatingV55.mode == mode)
        )
        if row is None:
            row = PvPRatingV55(user_id=user_id, mode=mode, rating=float(fallback))
            session.add(row)
            await session.flush()
        return row

    async def matchmaking(self, session: AsyncSession, profile: NinjaProfile, limit: int = 5, *, mode: str = "1v1") -> list[MatchCandidate]:
        mode = self._mode(mode)
        my_row = await self.rating_row(
            session,
            profile.user_id,
            mode=mode,
            fallback=float(profile.arena_rating if mode == "1v1" else 1000),
        )
        rows = (
            await session.scalars(
                select(NinjaProfile)
                .where(NinjaProfile.user_id != profile.user_id)
                .order_by(NinjaProfile.arena_rating.desc())
                .limit(150)
            )
        ).all()
        if not rows:
            return []
        ids = [row.user_id for row in rows]
        mode_rows = (
            await session.scalars(
                select(PvPRatingV55).where(PvPRatingV55.user_id.in_(ids), PvPRatingV55.mode == mode)
            )
        ).all()
        mode_map = {row.user_id: row for row in mode_rows}
        my_power = combat_power(profile)
        result: list[MatchCandidate] = []
        for other in rows:
            power = combat_power(other)
            other_rating = float(mode_map.get(other.user_id).rating) if other.user_id in mode_map else float(other.arena_rating if mode == "1v1" else 1000)
            rating_gap = abs(other_rating - float(my_row.rating))
            power_gap = abs(power - my_power)
            # 3v3 and clan queues tolerate a slightly wider individual power gap;
            # team composition later smooths it out.
            power_weight = 0.025 if mode == "1v1" else 0.018
            score = rating_gap * 0.65 + power_gap * power_weight
            result.append(MatchCandidate(other.user_id, int(round(other_rating)), power, score, mode))
        return sorted(result, key=lambda item: item.score)[: max(1, min(limit, 10))]

    async def record_result(
        self,
        session: AsyncSession,
        *,
        winner: NinjaProfile,
        loser: NinjaProfile,
        mode: str = "1v1",
    ) -> tuple[int, int]:
        mode = self._mode(mode)
        winner_row = await self.rating_row(
            session,
            winner.user_id,
            mode=mode,
            fallback=float(winner.arena_rating if mode == "1v1" else 1000),
        )
        loser_row = await self.rating_row(
            session,
            loser.user_id,
            mode=mode,
            fallback=float(loser.arena_rating if mode == "1v1" else 1000),
        )
        change = rating_service.duel(float(winner_row.rating), float(loser_row.rating))
        winner_row.rating = float(change.winner_after)
        loser_row.rating = float(change.loser_after)
        winner_row.wins += 1
        winner_row.matches += 1
        loser_row.losses += 1
        loser_row.matches += 1
        if mode == "1v1":
            winner.arena_rating = max(700, int(round(winner_row.rating)))
            loser.arena_rating = max(700, int(round(loser_row.rating)))
        return int(round(winner_row.rating)), int(round(loser_row.rating))

    async def leaderboard(self, session: AsyncSession, *, mode: str = "1v1", limit: int = 10) -> list[PvPRatingV55]:
        mode = self._mode(mode)
        return list((await session.scalars(
            select(PvPRatingV55)
            .where(PvPRatingV55.mode == mode)
            .order_by(PvPRatingV55.rating.desc())
            .limit(max(1, min(limit, 50)))
        )).all())


pvp_service_v2 = PvPServiceV2()
