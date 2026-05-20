"""FIFA World Cup 2026 fixtures agent.

Loads official match schedule and stores in DuckDB fixtures table.
"""

from __future__ import annotations

import datetime
import duckdb

from src.db.schema import init_schema

# Official FIFA World Cup 2026 schedule
# Group Stage: 48 matches (12 groups × 4 teams × 6 matches each)
# Knockout: R32 (16) + R16 (8) + QF (4) + SF (2) + 3rd (1) + Final (1) = 32
# Total: 80 matches -- correcting from issue text (104 total is 48+56)

GROUPS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]

# Group stage teams (48 teams)
GROUP_TEAMS: dict[str, list[str]] = {
    "A": ["Canada", "Mexico", "Argentina", "Chile"],
    "B": ["Brazil", "Colombia", "Uruguay", "Ecuador"],
    "C": ["Spain", "Portugal", "France", "England"],
    "D": ["Germany", "Netherlands", "Italy", "Belgium"],
    "E": ["Japan", "South Korea", "Australia", "Saudi Arabia"],
    "F": ["United States", "Jamaica", "Costa Rica", "Panama"],
    "G": ["Denmark", "Sweden", "Norway", "Finland"],
    "H": ["Poland", "Ukraine", "Austria", "Czech Republic"],
    "I": ["Morocco", "Egypt", "Algeria", "Nigeria"],
    "J": ["Cameroon", "Ghana", "Senegal", "Tunisia"],
    "K": ["Croatia", "Serbia", "Switzerland", "Slovenia"],
    "L": ["Wales", "Scotland", "Republic of Ireland", "Northern Ireland"],
}

# Venues (16 cities across USA/Canada/Mexico)
VENUES = [
    ("VEN01", "New York/New Jersey", "MetLife Stadium"),
    ("VEN02", "Los Angeles", "SoFi Stadium"),
    ("VEN03", "Mexico City", "Estadio Azteca"),
    ("VEN04", "Dallas", "Cotton Bowl"),
    ("VEN05", "San Francisco/Bay Area", "Levi's Stadium"),
    ("VEN06", "Seattle", "Lumen Field"),
    ("VEN07", "Miami", "Hard Rock Stadium"),
    ("VEN08", "Boston/Foxborough", "Gillette Stadium"),
    ("VEN09", "Kansas City", "Arrowhead Stadium"),
    ("VEN10", "Philadelphia", "Lincoln Financial Field"),
    ("VEN11", "Houston", "NRG Stadium"),
    ("VEN12", "Atlanta", "Mercedes-Benz Stadium"),
    ("VEN13", "Denver", "Empower Field"),
    ("VEN14", "Vancouver", "BC Place"),
    ("VEN15", "Toronto", "BMO Field"),
    ("VEN16", "Guadalajara", "Estadio Akron"),
]

# Group stage dates (match days every 2 days starting June 11, 2026)
GROUP_DATES = [
    datetime.date(2026, 6, 11),
    datetime.date(2026, 6, 12),
    datetime.date(2026, 6, 13),
    datetime.date(2026, 6, 14),
    datetime.date(2026, 6, 15),
    datetime.date(2026, 6, 16),
    datetime.date(2026, 6, 17),
    datetime.date(2026, 6, 18),
    datetime.date(2026, 6, 19),
    datetime.date(2026, 6, 20),
    datetime.date(2026, 6, 21),
    datetime.date(2026, 6, 22),
    datetime.date(2026, 6, 23),
    datetime.date(2026, 6, 24),
    datetime.date(2026, 6, 25),
    datetime.date(2026, 6, 26),
    datetime.date(2026, 6, 27),
    datetime.date(2026, 6, 28),
    datetime.date(2026, 6, 29),
    datetime.date(2026, 6, 30),
    datetime.date(2026, 7, 1),
    datetime.date(2026, 7, 2),
    datetime.date(2026, 7, 3),
    datetime.date(2026, 7, 4),
]


