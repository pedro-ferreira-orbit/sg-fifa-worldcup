"""Tests for Poisson match prediction engine and API."""

from fastapi.testclient import TestClient

from src.agents.match_predictions import TeamInputs, build_match_predictions, expected_goals, simulate_match
from src.main import app


def test_expected_goals_reflect_elo_advantage():
    strong = TeamInputs("Strong", 2000, 1, 0.9, 0.95, 23)
    weak = TeamInputs("Weak", 1500, 80, 0.5, 0.6, 18)
    strong_xg, weak_xg = expected_goals(strong, weak)
    assert strong_xg > weak_xg


def test_simulation_probabilities_sum_to_one():
    home = TeamInputs("Home", 1800, 10, 0.8, 0.9, 23)
    away = TeamInputs("Away", 1750, 20, 0.75, 0.85, 22)
    result = simulate_match("M1", home, away, "group", runs=1000)
    total = (
        result["home_win_probability"]
        + result["draw_probability"]
        + result["away_win_probability"]
    )
    assert abs(total - 1.0) < 0.001
    assert result["simulations"] == 1000


def test_build_match_predictions_creates_table(tmp_path):
    conn = build_match_predictions(str(tmp_path / "wc.db"))
    count = conn.execute("SELECT COUNT(*) FROM match_predictions").fetchone()[0]
    assert count == 104
    conn.close()


def test_predictions_ingest_prior_tables(tmp_path):
    conn = build_match_predictions(str(tmp_path / "wc.db"))
    for table in ["fixtures", "teams", "players", "qualification_results"]:
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] > 0
    conn.close()


def test_prediction_probability_columns_are_bounded(tmp_path):
    conn = build_match_predictions(str(tmp_path / "wc.db"))
    row = conn.execute(
        """SELECT MIN(home_win_probability), MAX(home_win_probability),
                  MIN(draw_probability), MAX(draw_probability),
                  MIN(away_win_probability), MAX(away_win_probability)
           FROM match_predictions"""
    ).fetchone()
    assert all(0 <= value <= 1 for value in row)
    conn.close()


def test_api_summary_endpoint(tmp_path):
    db_path = str(tmp_path / "api.db")
    client = TestClient(app)
    response = client.get("/api/matches/summary", params={"db_path": db_path})
    assert response.status_code == 200
    assert response.json()["total_matches"] == 104


def test_api_group_and_knockout_endpoints(tmp_path):
    db_path = str(tmp_path / "api.db")
    client = TestClient(app)
    group = client.get("/api/matches/group_stage", params={"db_path": db_path})
    knockout = client.get("/api/matches/knockout", params={"db_path": db_path})
    assert group.status_code == 200
    assert knockout.status_code == 200
    assert len(group.json()) == 72
    assert len(knockout.json()) == 32
