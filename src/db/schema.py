"""DuckDB schema definitions for FIFA World Cup prediction pipeline."""

from __future__ import annotations

import duckdb

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS teams (
    team_id   TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    group_name CHAR(1),
    fifa_rank INTEGER
);

CREATE TABLE IF NOT EXISTS players (
    player_id  TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    team_id    TEXT REFERENCES teams(team_id),
    position   TEXT,
    age        INTEGER
);

CREATE TABLE IF NOT EXISTS matches (
    match_id    TEXT PRIMARY KEY,
    date        DATE NOT NULL,
    kickoff_time TEXT,
    home_team   TEXT NOT NULL,
    away_team   TEXT NOT NULL,
    stage       TEXT NOT NULL,
    group_name  CHAR(1),
    venue_id    TEXT,
    venue_city  TEXT,
    home_score  INTEGER,
    away_score  INTEGER,
    status      TEXT DEFAULT 'scheduled'
);

CREATE TABLE IF NOT EXISTS tournaments (
    tournament_id TEXT PRIMARY KEY,
    year          INTEGER NOT NULL,
    host          TEXT,
    format        TEXT
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id TEXT PRIMARY KEY,
    match_id      TEXT REFERENCES matches(match_id),
    model_name    TEXT,
    predicted_winner TEXT,
    confidence    FLOAT,
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS match_predictions (
    prediction_id TEXT PRIMARY KEY,
    match_id TEXT NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    stage TEXT NOT NULL,
    group_name CHAR(1),
    home_expected_goals DOUBLE NOT NULL,
    away_expected_goals DOUBLE NOT NULL,
    home_win_probability DOUBLE NOT NULL,
    draw_probability DOUBLE NOT NULL,
    away_win_probability DOUBLE NOT NULL,
    home_advancement_probability DOUBLE NOT NULL,
    away_advancement_probability DOUBLE NOT NULL,
    simulations INTEGER NOT NULL,
    model_version TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS qualification_results (
    team_name     TEXT PRIMARY KEY,
    confederation TEXT NOT NULL,
    path          TEXT NOT NULL,
    confidence    FLOAT NOT NULL,
    qualified_rank INTEGER NOT NULL,
    model_version TEXT NOT NULL,
    source        TEXT NOT NULL,
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS team_profiles (
    team_name     TEXT PRIMARY KEY,
    confederation TEXT NOT NULL,
    fifa_rank     INTEGER NOT NULL,
    elo_rating    INTEGER NOT NULL,
    tactical_style TEXT NOT NULL,
    squad_profile TEXT NOT NULL,
    is_host       BOOLEAN NOT NULL,
    model_version TEXT NOT NULL,
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS team_metrics (
    team_name        TEXT PRIMARY KEY REFERENCES team_profiles(team_name),
    attack_rating   FLOAT NOT NULL,
    defense_rating  FLOAT NOT NULL,
    midfield_control FLOAT NOT NULL,
    set_piece_threat FLOAT NOT NULL,
    form_rating     FLOAT NOT NULL,
    overall_strength FLOAT NOT NULL,
    model_version   TEXT NOT NULL,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS player_profiles (
    player_id      TEXT PRIMARY KEY,
    player_name    TEXT NOT NULL,
    team_name      TEXT NOT NULL REFERENCES team_profiles(team_name),
    position       TEXT NOT NULL,
    age            INTEGER NOT NULL,
    is_rising_star BOOLEAN NOT NULL,
    is_key_player  BOOLEAN NOT NULL,
    model_version  TEXT NOT NULL,
    created_at     TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS player_stats (
    player_id        TEXT PRIMARY KEY REFERENCES player_profiles(player_id),
    goals            INTEGER NOT NULL,
    assists          INTEGER NOT NULL,
    minutes_played   INTEGER NOT NULL,
    pass_completion  FLOAT NOT NULL,
    tackles          INTEGER NOT NULL,
    saves            INTEGER NOT NULL,
    composite_rating FLOAT NOT NULL,
    model_version    TEXT NOT NULL,
    created_at       TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS head_to_head_records (
    team_a       TEXT NOT NULL,
    team_b       TEXT NOT NULL,
    matches      INTEGER NOT NULL,
    team_a_wins  INTEGER NOT NULL,
    draws        INTEGER NOT NULL,
    team_b_wins  INTEGER NOT NULL,
    goals_a      INTEGER NOT NULL,
    goals_b      INTEGER NOT NULL,
    PRIMARY KEY (team_a, team_b)
);

CREATE TABLE IF NOT EXISTS simulations (
    simulation_id TEXT PRIMARY KEY,
    tournament_id TEXT REFERENCES tournaments(tournament_id),
    winner_team   TEXT,
    runs          INTEGER,
    created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS awards (
    award_id    TEXT PRIMARY KEY,
    tournament_id TEXT REFERENCES tournaments(tournament_id),
    player_id   TEXT REFERENCES players(player_id),
    award_type  TEXT,
    year        INTEGER
);
"""


def init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Initialize all tables from SCHEMA_SQL."""
    conn.execute(SCHEMA_SQL)


if __name__ == "__main__":
    con = duckdb.connect("wc2026.db")
    init_schema(con)
    print("Schema initialized.")
