from app.integrations.game_systems import mission_state_service, rating_service, world_graph_service
from app.integrations.status import PROJECTS, integration_status


def test_selected_project_registry_has_17_entries():
    assert len(PROJECTS) == 17
    assert len(integration_status()) == 17


def test_world_graph_route_has_endpoints():
    route = world_graph_service.shortest_route("konoha", "kiri")
    assert route[0] == "konoha"
    assert route[-1] == "kiri"


def test_rating_fallback_or_openskill_moves_points_correctly():
    change = rating_service.duel(1000, 1000)
    assert change.winner_after > 1000
    assert change.loser_after < 1000


def test_mission_state_service_can_be_created_without_crash():
    flow = mission_state_service.create("accepted")
    if isinstance(flow, dict):
        assert flow["state"] == "accepted"
    else:
        assert getattr(flow, "state") == "accepted"
