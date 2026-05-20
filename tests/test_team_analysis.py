import math

from src.agents.team_analysis import (
    MODEL_VERSION,
    build_head_to_head_records,
    build_team_profiles,
    load_team_analysis,
)


def test_build_team_profiles_returns_48_complete_teams():
    profiles = build_team_profiles()

    assert len(profiles) == 48
    assert len({profile.team_name for profile in profiles}) == 48
    assert all(profile.tactical_style and profile.squad_profile for profile in profiles)


def test_strength_metrics_are_bounded_and_complete():
    for profile in build_team_profiles():
        metrics = [
            profile.attack_rating,
            profile.defense_rating,
            profile.midfield_control,
            profile.set_piece_threat,
            profile.form_rating,
            profile.overall_strength,
        ]
        assert all(0 <= metric <= 1 for metric in metrics)
        assert all(math.isfinite(metric) for metric in metrics)


def test_tactical_styles_cover_multiple_archetypes():
    styles = {profile.tactical_style for profile in build_team_profiles()}

    assert len(styles) >= 3
    assert {"possession-based", "structured possession"} & styles


def test_host_nations_receive_host_profile_boost():
    hosts = {profile.team_name: profile for profile in build_team_profiles() if profile.is_host}

    assert set(hosts) == {"Canada", "Mexico", "United States"}
    assert all(profile.squad_profile == "host-balanced" for profile in hosts.values())
    assert all(profile.form_rating >= 0.95 for profile in hosts.values())


def test_head_to_head_records_cover_every_pair():
    profiles = build_team_profiles()
    records = build_head_to_head_records(profiles)

    assert len(records) == len(profiles) * (len(profiles) - 1) // 2
    assert all(record["team_a"] != record["team_b"] for record in records)
    assert all(
        record["matches"] == record["team_a_wins"] + record["draws"] + record["team_b_wins"]
        for record in records
    )


def test_load_team_analysis_populates_duckdb_tables(tmp_path):
    conn = load_team_analysis(str(tmp_path / "worldcup.duckdb"))

    assert conn.execute("SELECT COUNT(*) FROM team_profiles").fetchone()[0] == 48
    assert conn.execute("SELECT COUNT(*) FROM team_metrics").fetchone()[0] == 48
    assert conn.execute("SELECT COUNT(*) FROM head_to_head_records").fetchone()[0] == 1128
    assert (
        conn.execute(
            "SELECT COUNT(*) FROM team_profiles WHERE model_version = ?", [MODEL_VERSION]
        ).fetchone()[0]
        == 48
    )
    conn.close()
