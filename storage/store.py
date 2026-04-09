"""
Simple JSON-file-based storage for standup updates and digests.
No database required — just flat JSON files per day.
"""
import json
import os
from datetime import datetime, date
from typing import List, Optional
from pathlib import Path

from models.schemas import StandupUpdate, DailyDigest

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)


def _today_file() -> Path:
    """Return path to today's data file."""
    return DATA_DIR / f"{date.today().isoformat()}.json"


def _load_today() -> dict:
    """Load today's data from disk (or return empty structure)."""
    fp = _today_file()
    if fp.exists():
        with open(fp, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"updates": [], "digest": None}


def _save_today(data: dict) -> None:
    """Save today's data to disk."""
    with open(_today_file(), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)


def save_update(update: StandupUpdate) -> None:
    """Persist a new standup update."""
    data = _load_today()
    # Replace if same member_id already submitted today
    data["updates"] = [u for u in data["updates"] if u.get("member_id") != update.member_id]
    data["updates"].append(update.model_dump())
    _save_today(data)


def load_updates(target_date: Optional[str] = None) -> List[StandupUpdate]:
    """Load all standup updates for a given date (default: today)."""
    if target_date:
        fp = DATA_DIR / f"{target_date}.json"
    else:
        fp = _today_file()

    if not fp.exists():
        return []

    with open(fp, "r", encoding="utf-8") as f:
        raw = json.load(f)

    updates = []
    for u in raw.get("updates", []):
        # Convert embedding back (stored as list)
        updates.append(StandupUpdate(**u))
    return updates


def save_digest(digest: DailyDigest) -> None:
    """Persist the generated digest."""
    data = _load_today()
    data["digest"] = digest.model_dump()
    _save_today(data)


def load_digest(target_date: Optional[str] = None) -> Optional[DailyDigest]:
    """Load a saved digest."""
    if target_date:
        fp = DATA_DIR / f"{target_date}.json"
    else:
        fp = _today_file()

    if not fp.exists():
        return None

    with open(fp, "r", encoding="utf-8") as f:
        raw = json.load(f)

    if raw.get("digest"):
        return DailyDigest(**raw["digest"])
    return None


def list_all_dates() -> List[str]:
    """Return all dates that have data."""
    return sorted([f.stem for f in DATA_DIR.glob("*.json")])
