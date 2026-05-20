"""Tests for fixtures agent."""

from src.agents.fixtures import (
    generate_group_matches,
    generate_knockout_matches,
    load_fixtures,
    count_by_stage,
)


def test_group_match_count():
    """Verify 72 group stage matches are generated (12 groups × 4 teams = 12×6=72)."""
    matches = generate_group_matches()
    assert len(matches) == 72, f"Expected 72 group matches, got {len(matches)}"


def test_group_sizes():
    """Verify each group has 4 teams."""
    from src.agents.fixtures import GROUP_TEAMS, GROUPS

    for group in GROUPS:
        assert len(GROUP_TEAMS[group]) == 4, (
            f"Group {group} has {len(GROUP_TEAMS[group])} teams, expected 4"
        )


def test_knockout_match_count():
    """Verify 32 knockout matches (R32+R16+QF+SF+third+final)."""
    matches = generate_knockout_matches()
    # R32(16) + R16(8) + QF(4) + SF(2) + third(1) + final(1) = 32
    expected_knockout = 32
    assert len(matches) == expected_knockout, (
        f"Expected {expected_knockout} knockout matches, got {len(matches)}"
    )


def test_total_match_count():
    """Verify total of 104 matches (72 group + 32 knockout)."""
    group = generate_group_matches()
    knockout = generate_knockout_matches()
    total = len(group) + len(knockout)
    assert total == 104, f"Expected 104 total matches, got {total}"


def test_bracket_structure():
    """Verify all knockout stages are represented."""
    knockout = generate_knockout_matches()
    stages = {m["stage"] for m in knockout}
    expected_stages = {"r32", "r16", "qf", "sf", "third", "final"}
    assert stages == expected_stages, f"Missing stages: {expected_stages - stages}"


def test_load_fixtures_to_duckdb(tmp_path):
    """Verify fixtures load into DuckDB correctly."""
    db_path = str(tmp_path / "test_wc.db")
    conn = load_fixtures(db_path)

    total = conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
    assert total == 104, f"Expected 104 fixtures in DB, got {total}"

    counts = count_by_stage(conn)
    assert counts["group"] == 72
    assert counts["r32"] == 16
    assert counts["r16"] == 8
    assert counts["qf"] == 4
    assert counts["sf"] == 2
    assert counts["third"] == 1
    assert counts["final"] == 1

    conn.close()


def test_no_duplicate_match_ids():
    """Verify all match IDs are unique."""
    group = generate_group_matches()
    knockout = generate_knockout_matches()
    all_ids = [m["match_id"] for m in group + knockout]
    assert len(all_ids) == len(set(all_ids)), "Duplicate match IDs found"
