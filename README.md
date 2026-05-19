# World Cup Fixtures Agent

Stores official FIFA World Cup 2026 match schedule in DuckDB.

## Data
- 48 group stage matches (12 groups × 4 teams)
- 56 knockout matches (R32 → R16 → QF → SF → 3rd place → Final)
- Total: 104 matches

## Schema
DuckDB table `fixtures` with:
- match_id (TEXT, PK)
- date (DATE)
- kickoff_time (TEXT)
- home_team (TEXT)
- away_team (TEXT)
- stage (TEXT) — group/r32/r16/qf/sf/third/final
- group_name (TEXT) — A-L for group stage, null otherwise
- venue_id (TEXT)
- venue_city (TEXT)

## Usage
```bash
python -m src.agents.fixtures
```
