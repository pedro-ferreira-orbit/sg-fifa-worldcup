"""FastAPI application skeleton for FIFA World Cup prediction pipeline."""

from fastapi import FastAPI

from src.api_players import router as players_router
from src.api.matches import router as matches_router

app = FastAPI(title="sg-fifa-worldcup", version="0.1.0")
app.include_router(players_router)
app.include_router(matches_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "FIFA World Cup 2026 Prediction Pipeline"}
