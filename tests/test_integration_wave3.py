"""Integration tests for Wave 3: full qualification → matches → tournament → awards pipeline.

These tests validate the API contracts between Wave 1+2 agents and the expected
inputs for the Wave 3 Tournament Simulation and Awards agents.
"""

import duckdb

import pytest
from fastapi.testclient import TestClient

from src.agents.fixtures import load_fixtures
from src.agents.match_predictions import build_match_predictions
from src.agents.player_analysis import load_player_analysis
from src.agents.qualification import load_qualification_results, predict_qualified
from src.agents.team_analysis import load_team_analysis
from src.main import app


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def db_wave1(tmp_path):
    """Wave 1: fixtures only."""
    db_path = str(tmp_path / "wave1.db")
    conn = load_fixtures(db_path)
    yield conn
    conn.close()


@pytest.fixture
def db_wave2_path(tmp_path):
    """Build Wave 2 pipeline; return path (not open connection) for API tests."""
    db_path = str(tmp_path / "wave2.db")
    build_match_predictions(db_path)
    return db_path


@pytest.fixture
def db_wave2(tmp_path):
    """Wave 2: qualification + match predictions (full pipeline)."""
    db_path = str(tmp_path / "wave2.db")
    conn = build_match_predictions(db_path)
    yield conn
    conn.close()


@pytest.fixture
def db_full(tmp_path):
    """Full Wave 1+2 pipeline: qualification → match predictions → player + team analysis.

    Load order matters due to FK constraints (player_profiles.team_name → team_profiles.team_name):
      1. load_qualification_results  – populates qualification_results
      2. build_match_predictions      – populates fixtures, teams, players, match_predictions
      3. load_player_analysis         – calls load_team_analysis internally, then player_profiles/stats
    """
    db_path = str(tmp_path / "full.db")
    load_qualification_results(db_path)
    build_match_predictions(db_path)
    conn = load_player_analysis(db_path)
    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# Wave 1 endpoint tests
# ---------------------------------------------------------------------------


def test_fixtures_endpoints_returns_104_matches(tmp_path):
    """GET /api/matches/group_stage returns 72; GET /api/matches/knockout returns 32."""
    db_path = str(tmp_path / "wc.db")
    load_fixtures(db_path)
    client = TestClient(app)
    group = client.get("/api/matches/group_stage", params={"db_path": db_path})
    knockout = client.get("/api/matches/knockout", params={"db_path": db_path})
    assert group.status_code == 200
    assert knockout.status_code == 200
    assert len(group.json()) == 72, "Expected 72 group matches"
    assert len(knockout.json()) == 32, "Expected 32 knockout matches"


def test_fixtures_table_row_counts(db_wave1):
    """DuckDB fixtures table contains exactly 104 rows across all stages."""
    total = db_wave1.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
    assert total == 104


def test_fixtures_group_stage_has_12_groups(db_wave1):
    """Group stage contains all 12 groups A–L."""
    groups = {
        r[0]
        for r in db_wave1.execute(
            "SELECT DISTINCT group_name FROM fixtures WHERE stage = 'group'"
        ).fetchall()
    }
    assert groups == {"A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"}


def test_fixtures_knockout_stages_are_complete(db_wave1):
    """All knockout stages (r32, r16, qf, sf, third, final) present."""
    stages = {
        r[0]
        for r in db_wave1.execute(
            "SELECT DISTINCT stage FROM fixtures WHERE stage != 'group'"
        ).fetchall()
    }
    assert stages == {"r32", "r16", "qf", "sf", "third", "final"}


# ---------------------------------------------------------------------------
# Qualification (Wave 1) → Match Predictions (Wave 2) contract
# ---------------------------------------------------------------------------


