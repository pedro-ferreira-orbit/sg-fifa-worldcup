"""Player analysis agent for projected 2026 World Cup squads."""

from __future__ import annotations

from dataclasses import dataclass, replace
import re

import duckdb
import polars as pl
from pydantic import BaseModel, Field

from src.agents.team_analysis import TeamProfile, build_team_profiles, load_team_analysis

MODEL_VERSION = "player-analysis-v1"
SQUAD_SIZE = 26
POSITION_SLOTS = ["GK"] * 3 + ["DEF"] * 8 + ["MID"] * 8 + ["FWD"] * 7
POSITION_WEIGHTS = {
    "GK": {
        "saves": 0.52,
        "minutes": 0.20,
        "pass": 0.18,
        "goals": 0.02,
        "assists": 0.03,
        "tackles": 0.05,
    },
    "DEF": {
        "tackles": 0.36,
        "minutes": 0.22,
        "pass": 0.20,
        "goals": 0.06,
        "assists": 0.08,
        "saves": 0.08,
    },
    "MID": {
        "pass": 0.32,
        "assists": 0.24,
        "minutes": 0.18,
        "tackles": 0.14,
        "goals": 0.10,
        "saves": 0.02,
    },
    "FWD": {
        "goals": 0.40,
        "assists": 0.20,
        "minutes": 0.14,
        "pass": 0.12,
        "tackles": 0.10,
        "saves": 0.04,
    },
}


class Player(BaseModel):
    player_id: str
    name: str = Field(min_length=1)
    team: str = Field(min_length=1)
    position: str = Field(min_length=1)
    age: int = Field(ge=16, le=45)
    caps: int = Field(ge=0)
    goals: int = Field(ge=0)
    assists: int = Field(ge=0)
    fifa_rating: int = Field(ge=1, le=99)
    source: str = "generated"


@dataclass(frozen=True)
class PlayerProfile:
    player_id: str
    player_name: str
    team_name: str
    position: str
    age: int
    goals: int
    assists: int
    minutes_played: int
    pass_completion: float
    tackles: int
    saves: int
    composite_rating: float
    is_rising_star: bool = False
    is_key_player: bool = False


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def compute_composite_rating(player: PlayerProfile) -> float:
    weights = POSITION_WEIGHTS[player.position]
    components = {
        "goals": min(player.goals / 18, 1),
        "assists": min(player.assists / 14, 1),
        "minutes": min(player.minutes_played / 3420, 1),
        "pass": player.pass_completion,
        "tackles": min(player.tackles / 95, 1),
        "saves": min(player.saves / 120, 1),
    }
    return round(sum(components[key] * weight for key, weight in weights.items()), 3)


def _player_for(team: TeamProfile, squad_no: int, position: str) -> PlayerProfile:
    seed = team.fifa_rank * 31 + squad_no * 17
    starter_bonus = 1 if squad_no <= 11 else 0
    age = 19 + seed % 16 if squad_no <= 20 else 18 + seed % 6
    minutes = 900 + starter_bonus * 1320 + seed % 900
    goals = (
        0
        if position == "GK"
        else max(0, int((team.attack_rating * (seed % 19)) / (5 if position == "FWD" else 10)))
    )
    assists = (
        0
        if position == "GK"
        else max(0, int((team.midfield_control * (seed % 15)) / (6 if position == "MID" else 9)))
    )
    tackles = int((team.defense_rating * (seed % 80)) + (24 if position in {"DEF", "MID"} else 6))
    saves = int((team.defense_rating * (seed % 90)) + 28) if position == "GK" else seed % 4
    pass_completion = round(
        min(0.96, 0.62 + team.midfield_control * 0.24 + (seed % 10) / 100),
        3,
    )
    player = PlayerProfile(
        player_id=f"{_slug(team.team_name)}-{squad_no:02d}",
        player_name=f"{team.team_name} Player {squad_no:02d}",
        team_name=team.team_name,
        position=position,
        age=age,
        goals=goals,
        assists=assists,
        minutes_played=minutes,
        pass_completion=pass_completion,
        tackles=tackles,
        saves=saves,
        composite_rating=0,
    )
    return replace(player, composite_rating=compute_composite_rating(player))


def build_player_profiles(teams: list[TeamProfile] | None = None) -> list[PlayerProfile]:
    players = [
        _player_for(team, squad_no, position)
        for team in (teams or build_team_profiles())
        for squad_no, position in enumerate(POSITION_SLOTS, start=1)
    ]
    by_team: dict[str, list[PlayerProfile]] = {}
    for player in players:
        by_team.setdefault(player.team_name, []).append(player)

    marked: list[PlayerProfile] = []
    for team_players in by_team.values():
        key_ids = {
            p.player_id
            for p in sorted(team_players, key=lambda p: p.composite_rating, reverse=True)[:5]
        }
        rising_ids = {
            p.player_id
            for p in sorted(
                (p for p in team_players if p.age <= 23),
                key=lambda p: p.composite_rating,
                reverse=True,
            )[:2]
        }
        marked.extend(
            replace(
                p, is_key_player=p.player_id in key_ids, is_rising_star=p.player_id in rising_ids
            )
            for p in team_players
        )
    return marked


