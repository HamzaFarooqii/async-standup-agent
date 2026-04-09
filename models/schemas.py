from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid


class StandupUpdate(BaseModel):
    """Represents one team member's structured standup update."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    member_name: str
    member_id: str  # Telegram user ID or web session ID
    submitted_at: datetime = Field(default_factory=datetime.utcnow)
    audio_path: Optional[str] = None
    transcript: Optional[str] = None
    done: Optional[str] = None        # What they completed
    today: Optional[str] = None       # What they plan to do today
    blockers: Optional[str] = None    # Any blockers (null if none)
    embedding: Optional[List[float]] = None
    cluster_id: Optional[int] = None


class BlockerLink(BaseModel):
    """A detected cross-team blocker relationship."""
    blocker_owner: str           # Who has the blocker
    blocker_text: str            # Description of the blocker
    resolver_candidate: str      # Who can potentially resolve it
    resolver_rationale: str      # Why this person can help
    confidence: float            # 0.0 to 1.0
    urgency: str                 # "low" | "medium" | "high"


class ClusterGroup(BaseModel):
    """A group of semantically related updates."""
    cluster_id: int
    theme: str                   # Auto-generated theme label
    member_names: List[str]
    update_ids: List[str]


class DailyDigest(BaseModel):
    """The final synthesized digest for a day."""
    date: str                    # YYYY-MM-DD
    total_members: int
    updates: List[StandupUpdate]
    blocker_links: List[BlockerLink]
    clusters: List[ClusterGroup]
    markdown_digest: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    delivered_to_slack: bool = False
    delivered_to_notion: bool = False


class SubmissionStatus(BaseModel):
    """Response returned after a voice submission."""
    success: bool
    message: str
    update_id: Optional[str] = None
    member_name: Optional[str] = None
