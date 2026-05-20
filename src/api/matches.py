"""Match prediction API routes."""

from __future__ import annotations

from fastapi import APIRouter, Query

from src.agents.match_predictions import build_match_predictions

router = APIRouter(prefix="/api/matches", tags=["matches"])


def _rows(db_path: str, where: str = "", params: list[str] | None = None) -> list[dict]:
    conn = build_match_predictions(db_path)
    query = f"SELECT * FROM match_predictions {where} ORDER BY match_id"
    result = conn.execute(query, params or []).fetchall()
    cols = [c[0] for c in conn.description]
    conn.close()
    return [dict(zip(cols, row)) for row in result]


@router.get("/summary")
def summary(db_path: str = Query("wc2026.db", include_in_schema=False)) -> dict:
    conn = build_match_predictions(db_path)
    rows = conn.execute(
        """SELECT stage, COUNT(*) AS matches,
                  AVG(home_win_probability) AS avg_home_win,
                  AVG(draw_probability) AS avg_draw,
                  AVG(away_win_probability) AS avg_away_win
           FROM match_predictions GROUP BY stage ORDER BY stage"""
    ).fetchall()
    total = conn.execute("SELECT COUNT(*) FROM match_predictions").fetchone()[0]
    conn.close()
    return {
        "total_matches": total,
        "model": "poisson-elo-v1",
        "stages": [
            {
                "stage": stage,
                "matches": count,
                "avg_home_win_probability": round(home, 4),
                "avg_draw_probability": round(draw, 4),
                "avg_away_win_probability": round(away, 4),
            }
            for stage, count, home, draw, away in rows
        ],
    }


@router.get("/group_stage")
def group_stage(db_path: str = Query("wc2026.db", include_in_schema=False)) -> list[dict]:
    return _rows(db_path, "WHERE stage = ?", ["group"])


@router.get("/knockout")
def knockout(db_path: str = Query("wc2026.db", include_in_schema=False)) -> list[dict]:
    return _rows(db_path, "WHERE stage <> ?", ["group"])