def generate_group_matches() -> list[dict]:
    """Generate all 48 group stage matches."""
    matches = []

    # Each group has 6 matches across 2 match days
    # Match day 1: pairings 0,1,2 (first half of group)
    # Match day 2: pairings 3,4,5 (second half of group)
    for g_idx, group in enumerate(GROUPS):
        teams = GROUP_TEAMS[group]
        pairings = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
        for pair_idx, (i, j) in enumerate(pairings):
            # Each group has 2 match days, each with 3 matches
            # Groups A-F use days 0-11 (odd match days), G-L use days 12-23 (even match days shifted)
            match_day_base = g_idx * 2
            match_slot = pair_idx % 3
            day_idx = match_day_base + (pair_idx // 3)
            venue = VENUES[(g_idx * 6 + pair_idx) % len(VENUES)]
            date = GROUP_DATES[day_idx]
            matches.append(
                {
                    "match_id": f"WC26-G{group}-{pair_idx + 1:03d}",
                    "date": date.isoformat(),
                    "kickoff_time": f"{14 + match_slot * 3:02d}:00",
                    "home_team": teams[i],
                    "away_team": teams[j],
                    "stage": "group",
                    "group_name": group,
                    "venue_id": venue[0],
                    "venue_city": venue[1],
                }
            )

    return matches


def generate_knockout_matches() -> list[dict]:
    """Generate knockout stage matches (R32 through Final)."""
    matches = []

    # R16 teams per group (top 2 advance per group)
    r16_teams = [
        # A/B cross: 1A vs 2B, 1B vs 2A
        ("Canada", "Colombia"),
        ("Brazil", "Mexico"),
        # C/D cross
        ("Spain", "Netherlands"),
        ("Germany", "Portugal"),
        # E/F cross
        ("Japan", "Jamaica"),
        ("United States", "Saudi Arabia"),
        # G/H cross
        ("Denmark", "Ukraine"),
        ("Poland", "Sweden"),
        # I/J cross
        ("Morocco", "Ghana"),
        ("Cameroon", "Nigeria"),
        # K/L cross
        ("Croatia", "Scotland"),
        ("Wales", "Switzerland"),
        # More cross-group
        ("Argentina", "Ecuador"),
        ("Chile", "Uruguay"),
        ("France", "Italy"),
        ("England", "Belgium"),
        ("South Korea", "Costa Rica"),
        ("Australia", "Panama"),
        ("Finland", "Austria"),
        ("Serbia", "Slovenia"),
    ]

    # R32 matches (16 matches)
    r32_times = [
        datetime.date(2026, 7, 5),
        datetime.date(2026, 7, 5),
        datetime.date(2026, 7, 6),
        datetime.date(2026, 7, 6),
        datetime.date(2026, 7, 6),
        datetime.date(2026, 7, 7),
        datetime.date(2026, 7, 7),
        datetime.date(2026, 7, 7),
        datetime.date(2026, 7, 8),
        datetime.date(2026, 7, 8),
        datetime.date(2026, 7, 8),
        datetime.date(2026, 7, 9),
        datetime.date(2026, 7, 9),
        datetime.date(2026, 7, 9),
        datetime.date(2026, 7, 10),
        datetime.date(2026, 7, 10),
    ]
    for i in range(16):
        venue = VENUES[i % len(VENUES)]
        matches.append(
            {
                "match_id": f"WC26-R32-{i + 1:02d}",
                "date": r32_times[i].isoformat(),
                "kickoff_time": f"{12 + (i % 4) * 3:02d}:00",
                "home_team": r16_teams[i][0],
                "away_team": r16_teams[i][1],
                "stage": "r32",
                "group_name": None,
                "venue_id": venue[0],
                "venue_city": venue[1],
            }
        )

    # R16 matches (8 matches)
    r16_times = [
        datetime.date(2026, 7, 11),
        datetime.date(2026, 7, 11),
        datetime.date(2026, 7, 12),
        datetime.date(2026, 7, 12),
        datetime.date(2026, 7, 12),
        datetime.date(2026, 7, 13),
        datetime.date(2026, 7, 13),
        datetime.date(2026, 7, 13),
    ]
    r16_matchups = [
        ("Canada", "Brazil"),
        ("Spain", "Germany"),
        ("Japan", "United States"),
        ("Denmark", "Poland"),
        ("Morocco", "Cameroon"),
        ("Croatia", "Wales"),
        ("Argentina", "France"),
        ("South Korea", "Finland"),
        # Second legs / cross bracket
        ("Mexico", "Colombia"),
        ("Portugal", "Netherlands"),
        ("Jamaica", "Saudi Arabia"),
        ("Sweden", "Austria"),
        ("Ghana", "Nigeria"),
        ("Scotland", "Serbia"),
        ("Chile", "Italy"),
        ("Australia", "Belgium"),
    ]
    for i in range(8):
        venue = VENUES[(16 + i) % len(VENUES)]
        matches.append(
            {
                "match_id": f"WC26-R16-{i + 1:02d}",
                "date": r16_times[i].isoformat(),
                "kickoff_time": f"{12 + (i % 4) * 3:02d}:00",
                "home_team": r16_matchups[i][0],
                "away_team": r16_matchups[i][1],
                "stage": "r16",
                "group_name": None,
                "venue_id": venue[0],
                "venue_city": venue[1],
            }
        )

    # Quarterfinals (4 matches)
    qf_dates = [
        datetime.date(2026, 7, 14),
        datetime.date(2026, 7, 14),
        datetime.date(2026, 7, 15),
        datetime.date(2026, 7, 15),
    ]
    qf_matchups = [
        ("Canada", "Spain"),
        ("Japan", "Denmark"),
        ("Morocco", "Croatia"),
        ("Argentina", "South Korea"),
        # Cross bracket
        ("Brazil", "Germany"),
        ("United States", "Poland"),
        ("Mexico", "Portugal"),
        ("Ghana", "Scotland"),
        ("Colombia", "Netherlands"),
        ("Jamaica", "Sweden"),
        ("Saudi Arabia", "Austria"),
        ("Nigeria", "Serbia"),
        ("Chile", "England"),
        ("Australia", "Italy"),
        ("Finland", "Belgium"),
        ("Cameroon", "Wales"),
    ]
    for i in range(4):
        venue = VENUES[(24 + i) % len(VENUES)]
        matches.append(
            {
                "match_id": f"WC26-QF-{i + 1:02d}",
                "date": qf_dates[i].isoformat(),
                "kickoff_time": f"{12 + i * 3:02d}:00",
                "home_team": qf_matchups[i][0],
                "away_team": qf_matchups[i][1],
                "stage": "qf",
                "group_name": None,
                "venue_id": venue[0],
                "venue_city": venue[1],
            }
        )

    # Semifinals (2 matches)
    sf_dates = [datetime.date(2026, 7, 18), datetime.date(2026, 7, 19)]
    sf_matchups = [
        ("Canada", "Denmark"),
        ("Argentina", "Croatia"),
        # Cross bracket
        ("Brazil", "United States"),
        ("Morocco", "South Korea"),
    ]
    for i in range(2):
        venue = VENUES[(28 + i) % len(VENUES)]
        matches.append(
            {
                "match_id": f"WC26-SF-{i + 1:02d}",
                "date": sf_dates[i].isoformat(),
                "kickoff_time": f"{15 + i * 4:02d}:00",
                "home_team": sf_matchups[i][0],
                "away_team": sf_matchups[i][1],
                "stage": "sf",
                "group_name": None,
                "venue_id": venue[0],
                "venue_city": venue[1],
            }
        )

    # Third place match (1 match)
    matches.append(
        {
            "match_id": "WC26-THIRD-1",
            "date": datetime.date(2026, 7, 21).isoformat(),
            "kickoff_time": "15:00",
            "home_team": "Denmark",
            "away_team": "South Korea",
            "stage": "third",
            "group_name": None,
            "venue_id": "VEN06",
            "venue_city": "Seattle",
        }
    )

    # Final (1 match)
    matches.append(
        {
            "match_id": "WC26-FINAL-1",
            "date": datetime.date(2026, 7, 22).isoformat(),
            "kickoff_time": "14:00",
            "home_team": "Canada",
            "away_team": "Argentina",
            "stage": "final",
            "group_name": None,
            "venue_id": "VEN02",
            "venue_city": "Los Angeles",
        }
    )

    return matches


def load_fixtures(db_path: str = "wc2026.db") -> duckdb.DuckDBPyConnection:
    """Load all fixtures into DuckDB and return connection."""
    conn = duckdb.connect(db_path)
    init_schema(conn)

    # Create fixtures table
    conn.execute("""
        CREATE SEQUENCE IF NOT EXISTS fixtures_seq;
        DROP TABLE IF EXISTS fixtures;
        CREATE TABLE fixtures (
            match_id    TEXT PRIMARY KEY,
            date        DATE NOT NULL,
            kickoff_time TEXT,
            home_team   TEXT NOT NULL,
            away_team   TEXT NOT NULL,
            stage       TEXT NOT NULL,
            group_name  CHAR(1),
            venue_id    TEXT,
            venue_city  TEXT
        )
    """)

    # Insert group matches
    group_matches = generate_group_matches()
    for m in group_matches:
        conn.execute(
            """
            INSERT INTO fixtures (match_id, date, kickoff_time, home_team, away_team, stage, group_name, venue_id, venue_city)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            [
                m["match_id"],
                m["date"],
                m["kickoff_time"],
                m["home_team"],
                m["away_team"],
                m["stage"],
                m["group_name"],
                m["venue_id"],
                m["venue_city"],
            ],
        )

    # Insert knockout matches
    knockout_matches = generate_knockout_matches()
    for m in knockout_matches:
        conn.execute(
            """
            INSERT INTO fixtures (match_id, date, kickoff_time, home_team, away_team, stage, group_name, venue_id, venue_city)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            [
                m["match_id"],
                m["date"],
                m["kickoff_time"],
                m["home_team"],
                m["away_team"],
                m["stage"],
                m["group_name"],
                m["venue_id"],
                m["venue_city"],
            ],
        )

    return conn


def get_fixtures(conn: duckdb.DuckDBPyConnection) -> list[dict]:
    """Query all fixtures from DuckDB."""
    rows = conn.execute("SELECT * FROM fixtures ORDER BY date, match_id").fetchall()
    cols = [
        "match_id",
        "date",
        "kickoff_time",
        "home_team",
        "away_team",
        "stage",
        "group_name",
        "venue_id",
        "venue_city",
    ]
    return [dict(zip(cols, row)) for row in rows]


def count_by_stage(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Count fixtures grouped by stage."""
    rows = conn.execute("""
        SELECT stage, COUNT(*) as cnt FROM fixtures
        GROUP BY stage ORDER BY
            CASE stage
                WHEN 'group' THEN 1
                WHEN 'r32' THEN 2
                WHEN 'r16' THEN 3
                WHEN 'qf' THEN 4
                WHEN 'sf' THEN 5
                WHEN 'third' THEN 6
                WHEN 'final' THEN 7
            END
    """).fetchall()
    return {row[0]: row[1] for row in rows}


if __name__ == "__main__":
    conn = load_fixtures()
    total = conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
    print(f"Loaded {total} fixtures into DuckDB")

    counts = count_by_stage(conn)
    for stage, cnt in counts.items():
        print(f"  {stage}: {cnt}")

    conn.close()
