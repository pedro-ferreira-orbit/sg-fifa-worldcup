"""Team analysis agent for qualified FIFA World Cup 2026 teams."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import duckdb

from src.agents.qualification import HOSTS, predict_qualified
from src.db.schema import init_schema

MODEL_VERSION = "team-analysis-v1"


@dataclass(frozen=True)
class TeamProfile:
    team_name: str
    confederation: str
    fifa_rank: int
    elo_rating: int
    tactical_style: str
    squad_profile: str
    is_host: bool
    attack_rating: float
    defense_rating: float
    midfield_control: float
    set_piece_threat: float
    form_rating: float
    overall_strength: float


STYLE_BY_CONFED = {
    "AFC": "compact transition",
    "CAF": "vertical high-press",
    "CONCACAF": "direct counter-attack",
    "CONMEBOL": "technical possession",
    "OFC": "set-piece direct",
    "UEFA": "structured possession",
}


def _metric(seed: int, low: float, high: float) -> float:
    return round(low + ((seed * 37) % 100) / 99 * (high - low), 3)


def build_team_profiles() -> list[TeamProfile]:
    """Return exactly 48 qualified team profiles with bounded strength metrics."""
    profiles: list[TeamProfile] = []
    for row in predict_qualified():
        rank = int(row["qualified_rank"])
        confed = str(row["confederation"])
        confidence = float(row["confidence"])
        base = max(0.35, 1 - (rank - 1) / 70)
        host_boost = 0.04 if row["team_name"] in HOSTS else 0.0
        attack = min(1.0, 0.55 * base + 0.35 * confidence + _metric(rank, 0.02, 0.10))
        defense = min(1.0, 0.58 * base + 0.30 * confidence + _metric(rank + 7, 0.03, 0.09))
        midfield = min(1.0, 0.56 * base + 0.32 * confidence + _metric(rank + 13, 0.02, 0.10))
        set_piece = min(1.0, 0.42 * base + 0.28 * confidence + _metric(rank + 19, 0.10, 0.22))
        form = min(1.0, 0.45 + confidence / 2 + host_boost)
        overall = round(
            min(
                1.0,
                attack * 0.30 + defense * 0.27 + midfield * 0.25 + set_piece * 0.10 + form * 0.08,
            ),
            3,
        )
        style = STYLE_BY_CONFED[confed]
        if attack - defense > 0.12:
            style = "attacking high-press"
        elif defense - attack > 0.10:
            style = "low-block counter"
        elif midfield > 0.78:
            style = "possession-based"
        elif set_piece > 0.70:
            style = "set-piece focused"

        profiles.append(
            TeamProfile(
                team_name=str(row["team_name"]),
                confederation=confed,
                fifa_rank=rank,
                elo_rating=2200 - rank * 12,
                tactical_style=style,
                squad_profile=("host-balanced" if row["team_name"] in HOSTS else "qualified-core"),
                is_host=row["team_name"] in HOSTS,
                attack_rating=round(attack, 3),
                defense_rating=round(defense, 3),
                midfield_control=round(midfield, 3),
                set_piece_threat=round(set_piece, 3),
                form_rating=round(form, 3),
                overall_strength=overall,
            )
        )
    return profiles


def build_head_to_head_records(
    profiles: list[TeamProfile] | None = None,
) -> list[dict[str, object]]:
    teams = profiles or build_team_profiles()
    records: list[dict[str, object]] = []
    for a, b in combinations(teams, 2):
        matches = 1 + (a.fifa_rank + b.fifa_rank) % 7
        a_edge = a.overall_strength - b.overall_strength
        draws = 1 if matches >= 3 else 0
        a_wins = max(0, min(matches - draws, round(matches * (0.42 + a_edge))))
        b_wins = max(0, matches - a_wins - draws)
        records.append(
            {
                "team_a": a.team_name,
                "team_b": b.team_name,
                "matches": matches,
                "team_a_wins": a_wins,
                "draws": draws,
                "team_b_wins": b_wins,
                "goals_a": a_wins * 2 + draws,
                "goals_b": b_wins * 2 + draws,
            }
        )
    return records


def load_team_analysis(db_path: str = "wc2026.db") -> duckdb.DuckDBPyConnection:
    """Populate DuckDB team_profiles, team_metrics, and head_to_head_records."""
    conn = duckdb.connect(db_path)
    init_schema(conn)
    profiles = build_team_profiles()
    conn.execute("DELETE FROM head_to_head_records")
    conn.execute("DELETE FROM team_metrics")
    conn.execute("DELETE FROM team_profiles")
    conn.executemany(
        """INSERT INTO team_profiles
        (team_name, confederation, fifa_rank, elo_rating, tactical_style, squad_profile, is_host, model_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                p.team_name,
                p.confederation,
                p.fifa_rank,
                p.elo_rating,
                p.tactical_style,
                p.squad_profile,
                p.is_host,
                MODEL_VERSION,
            )
            for p in profiles
        ],
    )
    conn.executemany(
        """INSERT INTO team_metrics
        (team_name, attack_rating, defense_rating, midfield_control, set_piece_threat, form_rating, overall_strength, model_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                p.team_name,
                p.attack_rating,
                p.defense_rating,
                p.midfield_control,
                p.set_piece_threat,
                p.form_rating,
                p.overall_strength,
                MODEL_VERSION,
            )
            for p in profiles
        ],
    )
    conn.executemany(
        "INSERT INTO head_to_head_records VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [tuple(record.values()) for record in build_head_to_head_records(profiles)],
    )
    return conn


if __name__ == "__main__":
    con = load_team_analysis()
    print(f"Loaded {con.execute('SELECT COUNT(*) FROM team_profiles').fetchone()[0]} team profiles")
    con.close()
