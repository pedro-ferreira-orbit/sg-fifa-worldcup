"""FIFA World Cup 2026 qualification prediction agent.

Model contract:
- Hosts (Canada, Mexico, United States) are auto-qualified.
- Direct confederation slots follow FIFA's 2026 allocation: AFC 8, CAF 9,
  CONCACAF 3 hosts + 3 direct, CONMEBOL 6, OFC 1, UEFA 16.
- Remaining places are decided via FIFA-style playoffs: AFC/CAF/CONMEBOL/
  CONCACAF/OFC inter-confederation entrants compete for 2 places; UEFA has
  4 internal playoff paths.
- Match strength combines Elo, recent form, home advantage, and squad quality.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import duckdb

from src.db.schema import init_schema

MODEL_VERSION = "qualification-v1"
FIFA_SOURCE = "FIFA World Cup 26 qualifying competition formats and slot allocation"
HOSTS = {"Canada", "Mexico", "United States"}
DIRECT_SLOTS = {"AFC": 8, "CAF": 9, "CONCACAF": 3, "CONMEBOL": 6, "OFC": 1, "UEFA": 16}


@dataclass(frozen=True)
class TeamRating:
    name: str
    confederation: str
    elo: int
    recent_form: float
    squad_quality: float


TEAMS = [
    TeamRating("Japan", "AFC", 1850, 0.82, 0.82),
    TeamRating("Iran", "AFC", 1810, 0.78, 0.76),
    TeamRating("South Korea", "AFC", 1800, 0.76, 0.80),
    TeamRating("Australia", "AFC", 1740, 0.70, 0.72),
    TeamRating("Qatar", "AFC", 1680, 0.68, 0.66),
    TeamRating("Saudi Arabia", "AFC", 1675, 0.64, 0.68),
    TeamRating("Iraq", "AFC", 1650, 0.66, 0.61),
    TeamRating("Uzbekistan", "AFC", 1640, 0.67, 0.60),
    TeamRating("UAE", "AFC", 1605, 0.58, 0.58),
    TeamRating("Morocco", "CAF", 1840, 0.84, 0.86),
    TeamRating("Senegal", "CAF", 1815, 0.80, 0.83),
    TeamRating("Egypt", "CAF", 1760, 0.78, 0.77),
    TeamRating("Nigeria", "CAF", 1755, 0.68, 0.84),
    TeamRating("Algeria", "CAF", 1735, 0.72, 0.75),
    TeamRating("Tunisia", "CAF", 1705, 0.70, 0.69),
    TeamRating("Ivory Coast", "CAF", 1725, 0.73, 0.76),
    TeamRating("Cameroon", "CAF", 1695, 0.65, 0.72),
    TeamRating("Ghana", "CAF", 1665, 0.55, 0.70),
    TeamRating("South Africa", "CAF", 1645, 0.62, 0.60),
    TeamRating("Canada", "CONCACAF", 1720, 0.72, 0.76),
    TeamRating("Mexico", "CONCACAF", 1765, 0.70, 0.80),
    TeamRating("United States", "CONCACAF", 1785, 0.74, 0.83),
    TeamRating("Panama", "CONCACAF", 1625, 0.68, 0.57),
    TeamRating("Costa Rica", "CONCACAF", 1615, 0.61, 0.59),
    TeamRating("Jamaica", "CONCACAF", 1605, 0.63, 0.66),
    TeamRating("Honduras", "CONCACAF", 1565, 0.58, 0.51),
    TeamRating("El Salvador", "CONCACAF", 1505, 0.49, 0.44),
    TeamRating("Argentina", "CONMEBOL", 2140, 0.90, 0.95),
    TeamRating("Brazil", "CONMEBOL", 2055, 0.82, 0.94),
    TeamRating("Uruguay", "CONMEBOL", 1940, 0.80, 0.86),
    TeamRating("Colombia", "CONMEBOL", 1910, 0.84, 0.84),
    TeamRating("Ecuador", "CONMEBOL", 1840, 0.76, 0.76),
    TeamRating("Paraguay", "CONMEBOL", 1745, 0.70, 0.63),
    TeamRating("Venezuela", "CONMEBOL", 1715, 0.66, 0.62),
    TeamRating("Bolivia", "CONMEBOL", 1590, 0.54, 0.44),
    TeamRating("New Zealand", "OFC", 1640, 0.78, 0.61),
    TeamRating("New Caledonia", "OFC", 1295, 0.58, 0.28),
    TeamRating("France", "UEFA", 2040, 0.84, 0.95),
    TeamRating("Spain", "UEFA", 2025, 0.88, 0.93),
    TeamRating("England", "UEFA", 1995, 0.80, 0.92),
    TeamRating("Portugal", "UEFA", 1980, 0.82, 0.90),
    TeamRating("Netherlands", "UEFA", 1950, 0.78, 0.88),
    TeamRating("Belgium", "UEFA", 1905, 0.72, 0.86),
    TeamRating("Germany", "UEFA", 1895, 0.70, 0.89),
    TeamRating("Italy", "UEFA", 1875, 0.68, 0.85),
    TeamRating("Croatia", "UEFA", 1845, 0.66, 0.82),
    TeamRating("Denmark", "UEFA", 1830, 0.72, 0.78),
    TeamRating("Switzerland", "UEFA", 1810, 0.69, 0.77),
    TeamRating("Austria", "UEFA", 1795, 0.74, 0.74),
    TeamRating("Serbia", "UEFA", 1765, 0.64, 0.76),
    TeamRating("Ukraine", "UEFA", 1755, 0.66, 0.73),
    TeamRating("Poland", "UEFA", 1745, 0.60, 0.75),
    TeamRating("Turkey", "UEFA", 1735, 0.71, 0.74),
    TeamRating("Wales", "UEFA", 1685, 0.62, 0.65),
    TeamRating("Czech Republic", "UEFA", 1710, 0.60, 0.68),
]


def strength(team: TeamRating, home: bool = False) -> float:
    """Weighted team strength; home advantage equals roughly 55 Elo points."""
    return (
        team.elo + (team.recent_form - 0.5) * 180 + team.squad_quality * 120 + (55 if home else 0)
    )


def win_probability(a: TeamRating, b: TeamRating, a_home: bool = False) -> float:
    return 1 / (1 + math.pow(10, (strength(b) - strength(a, a_home)) / 400))


def _ranked(confederation: str) -> list[TeamRating]:
    return sorted(
        (t for t in TEAMS if t.confederation == confederation), key=strength, reverse=True
    )


def predict_qualified() -> list[dict[str, object]]:
    """Return exactly 48 predicted qualifiers with confidence scores."""
    qualified: list[tuple[TeamRating, str, float]] = []
    for host in HOSTS:
        team = next(t for t in TEAMS if t.name == host)
        qualified.append((team, "host auto-qualification", 0.99))

    for confed, slots in DIRECT_SLOTS.items():
        teams = [t for t in _ranked(confed) if t.name not in HOSTS]
        for idx, team in enumerate(teams[:slots]):
            conf_margin = 0.08 if idx < slots - 1 else 0.03
            qualified.append(
                (
                    team,
                    f"{confed} direct slot",
                    min(
                        0.97,
                        win_probability(team, teams[min(idx + 1, len(teams) - 1)]) + conf_margin,
                    ),
                )
            )

    # UEFA has four playoff winners beyond the 12 strongest direct-style picks in this sample.
    # Keep total UEFA at 16 by labelling the final four UEFA qualifiers as playoff paths.
    uefa = [q for q in qualified if q[0].confederation == "UEFA"]
    for team, _, conf in uefa[-4:]:
        i = qualified.index((team, "UEFA direct slot", conf))
        qualified[i] = (team, "UEFA playoff path", max(conf, 0.58))

    playoff_candidates = [
        next(t for t in TEAMS if t.name == n)
        for n in ["South Africa", "Venezuela", "UAE", "Honduras", "New Caledonia", "El Salvador"]
    ]
    playoff_winners = sorted(playoff_candidates, key=lambda t: strength(t), reverse=True)[:2]
    for team in playoff_winners:
        qualified.append(
            (
                team,
                "inter-confederation playoff",
                max(0.51, win_probability(team, playoff_candidates[-1])),
            )
        )

    ranked = sorted(qualified, key=lambda item: (item[2], strength(item[0])), reverse=True)[:48]
    return [
        {
            "team_name": team.name,
            "confederation": team.confederation,
            "path": path,
            "confidence": round(float(confidence), 3),
            "qualified_rank": rank,
            "model_version": MODEL_VERSION,
            "source": FIFA_SOURCE,
        }
        for rank, (team, path, confidence) in enumerate(ranked, start=1)
    ]


def load_qualification_results(db_path: str = "wc2026.db") -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(db_path)
    init_schema(conn)
    conn.execute("DELETE FROM qualification_results")
    for row in predict_qualified():
        conn.execute(
            """INSERT INTO qualification_results
            (team_name, confederation, path, confidence, qualified_rank, model_version, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                row[k]
                for k in [
                    "team_name",
                    "confederation",
                    "path",
                    "confidence",
                    "qualified_rank",
                    "model_version",
                    "source",
                ]
            ],
        )
    return conn


if __name__ == "__main__":
    con = load_qualification_results()
    print(
        f"Loaded {con.execute('SELECT COUNT(*) FROM qualification_results').fetchone()[0]} qualification results"
    )
    con.close()
