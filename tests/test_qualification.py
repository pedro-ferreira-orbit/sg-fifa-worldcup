"""Tests for the qualification prediction agent."""

from src.agents.qualification import (
    HOSTS,
    predict_qualified,
    load_qualification_results,
    win_probability,
)
from src.agents.qualification import TeamRating


def test_predicts_exactly_48_qualified_teams():
    results = predict_qualified()
    assert len(results) == 48
    assert len({row["team_name"] for row in results}) == 48
    assert all(0 <= row["confidence"] <= 1 for row in results)


def test_hosts_auto_qualify_with_high_confidence():
    results = {row["team_name"]: row for row in predict_qualified()}
    for host in HOSTS:
        assert results[host]["path"] == "host auto-qualification"
        assert results[host]["confidence"] == 0.99


def test_all_six_confederation_paths_present():
    confederations = {row["confederation"] for row in predict_qualified()}
    assert confederations == {"AFC", "CAF", "CONCACAF", "CONMEBOL", "OFC", "UEFA"}


def test_inter_confederation_playoff_adds_two_winners():
    playoff = [row for row in predict_qualified() if row["path"] == "inter-confederation playoff"]
    assert len(playoff) == 2
    assert {row["team_name"] for row in playoff} == {"Venezuela", "South Africa"}


def test_uefa_playoff_paths_are_modelled():
    uefa_playoffs = [row for row in predict_qualified() if row["path"] == "UEFA playoff path"]
    assert len(uefa_playoffs) == 4


def test_home_advantage_increases_match_probability():
    a = TeamRating("A", "TEST", 1600, 0.5, 0.5)
    b = TeamRating("B", "TEST", 1600, 0.5, 0.5)
    assert win_probability(a, b, a_home=True) > win_probability(a, b, a_home=False)


def test_loads_qualification_results_to_duckdb(tmp_path):
    conn = load_qualification_results(str(tmp_path / "qualification.db"))
    total = conn.execute("SELECT COUNT(*) FROM qualification_results").fetchone()[0]
    confeds = conn.execute(
        "SELECT COUNT(DISTINCT confederation) FROM qualification_results"
    ).fetchone()[0]
    assert total == 48
    assert confeds == 6
    conn.close()