def load_player_analysis(db_path: str = "wc2026.db") -> duckdb.DuckDBPyConnection:
    conn = load_team_analysis(db_path)
    players = build_player_profiles()
    conn.execute("DELETE FROM player_stats")
    conn.execute("DELETE FROM player_profiles")
    conn.executemany(
        """INSERT INTO player_profiles
        (player_id, player_name, team_name, position, age, is_rising_star, is_key_player, model_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                p.player_id,
                p.player_name,
                p.team_name,
                p.position,
                p.age,
                p.is_rising_star,
                p.is_key_player,
                MODEL_VERSION,
            )
            for p in players
        ],
    )
    conn.executemany(
        """INSERT INTO player_stats
        (player_id, goals, assists, minutes_played, pass_completion, tackles, saves, composite_rating, model_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                p.player_id,
                p.goals,
                p.assists,
                p.minutes_played,
                p.pass_completion,
                p.tackles,
                p.saves,
                p.composite_rating,
                MODEL_VERSION,
            )
            for p in players
        ],
    )
    return conn


def _to_player(profile: PlayerProfile) -> Player:
    return Player(
        player_id=profile.player_id,
        name=profile.player_name,
        team=profile.team_name,
        position=profile.position,
        age=profile.age,
        caps=max(0, profile.minutes_played // 90),
        goals=profile.goals,
        assists=profile.assists,
        fifa_rating=min(99, 60 + round(profile.composite_rating * 35)),
    )


def read_player_csv() -> list[Player]:
    """Return validated player records from generated scaffold data."""
    return [_to_player(profile) for profile in build_player_profiles()]


def load_players(db_path: str = "wc2026.db") -> duckdb.DuckDBPyConnection:
    """Backward-compatible API loader for FastAPI routes."""
    return load_player_analysis(db_path)


def _query_frame(
    conn: duckdb.DuckDBPyConnection, query: str, params: list[object] | None = None
) -> pl.DataFrame:
    cursor = conn.execute(query, params or [])
    columns = [column[0] for column in cursor.description]
    return pl.DataFrame(cursor.fetchall(), schema=columns, orient="row")


def top_scorers(conn: duckdb.DuckDBPyConnection, limit: int = 10):
    return _query_frame(
        conn,
        """
        SELECT p.player_id, p.player_name, p.team_name, p.position, s.goals, s.assists,
               s.composite_rating
        FROM player_profiles p
        JOIN player_stats s USING (player_id)
        ORDER BY s.goals DESC, s.assists DESC, s.composite_rating DESC
        LIMIT ?
        """,
        [limit],
    )


def key_players(conn: duckdb.DuckDBPyConnection, limit_per_team: int = 5):
    return _query_frame(
        conn,
        """
        SELECT *
        FROM (
            SELECT p.player_id, p.player_name, p.team_name, p.position, p.is_rising_star,
                   s.composite_rating,
                   row_number() OVER (
                       PARTITION BY p.team_name ORDER BY s.composite_rating DESC
                   ) AS team_rank
            FROM player_profiles p
            JOIN player_stats s USING (player_id)
            WHERE p.is_key_player
        )
        WHERE team_rank <= ?
        ORDER BY team_name, team_rank
        """,
        [limit_per_team],
    )


def squad_comparisons(conn: duckdb.DuckDBPyConnection):
    return _query_frame(
        conn,
        """
        SELECT p.team_name,
               count(*) AS squad_size,
               avg(s.composite_rating) AS average_rating,
               max(s.composite_rating) AS top_rating,
               sum(CASE WHEN p.is_rising_star THEN 1 ELSE 0 END) AS rising_stars
        FROM player_profiles p
        JOIN player_stats s USING (player_id)
        GROUP BY p.team_name
        ORDER BY average_rating DESC
        """,
    )


def player_detail(conn: duckdb.DuckDBPyConnection, player_id: str) -> dict[str, object] | None:
    row = conn.execute(
        """
        SELECT p.player_id, p.player_name, p.team_name, p.position, p.age,
               p.is_rising_star, p.is_key_player, s.goals, s.assists,
               s.minutes_played, s.pass_completion, s.tackles, s.saves,
               s.composite_rating
        FROM player_profiles p
        JOIN player_stats s USING (player_id)
        WHERE p.player_id = ?
        """,
        [player_id],
    ).fetchone()
    if row is None:
        return None
    columns = [
        "player_id",
        "player_name",
        "team_name",
        "position",
        "age",
        "is_rising_star",
        "is_key_player",
        "goals",
        "assists",
        "minutes_played",
        "pass_completion",
        "tackles",
        "saves",
        "composite_rating",
    ]
    return dict(zip(columns, row, strict=True))


if __name__ == "__main__":
    con = load_player_analysis()
    print(
        f"Loaded {con.execute('SELECT COUNT(*) FROM player_profiles').fetchone()[0]} player profiles"
    )
    con.close()