def test_qualification_48_teams_feed_match_predictions(db_wave2):
    """Match predictions cover all 104 fixture teams across all tournament stages.

    Note: qualification_results and fixtures are populated from independent
    48-team sources (predict_qualified() vs GROUP_TEAMS).  The contract verified
    here is that match_predictions covers every team present in the fixtures,
    which is the complete set of tournament participants.
    """
    all_fixture_teams = {
        t
        for row in db_wave2.execute(
            "SELECT DISTINCT home_team FROM fixtures UNION ALL SELECT DISTINCT away_team FROM fixtures"
        ).fetchall()
        for t in row
    }
    match_teams = {
        t
        for row in db_wave2.execute(
            "SELECT home_team, away_team FROM match_predictions"
        ).fetchall()
        for t in row
    }
    missing = all_fixture_teams - match_teams
    assert not missing, f"Fixture teams missing from match_predictions: {missing}"
    assert len(match_teams) == 48, f"Expected 48 teams in match_predictions, got {len(match_teams)}"


def test_qualification_paths_are_modelled(db_wave2):
    """Qualification paths (host/direct/playoff) are reflected in confidence scores."""
    paths = {
        r[0]
        for r in db_wave2.execute(
            "SELECT DISTINCT path FROM qualification_results"
        ).fetchall()
    }
    assert "host auto-qualification" in paths
    assert any("playoff" in p for p in paths)


def test_match_predictions_probabilities_bounded(db_wave2):
    """All outcome probabilities are in [0, 1] and sum ≈ 1 per match."""
    rows = db_wave2.execute(
        """SELECT home_win_probability, draw_probability, away_win_probability
           FROM match_predictions"""
    ).fetchall()
    for home_win, draw, away_win in rows:
        assert 0 <= home_win <= 1
        assert 0 <= draw <= 1
        assert 0 <= away_win <= 1
        assert abs(home_win + draw + away_win - 1.0) < 0.001


def test_match_predictions_stage_counts(db_wave2):
    """match_predictions has correct row counts per tournament stage."""
    counts = {
        r[0]: r[1]
        for r in db_wave2.execute(
            "SELECT stage, COUNT(*) FROM match_predictions GROUP BY stage"
        ).fetchall()
    }
    assert counts.get("group") == 72
    assert counts.get("r32") == 16
    assert counts.get("r16") == 8
    assert counts.get("qf") == 4
    assert counts.get("sf") == 2
    assert counts.get("third") == 1
    assert counts.get("final") == 1


# ---------------------------------------------------------------------------
# Player & Team Analysis integration
# ---------------------------------------------------------------------------


def test_player_analysis_integrates_with_qualification(db_full):
    """Player profiles reference team names that exist in qualification_results."""
    player_teams = {
        r[0]
        for r in db_full.execute(
            "SELECT DISTINCT team_name FROM player_profiles"
        ).fetchall()
    }
    qual_teams = {
        r[0] for r in db_full.execute("SELECT team_name FROM qualification_results").fetchall()
    }
    assert player_teams <= qual_teams, "Player profile teams must be subset of qualified teams"


def test_team_metrics_elo_consistent_with_qualification(db_full):
    """Team Elo ratings in team_profiles correlate with qualification confidence."""
    # elo_rating lives in team_profiles; team_metrics holds the strength metrics
    rows = db_full.execute(
        """SELECT t.team_name, p.elo_rating, q.confidence
           FROM team_metrics t
           JOIN team_profiles p ON p.team_name = t.team_name
           JOIN qualification_results q ON q.team_name = t.team_name
           ORDER BY q.confidence DESC
           LIMIT 10"""
    ).fetchall()
    # Higher confidence should generally correlate with higher Elo (monotonic)
    elos = [r[1] for r in rows]
    assert elos == sorted(elos, reverse=True), "Top confidence teams should have highest Elo"


def test_head_to_head_records_match_pair_count(db_full):
    """Number of head-to-head records equals C(48,2) = 1128."""
    count = db_full.execute("SELECT COUNT(*) FROM head_to_head_records").fetchone()[0]
    expected = 48 * 47 // 2
    assert count == expected, f"Expected {expected} head-to-head records, got {count}"


def test_player_profiles_key_players_flagged_per_team(db_full):
    """Each team has exactly 5 key players flagged in player_profiles."""
    rows = db_full.execute(
        "SELECT team_name, COUNT(*) FROM player_profiles WHERE is_key_player = true GROUP BY team_name"
    ).fetchall()
    assert all(r[1] == 5 for r in rows), "Each team should have exactly 5 key players"


