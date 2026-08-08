from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .world import get_world_state

BASE_PRICES = {
    "kunai": 120,
    "shuriken": 90,
    "healing_scroll": 350,
    "chakra_pill": 420,
    "chakra_metal": 1250,
    "crystal": 900,
    "herbs": 140,
    "ore": 230,
    "pearls": 500,
}


class EconomyServiceV2:
    async def quote(self, session: AsyncSession, item: str, village: str) -> dict[str, Any]:
        item, village = item.casefold(), village.casefold()
        base = int(BASE_PRICES.get(item, 250))
        state = await get_world_state(session)
        economy = dict(state.economy or {})
        market = dict(economy.get(village, {}))
        stock = float(market.get(f"{item}:stock", 1.0))
        demand = float(market.get(f"{item}:demand", 1.0))
        event_factor = 1.0
        for event in state.active_events or []:
            if event.get("kind") == "shortage" and event.get("item") == item:
                event_factor *= 1.35
            if event.get("kind") == "trade_boom" and event.get("village") == village:
                event_factor *= 0.90

        # The political map now directly changes local supply. Owning a territory
        # that produces the requested resource lowers its local market price.
        territory_factor = 1.0
        controlled_sources = 0
        for payload in (state.territories or {}).values():
            if not isinstance(payload, dict):
                continue
            if str(payload.get("owner", "")).casefold() == village and str(payload.get("resource", "")).casefold() == item:
                controlled_sources += 1
        if controlled_sources:
            territory_factor *= max(0.78, 1.0 - 0.10 * controlled_sources)

        # Blocked trade routes create a local logistics premium.
        blocked_routes = 0
        for key, payload in (state.routes or {}).items():
            if not isinstance(payload, dict) or not payload.get("blocked"):
                continue
            endpoints = {part.casefold() for part in str(key).split(":", 1)}
            if village in endpoints:
                blocked_routes += 1
        route_factor = min(1.25, 1.0 + blocked_routes * 0.06)

        taxes = dict(economy.get("_taxes", {}))
        tax_percent = max(0.0, min(5.0, float(taxes.get(village, 0.0))))
        tax_factor = 1.0 + tax_percent / 100.0

        scarcity = max(0.65, min(1.75, demand / max(0.35, stock)))
        world_factor = event_factor * territory_factor * route_factor
        pre_tax = max(1, round(base * scarcity * world_factor))
        price = max(1, round(pre_tax * tax_factor))
        return {
            "item": item,
            "village": village,
            "base": base,
            "price": price,
            "pre_tax": pre_tax,
            "tax_percent": round(tax_percent, 2),
            "stock_index": round(stock, 2),
            "demand_index": round(demand, 2),
            "world_factor": round(world_factor, 3),
            "controlled_sources": controlled_sources,
            "blocked_routes": blocked_routes,
        }

    async def set_tax(self, session: AsyncSession, village: str, percent: float) -> float:
        state = await get_world_state(session)
        economy = dict(state.economy or {})
        taxes = dict(economy.get("_taxes", {}))
        value = max(0.0, min(5.0, float(percent)))
        taxes[village.casefold()] = value
        economy["_taxes"] = taxes
        state.economy = economy
        return value

    async def price_history(self, session: AsyncSession, item: str, *, village: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        state = await get_world_state(session)
        rows = list(dict(state.economy or {}).get("_history", []))
        item = item.casefold()
        village_key = village.casefold() if village else None
        filtered = [
            row for row in rows
            if str(row.get("item", "")).casefold() == item
            and (village_key is None or str(row.get("village", "")).casefold() == village_key)
        ]
        return filtered[-max(1, min(int(limit), 100)):]

    async def record_trade(self, session: AsyncSession, item: str, village: str, *, quantity: int, buy: bool) -> dict[str, Any]:
        item, village = item.casefold(), village.casefold()
        state = await get_world_state(session)
        economy = dict(state.economy or {})
        market = dict(economy.get(village, {}))
        stock_key, demand_key = f"{item}:stock", f"{item}:demand"
        stock = float(market.get(stock_key, 1.0))
        demand = float(market.get(demand_key, 1.0))
        delta = min(0.30, max(0.01, quantity * 0.01))
        if buy:
            stock = max(0.35, stock - delta)
            demand = min(2.0, demand + delta * 0.5)
        else:
            stock = min(2.0, stock + delta)
            demand = max(0.55, demand - delta * 0.25)
        market[stock_key], market[demand_key] = stock, demand
        economy[village] = market
        state.economy = economy
        quote = await self.quote(session, item, village)
        history = list(economy.get("_history", []))
        history.append({
            "item": item,
            "village": village,
            "price": quote["price"],
            "quantity": int(quantity),
            "side": "buy" if buy else "sell",
            "tick": int(state.tick),
            "tax_percent": quote["tax_percent"],
            "world_factor": quote["world_factor"],
        })
        economy["_history"] = history[-300:]
        state.economy = economy
        return quote


economy_service_v2 = EconomyServiceV2()
