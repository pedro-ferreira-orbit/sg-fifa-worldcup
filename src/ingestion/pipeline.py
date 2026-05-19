"""Data ingestion pipeline skeleton for FIFA World Cup 2026."""

from __future__ import annotations

import yaml
from pathlib import Path

# Source stubs (5+ data sources)
INGESTION_SOURCES = [
    "fifa_official",
    "espn",
    "transfermarkt",
    "sofifa",
    "understat",
]


def load_source_config(config_path: str = "config/sources.yaml") -> dict:
    """Load ingestion source configuration."""
    path = Path(config_path)
    if path.exists():
        with open(path) as f:
            return yaml.safe_load(f) or {}
    return {}


def ingest_source(source: str) -> dict:
    """Ingest data from a single source. Returns placeholder dict."""
    # Stub: implement actual ingestion per source
    return {"source": source, "status": "stub", "records": 0}


if __name__ == "__main__":
    for src in INGESTION_SOURCES:
        result = ingest_source(src)
        print(result)