# ---------------------------------------------------------------------------
# API contract: /api/matches/ → /api/tournament/ (expected Wave 3 contract)
# ---------------------------------------------------------------------------


def test_matches_summary_includes_all_stages(db_wave2_path):
    """GET /api/matches/summary covers every stage present in match_predictions."""
    client = TestClient(app)
    response = client.get("/api/matches/summary", params={"db_path": db_wave2_path})
    assert response.status_code == 200
    data = response.json()
    stages_in_summary = {s["stage"] for s in data["stages"]}
    expected = {"group", "r32", "r16", "qf", "sf", "third", "final"}
    assert stages_in_summary == expected


def test_tournament_sim_input_contract_group_to_knockout(db_full):
    """Knockout match IDs in match_predictions exist in fixtures table.

    The Tournament Simulation Agent (Wave 3) will consume match_predictions
    to resolve the group stage, then feed winners into R32 seed positions.
    This validates that the data needed for that contract is present.
    """
    knockout_rows = db_full.execute(
        "SELECT match_id, home_team, away_team, stage FROM match_predictions WHERE stage != 'group'"
    ).fetchall()
    fixture_ids = {r[0] for r in db_full.execute("SELECT match_id FROM fixtures").fetchall()}
    assert len(knockout_rows) == 32, f"Expected 32 knockout matches, got {len(knockout_rows)}"
    for match_id, home, away, stage in knockout_rows:
        assert match_id in fixture_ids, f"Knockout match_id {match_id} not in fixtures"
        assert home is not None and away is not None


# ---------------------------------------------------------------------------
# Awards Agent input contract
# ---------------------------------------------------------------------------


def test_awards_agent_can_rank_golden_ball_candidates(db_full):
    """Player stats contain all fields needed for Golden Ball scoring."""
    required = {"goals", "assists", "minutes_played", "composite_rating"}
    stat_cols = {r[0] for r in db_full.execute("DESCRIBE player_stats").fetchall()}
    assert required <= stat_cols, f"Missing player_stats columns: {required - stat_cols}"


def test_awards_agent_golden_boot_tiebreaker_columns_exist(db_full):
    """player_stats has goals and assists columns for Golden Boot ranking."""
    cols = {r[0] for r in db_full.execute("DESCRIBE player_stats").fetchall()}
    assert "goals" in cols and "assists" in cols


def test_goalkeeper_stats_for_golden_glove(db_full):
    """Goalkeepers (GK) are present in player_profiles with linked player_stats."""
    gk_ids = {
        r[0]
        for r in db_full.execute(
            "SELECT player_id FROM player_profiles WHERE position = 'GK'"
        ).fetchall()
    }
    gk_stats = {r[0] for r in db_full.execute("SELECT player_id FROM player_stats").fetchall()}
    assert gk_ids <= gk_stats, "All GK player_ids must have stats entries"


def test_awards_rising_star_filter_available(db_full):
    """Rising stars are flagged in player_profiles for Young Player award."""
    rising = db_full.execute(
        "SELECT COUNT(*) FROM player_profiles WHERE is_rising_star = true"
    ).fetchone()[0]
    assert rising >= 48, f"Expected at least 48 rising stars (1-2 per team), got {rising}"


# ---------------------------------------------------------------------------
# End-to-end pipeline health
# ---------------------------------------------------------------------------


def test_full_wave2_pipeline_produces_all_tables(tmp_path):
    """After loading Wave 1+2, all expected tables are non-empty."""
    db_path = str(tmp_path / "e2e.db")
    load_qualification_results(db_path)
    build_match_predictions(db_path)
    conn = duckdb.connect(db_path)
    expected_tables = [
        "fixtures",
        "qualification_results",
        "match_predictions",
        "teams",
        "players",
    ]
    for table in expected_tables:
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert count > 0, f"Table {table} is empty"
    conn.close()


def test_health_endpoint_always_200():
    """FastAPI /health endpoint returns 200 regardless of DB state."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
