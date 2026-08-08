from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MissionStateService:
    """Transitions-backed quest lifecycle helper."""

    states = ["accepted", "preparing", "travelling", "battle", "choice", "completed", "failed"]

    def create(self, initial: str = "accepted") -> Any:
        try:
            from transitions import Machine
        except Exception:
            return {"state": initial}

        class MissionFlow:
            pass

        model = MissionFlow()
        machine = Machine(model=model, states=self.states, initial=initial, auto_transitions=False)
        machine.add_transition("prepare", "accepted", "preparing")
        machine.add_transition("depart", "preparing", "travelling")
        machine.add_transition("engage", ["travelling", "choice"], "battle")
        machine.add_transition("decide", ["travelling", "battle"], "choice")
        machine.add_transition("complete", ["battle", "choice"], "completed")
        machine.add_transition("fail", ["preparing", "travelling", "battle", "choice"], "failed")
        return model


class WorldGraphService:
    """NetworkX-backed territory/trade/war graph."""

    def build_default(self) -> Any:
        try:
            import networkx as nx
        except Exception:
            return None
        graph = nx.Graph()
        villages = ["konoha", "suna", "kiri", "kumo", "iwa"]
        for village in villages:
            graph.add_node(village, kind="village")
        routes = [
            ("konoha", "suna", 3), ("konoha", "kumo", 4), ("konoha", "iwa", 4),
            ("suna", "iwa", 3), ("kumo", "iwa", 3), ("kiri", "kumo", 5), ("kiri", "konoha", 5),
        ]
        for left, right, cost in routes:
            graph.add_edge(left, right, cost=cost, blocked=False)
        return graph

    def shortest_route(self, source: str, target: str) -> list[str]:
        graph = self.build_default()
        if graph is None:
            return [source, target] if source != target else [source]
        try:
            import networkx as nx
            return list(nx.shortest_path(graph, source, target, weight="cost"))
        except Exception:
            return []


@dataclass(slots=True)
class RatingChange:
    winner_before: float
    winner_after: float
    loser_before: float
    loser_after: float


class RatingService:
    """OpenSkill-backed PvP rating calculations."""

    def duel(self, winner_mu: float, loser_mu: float) -> RatingChange:
        try:
            from openskill.models import PlackettLuce
            model = PlackettLuce()
            # AniGuard stores leaderboard points around 1000; OpenSkill uses a
            # TrueSkill-like mu scale. Convert to/from that scale.
            winner = model.rating(mu=float(winner_mu) / 40.0, sigma=2.5)
            loser = model.rating(mu=float(loser_mu) / 40.0, sigma=2.5)
            rated = model.rate([[winner], [loser]])
            winner_after = float(rated[0][0].mu) * 40.0
            loser_after = float(rated[1][0].mu) * 40.0
            # Avoid one match causing unreasonable jumps on a small server.
            winner_after = min(winner_mu + 45.0, max(winner_mu + 8.0, winner_after))
            loser_after = max(loser_mu - 35.0, min(loser_mu - 6.0, loser_after))
            return RatingChange(winner_mu, winner_after, loser_mu, loser_after)
        except Exception:
            # Safe fallback preserves old gameplay if OpenSkill is unavailable.
            return RatingChange(winner_mu, winner_mu + 20.0, loser_mu, max(700.0, loser_mu - 10.0))


mission_state_service = MissionStateService()
world_graph_service = WorldGraphService()
rating_service = RatingService()
