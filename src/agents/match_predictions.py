"""Poisson match prediction engine backed by DuckDB."""

from __future__ import annotations

from dataclasses import dataclass
import math
from uuid import uuid5, NAMESPACE_URL

import duckdb
import numpy as np
import polars as pl

from src.agents.fixtures import generate_group_matches, generate_knockout_matches
from src.agents.qualification import TEAMS, predict_qualified
from src.db.schema import init_schema

MODEL_VERSION = "poisson-elo-v1"


@dataclass(frozen=True)
class TeamInputs:
    name: str
    elo: float
    fifa_rank: int
    squad_quality: float
    qualified_confidence: float
    player_count: int


def _ensure_inputs(conn: duckdb.DuckDBPyConnection) -> None:
    """Ensure prior-domain tables contain usable rows for local/demo runs."""
    init_schema(conn)
    tables = {row[0] for row in conn.execute("SHOW TABLES").fetchall()}
    if "fixtures" not in tables or conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0] == 0:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fixtures (
                match_id TEXT PRIMARY KEY, date DATE NOT NULL, kickoff_time TEXT,
                home_team TEXT NOT NULL, away_team TEXT NOT NULL, stage TEXT NOT NULL,
                group_name CHAR(1), venue_id TEXT, venue_city TEXT
            )
        """)
        for match in generate_group_matches() + generate_knockout_matches():
            conn.execute(
                """INSERT INTO fixtures
                (match_id, date, kickoff_time, home_team, away_team, stage, group_name, venue_id, venue_city)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    match["match_id"],
                    match["date"],
                    match["kickoff_time"],
                    match["home_team"],
                    match["away_team"],
                    match["stage"],
                    match["group_name"],
                    match["venue_id"],
                    match["venue_city"],
                ],
            )
    if conn.execute("SELECT COUNT(*) FROM qualification_results").fetchone()[0] == 0:
        for row in predict_qualified():
            conn.execute(
                """INSERT INTO qualification_results
                (team_name, confederation, path, confidence, qualified_rank, model_version, source)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    row["team_name"],
                    row["confederation"],
                    row["path"],
                    row["confidence"],
                    row["qualified_rank"],
                    row["model_version"],
                    row["source"],
                ],
            )
    if conn.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 0:
        for idx, team in enumerate(TEAMS, start=1):
            conn.execute(
                "INSERT INTO teams (team_id, name, fifa_rank) VALUES (?, ?, ?)",
                [team.name.lower().replace(" ", "-"), team.name, idx],
            )
        fixture_teams = {
            row[0]
            for row in conn.execute(
                "SELECT home_team FROM fixtures UNION SELECT away_team FROM fixtures"
            ).fetchall()
        }
        known = {team.name for team in TEAMS}
        for idx, name in enumerate(sorted(fixture_teams - known), start=len(TEAMS) + 1):
            conn.execute(
                "INSERT INTO teams (team_id, name, fifa_rank) VALUES (?, ?, ?)",
                [name.lower().replace(" ", "-"), name, idx],
            )
    if conn.execute("SELECT COUNT(*) FROM players").fetchone()[0] == 0:
        for team in TEAMS:
            team_id = team.name.lower().replace(" ", "-")
            for i in range(1, 12):
                conn.execute(
                    "INSERT INTO players (player_id, name, team_id, position, age) VALUES (?, ?, ?, ?, ?)",
                    [f"{team_id}-{i}", f"{team.name} Player {i}", team_id, "starter", 25 + i % 8],
                )


def _team_inputs(conn: duckdb.DuckDBPyConnection) -> dict[str, TeamInputs]:
    ratings = {t.name: t for t in TEAMS}
    rows = conn.execute(
        """
        SELECT t.name, COALESCE(t.fifa_rank, 99) AS fifa_rank,
               COALESCE(q.confidence, 0.5) AS confidence,
               COUNT(p.player_id) AS player_count
        FROM teams t
        LEFT JOIN qualification_results q ON q.team_name = t.name
        LEFT JOIN players p ON p.team_id = t.team_id
        GROUP BY t.name, t.fifa_rank, q.confidence
        """
    ).fetchall()
    return {
        name: TeamInputs(
            name=name,
            elo=float(ratings[name].elo if name in ratings else 1500),
            fifa_rank=int(rank),
            squad_quality=float(ratings[name].squad_quality if name in ratings else 0.55),
            qualified_confidence=float(confidence),
            player_count=int(player_count),
        )
        for name, rank, confidence, player_count in rows
    }


def expected_goals(home: TeamInputs, away: TeamInputs) -> tuple[float, float]:
    """Elo-adjusted expected goals with small squad and qualification priors."""
    home_edge = 65
    diff = (home.elo + home_edge) - away.elo
    base_home, base_away = 1.42, 1.12
    home_xg = base_home * math.exp(diff / 900)
    away_xg = base_away * math.exp(-diff / 900)
    home_xg *= 0.9 + home.squad_quality * 0.18 + min(home.player_count, 26) / 260
    away_xg *= 0.9 + away.squad_quality * 0.18 + min(away.player_count, 26) / 260
    home_xg *= 0.95 + home.qualified_confidence * 0.08
    away_xg *= 0.95 + away.qualified_confidence * 0.08
    return round(max(0.2, home_xg), 3), round(max(0.2, away_xg), 3)


def simulate_match(
    match_id: str,
    home: TeamInputs,
    away: TeamInputs,
    stage: str,
    runs: int = 1000,
) -> dict[str, float | int | str]:
    home_xg, away_xg = expected_goals(home, away)
    seed = int.from_bytes(match_id.encode()[:8].ljust(8, b"0"), "little") % (2**32)
    rng = np.random.default_rng(seed)
    home_goals = rng.poisson(home_xg, runs)
    away_goals = rng.poisson(away_xg, runs)
    home_wins = home_goals > away_goals
    away_wins = away_goals > home_goals
    draws = home_goals == away_goals
    if stage == "group":
        home_adv, away_adv = home_wins + draws * 0.5, away_wins + draws * 0.5
    else:
        shootout_home = rng.random(runs) < (1 / (1 + math.pow(10, (away.elo - home.elo) / 400)))
        home_adv = home_wins | (draws & shootout_home)
        away_adv = away_wins | (draws & ~shootout_home)
    return {
        "home_expected_goals": home_xg,
        "away_expected_goals": away_xg,
        "home_win_probability": round(float(home_wins.mean()), 4),
        "draw_probability": round(float(draws.mean()), 4),
        "away_win_probability": round(float(away_wins.mean()), 4),
        "home_advancement_probability": round(float(np.mean(home_adv)), 4),
        "away_advancement_probability": round(float(np.mean(away_adv)), 4),
        "simulations": runs,
    }


def build_match_predictions(db_path: str = "wc2026.db", runs: int = 1000) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(db_path)
    _ensure_inputs(conn)
    teams = _team_inputs(conn)
    fixture_result = conn.execute("SELECT * FROM fixtures")
    fixture_cols = [col[0] for col in fixture_result.description]
    fixtures = pl.DataFrame([dict(zip(fixture_cols, row)) for row in fixture_result.fetchall()])
    conn.execute("DELETE FROM match_predictions")
    for row in fixtures.iter_rows(named=True):
        home, away = teams[row["home_team"]], teams[row["away_team"]]
        pred = simulate_match(row["match_id"], home, away, row["stage"], runs)
        conn.execute(
            """INSERT INTO match_predictions
            (prediction_id, match_id, home_team, away_team, stage, group_name,
             home_expected_goals, away_expected_goals, home_win_probability, draw_probability,
             away_win_probability, home_advancement_probability, away_advancement_probability,
             simulations, model_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                str(uuid5(NAMESPACE_URL, f"{MODEL_VERSION}:{row['match_id']}")),
                row["match_id"],
                row["home_team"],
                row["away_team"],
                row["stage"],
                row["group_name"],
                pred["home_expected_goals"],
                pred["away_expected_goals"],
                pred["home_win_probability"],
                pred["draw_probability"],
                pred["away_win_probability"],
                pred["home_advancement_probability"],
                pred["away_advancement_probability"],
                pred["simulations"],
                MODEL_VERSION,
            ],
        )
    return conn


if __name__ == "__main__":
    con = build_match_predictions()
    print(f"Loaded {con.execute('SELECT COUNT(*) FROM match_predictions').fetchone()[0]} predictions")
