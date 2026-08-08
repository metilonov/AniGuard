from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from app.db import SessionFactory

from .economy import BASE_PRICES
from .wars import village_war_service
from .world import get_world_state


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorldDirectorV2:
    async def tick(self) -> dict[str, Any]:
        async with SessionFactory() as session:
            state = await get_world_state(session)
            state.tick += 1
            rng = random.Random(state.tick * 7919)
            now = utcnow()

            # Expire temporary route blockades created by storms/wars.
            routes = dict(state.routes or {})
            live_routes: dict[str, Any] = {}
            for key, payload in routes.items():
                if not isinstance(payload, dict):
                    continue
                until_raw = payload.get("until")
                if until_raw:
                    try:
                        until = datetime.fromisoformat(str(until_raw))
                        if until.tzinfo is None:
                            until = until.replace(tzinfo=timezone.utc)
                        if until <= now:
                            continue
                    except Exception:
                        pass
                live_routes[key] = payload
            state.routes = live_routes

            active = []
            for event in state.active_events or []:
                expires = event.get("expires_at")
                if expires:
                    try:
                        dt = datetime.fromisoformat(expires)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        if dt <= now:
                            continue
                    except Exception:
                        pass
                active.append(event)

            if len(active) < 3 and rng.random() < 0.45:
                kind = rng.choice(["shortage", "trade_boom", "storm", "bandit_activity", "border_tension", "medical_crisis"])
                event: dict[str, Any] = {
                    "id": f"evt-{state.tick}",
                    "kind": kind,
                    "created_at": now.isoformat(),
                    "expires_at": (now + timedelta(hours=rng.randint(2, 8))).isoformat(),
                }
                if kind == "shortage":
                    event.update({"title": "Дефицит ресурсов", "item": rng.choice(list(BASE_PRICES))})
                elif kind == "trade_boom":
                    event.update({"title": "Торговый подъём", "village": rng.choice(["konoha", "suna", "kiri", "kumo", "iwa"])})
                elif kind == "border_tension":
                    event.update({"title": "Напряжение на границе"})
                    state.tension = min(100.0, state.tension + rng.randint(6, 14))
                    edge = rng.choice([("konoha", "suna"), ("konoha", "iwa"), ("kumo", "iwa"), ("kiri", "kumo")])
                    routes = dict(state.routes or {})
                    routes[f"{edge[0]}:{edge[1]}"] = {
                        "blocked": True,
                        "reason": "пограничный конфликт",
                        "until": (now + timedelta(hours=2)).isoformat(),
                    }
                    state.routes = routes
                elif kind == "storm":
                    event.update({"title": "Шторм перекрыл путь"})
                    edge = rng.choice([("kiri", "kumo"), ("kiri", "konoha"), ("konoha", "suna")])
                    routes = dict(state.routes or {})
                    routes[f"{edge[0]}:{edge[1]}"] = {
                        "blocked": True,
                        "reason": "непогода",
                        "until": (now + timedelta(hours=3)).isoformat(),
                    }
                    state.routes = routes
                else:
                    event.update({"title": kind.replace("_", " ").title()})
                active.append(event)
            else:
                state.tension = max(0.0, state.tension - 0.5)

            state.active_events = active

            # Very high global tension can escalate into a real mobilization.
            wars = await village_war_service.active(session)
            # Active wars affect real travel/logistics when the belligerents share
            # a direct world-graph route. The blockade expires automatically unless
            # the next world tick renews it.
            direct_edges = {
                frozenset(("konoha", "suna")), frozenset(("konoha", "kumo")),
                frozenset(("konoha", "iwa")), frozenset(("suna", "iwa")),
                frozenset(("kumo", "iwa")), frozenset(("kiri", "kumo")),
                frozenset(("kiri", "konoha")),
            }
            if wars:
                routes = dict(state.routes or {})
                for war in wars:
                    if frozenset((war.attacker, war.defender)) in direct_edges:
                        routes[f"{war.attacker}:{war.defender}"] = {
                            "blocked": True,
                            "reason": f"фронт войны #{war.id}",
                            "until": (now + timedelta(minutes=30)).isoformat(),
                        }
                state.routes = routes
                state.tension = min(100.0, float(state.tension) + min(2.0, len(wars) * 0.35))
            auto_war = None
            if not wars and state.tension >= 82.0 and rng.random() < 0.35:
                villages = ["konoha", "suna", "kiri", "kumo", "iwa"]
                attacker, defender = rng.sample(villages, 2)
                war = await village_war_service.start(session, attacker, defender, hours=rng.randint(12, 36))
                auto_war = {"id": war.id, "attacker": attacker, "defender": defender}
                state.tension = max(45.0, state.tension - 18.0)
                active.append({
                    "id": f"war-{war.id}",
                    "kind": "mobilization",
                    "title": f"Мобилизация: {attacker} против {defender}",
                    "created_at": now.isoformat(),
                    "expires_at": (now + timedelta(hours=4)).isoformat(),
                })
                state.active_events = active

            resolved = await village_war_service.resolve_due(session)
            await session.commit()
            return {"tick": state.tick, "events": active, "tension": state.tension, "resolved_wars": resolved, "auto_war": auto_war}

    async def snapshot(self) -> dict[str, Any]:
        async with SessionFactory() as session:
            state = await get_world_state(session)
            wars = await village_war_service.active(session)
            return {
                "tick": state.tick,
                "epoch": state.epoch,
                "tension": round(float(state.tension), 1),
                "events": state.active_events or [],
                "territories": state.territories or {},
                "routes": state.routes or {},
                "taxes": dict((state.economy or {}).get("_taxes", {})),
                "recent_prices": list((state.economy or {}).get("_history", []))[-20:],
                "wars": [
                    {
                        "id": war.id,
                        "attacker": war.attacker,
                        "defender": war.defender,
                        "status": war.status,
                        "score": [war.attacker_score, war.defender_score],
                    }
                    for war in wars
                ],
            }


world_director_v2 = WorldDirectorV2()
