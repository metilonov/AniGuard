from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.game_systems import world_graph_service
from app.naruto_game.v55_models import WorldDirectorState

DEFAULT_TERRITORIES = {
    "forest-border": {"owner": "konoha", "resource": "herbs", "danger": 18},
    "wind-pass": {"owner": "suna", "resource": "ore", "danger": 24},
    "mist-coast": {"owner": "kiri", "resource": "pearls", "danger": 31},
    "thunder-road": {"owner": "kumo", "resource": "chakra_metal", "danger": 28},
    "stone-valley": {"owner": "iwa", "resource": "crystal", "danger": 26},
}


@dataclass(slots=True)
class RouteResult:
    route: list[str]
    cost: int
    blocked: bool
    reasons: list[str]


async def get_world_state(session: AsyncSession) -> WorldDirectorState:
    state = await session.get(WorldDirectorState, 1)
    if state is None:
        state = WorldDirectorState(world_id=1, territories=DEFAULT_TERRITORIES.copy(), routes={}, economy={})
        session.add(state)
        await session.flush()
    if not state.territories:
        state.territories = DEFAULT_TERRITORIES.copy()
    return state


class LiveWorldService:
    async def route(self, session: AsyncSession, source: str, target: str) -> RouteResult:
        source, target = source.casefold(), target.casefold()
        state = await get_world_state(session)
        graph = world_graph_service.build_default()
        if graph is None:
            return RouteResult([source, target], 1, False, [])
        reasons: list[str] = []
        for key, payload in (state.routes or {}).items():
            if not isinstance(payload, dict) or not payload.get("blocked"):
                continue
            try:
                left, right = key.split(":", 1)
            except ValueError:
                continue
            if graph.has_edge(left, right):
                graph.remove_edge(left, right)
                reasons.append(f"маршрут {left}-{right} перекрыт")
        try:
            import networkx as nx
            route = list(nx.shortest_path(graph, source, target, weight="cost"))
            cost = int(nx.shortest_path_length(graph, source, target, weight="cost"))
            return RouteResult(route, cost, False, reasons)
        except Exception:
            return RouteResult([], 0, True, reasons + ["безопасного маршрута сейчас нет"])

    async def capture(self, session: AsyncSession, territory: str, village: str, *, power: int) -> dict[str, Any]:
        state = await get_world_state(session)
        territories = dict(state.territories or {})
        current = dict(territories.get(territory) or {})
        if not current:
            raise ValueError("Неизвестная территория")
        danger = int(current.get("danger", 20))
        success = power >= 400 + danger * 10
        before = str(current.get("owner", "neutral"))
        if success:
            current["owner"] = village
            current["stability"] = max(25, min(100, int(power / 20)))
            territories[territory] = current
            state.territories = territories
        return {"success": success, "before": before, "after": current.get("owner", before), "territory": territory, "danger": danger}


live_world_service = LiveWorldService()
