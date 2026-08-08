"""AniGuard Naruto MMO V5.5 services.

Modules are intentionally not imported eagerly here: several services depend on the
application database/runtime. Keeping the package lightweight avoids circular imports
when legacy game modules import a single V5.5 helper such as PvP matchmaking.
"""

__all__ = [
    "director",
    "economy",
    "lineage",
    "missions",
    "npc_memory",
    "pvp",
    "wars",
    "world",
]
