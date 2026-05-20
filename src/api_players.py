"""FastAPI routes for player analysis."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from src.agents.player_analysis import (
    key_players,
    load_players,
    player_detail,
    squad_comparisons,
    top_scorers,
)

router = APIRouter(prefix="/api/players", tags=["players"])


@router.get("/")
def players_summary() -> dict[str, object]:
    conn = load_players(":memory:")
    try:
        return {
            "top_scorers": top_scorers(conn, 5).to_dicts(),
            "key_players": key_players(conn, 5).to_dicts(),
            "squad_comparisons": squad_comparisons(conn).to_dicts(),
        }
    finally:
        conn.close()


@router.get("/{player_id}")
def players_detail(player_id: str) -> dict[str, object]:
    conn = load_players(":memory:")
    try:
        detail = player_detail(conn, player_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Player not found")
        return detail
    finally:
        conn.close()
