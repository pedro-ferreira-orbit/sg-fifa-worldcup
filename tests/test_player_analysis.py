import math

from fastapi.testclient import TestClient

from src.agents.player_analysis import (
    MODEL_VERSION,
    POSITION_SLOTS,
    build_player_profiles,
    compute_composite_rating,
    Player,
    key_players,
    load_player_analysis,
    read_player_csv,
    squad_comparisons,
    top_scorers,
)
from src.main import app


def test_build_player_profiles_covers_48_full_squads():
    players = build_player_profiles()

    assert len(players) == 48 * 26
    assert len({player.player_id for player in players}) == 48 * 26
    assert all(
        len([p for p in players if p.team_name == team]) == 26
        for team in {p.team_name for p in players}
    )


def test_each_team_has_required_position_mix():
    players = build_player_profiles()

    for team in {player.team_name for player in players}:
        positions = [player.position for player in players if player.team_name == team]
        assert positions.count("GK") == POSITION_SLOTS.count("GK")
        assert positions.count("DEF") == POSITION_SLOTS.count("DEF")
        assert positions.count("MID") == POSITION_SLOTS.count("MID")
        assert positions.count("FWD") == POSITION_SLOTS.count("FWD")


def test_player_metrics_are_bounded_and_finite():
    for player in build_player_profiles():
        assert 0 <= player.goals <= 18
        assert 0 <= player.assists <= 14
        assert 0 <= player.minutes_played <= 3420
        assert 0 <= player.pass_completion <= 1
        assert 0 <= player.composite_rating <= 1
        assert math.isfinite(player.composite_rating)


def test_position_weighting_changes_composite_rating_priorities():
    players = build_player_profiles()
    keeper = next(player for player in players if player.position == "GK")
    forward_like_keeper = keeper.__class__(**{**keeper.__dict__, "position": "FWD"})

    assert compute_composite_rating(keeper) != compute_composite_rating(forward_like_keeper)


def test_top_five_key_players_are_identified_per_team():
    players = build_player_profiles()

    for team in {player.team_name for player in players}:
        team_players = [player for player in players if player.team_name == team]
        key_players = [player for player in team_players if player.is_key_player]
        expected = sorted(team_players, key=lambda player: player.composite_rating, reverse=True)[
            :5
        ]
        assert {player.player_id for player in key_players} == {
            player.player_id for player in expected
        }


def test_rising_stars_are_young_and_present_for_each_team():
    players = build_player_profiles()

    for team in {player.team_name for player in players}:
        rising_stars = [
            player for player in players if player.team_name == team and player.is_rising_star
        ]
        assert 1 <= len(rising_stars) <= 2
        assert all(player.age <= 23 for player in rising_stars)


def test_load_player_analysis_populates_duckdb_tables(tmp_path):
    conn = load_player_analysis(str(tmp_path / "worldcup.duckdb"))

    assert conn.execute("SELECT COUNT(*) FROM player_profiles").fetchone()[0] == 1248
    assert conn.execute("SELECT COUNT(*) FROM player_stats").fetchone()[0] == 1248
    assert (
        conn.execute("SELECT COUNT(*) FROM player_profiles WHERE is_key_player").fetchone()[0]
        == 48 * 5
    )
    assert (
        conn.execute(
            "SELECT COUNT(*) FROM player_stats WHERE model_version = ?", [MODEL_VERSION]
        ).fetchone()[0]
        == 1248
    )
    conn.close()


def test_player_schema_and_generated_records_include_required_fields():
    player = Player(
        player_id="example-1",
        name="Example Player",
        team="Example FC",
        position="MID",
        age=24,
        caps=12,
        goals=3,
        assists=4,
        fifa_rating=81,
    )
    generated = read_player_csv()

    assert player.fifa_rating == 81
    assert len(generated) == 48 * 26
    assert generated[0].caps >= 0


def test_player_analytical_queries_return_polars_frames(tmp_path):
    conn = load_player_analysis(str(tmp_path / "worldcup.duckdb"))

    assert top_scorers(conn, 3).height == 3
    assert key_players(conn, 2).height == 48 * 2
    assert squad_comparisons(conn).height == 48
    conn.close()


def test_players_api_summary_and_detail_endpoints():
    client = TestClient(app)

    summary = client.get("/api/players/")
    detail = client.get("/api/players/argentina-01")
    missing = client.get("/api/players/not-found")

    assert summary.status_code == 200
    assert len(summary.json()["top_scorers"]) == 5
    assert detail.status_code == 200
    assert detail.json()["player_id"] == "argentina-01"
    assert missing.status_code == 404
