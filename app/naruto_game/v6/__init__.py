"""AniGuard 6.0 — мир шиноби, боевые и социальные системы."""

from .catalog import FEATURES_V60, feature_summary
from .director import world_director_v60
from .world import shinobi_world_v60
from . import systems

__all__ = ["FEATURES_V60", "feature_summary", "world_director_v60", "shinobi_world_v60", "systems"]
