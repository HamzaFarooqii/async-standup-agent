"""
Stage 6: Digest Generation using Gemini.
Synthesizes all structured data into a concise, professional Markdown team digest.
"""
import logging
from datetime import date
from typing import List

from pipeline.gemini_client import generate_with_fallback
from models.schemas import StandupUpdate, BlockerLink, ClusterGroup, DailyDigest

logger = logging.getLogger(__name__)

DIGEST_PROMPT = """You are a senior engineering team lead writing the daily async standup digest for your team.

Generate a concise, professional Markdown digest from the structured team updates below.

Requirements:
- Max 500 words total.
- Tone: professional, clear, human.
- Use these exact sections:

  ## Daily Standup Digest - {date}
  **{n} team members checked in**

  ## Work Completed
  (bullet list: member name -> what they did)

  ## Today's Focus (by Theme)
  (group by cluster theme, sub-bullet each member's plan)

  ## Blockers & Cross-Team Actions
  (list each blocker and who can help, or "No blockers today!" if none)

  ## Key Takeaways
  (2-3 sentence summary of team momentum)

Data:
{data_block}
"""


def _build_data_block(
    updates: List[StandupUpdate],
    clusters: List[ClusterGroup],
    blocker_links: List[BlockerLink],
) -> str:
    lines = []

    lines.append("=== INDIVIDUAL UPDATES ===")
    for u in updates:
        lines.append(f"\n[{u.member_name}]")
        lines.append(f"  Done: {u.done or 'Not specified'}")
        lines.append(f"  Today: {u.today or 'Not specified'}")
        lines.append(f"  Blockers: {u.blockers or 'None'}")

    lines.append("\n=== WORK THEMES ===")
    for g in clusters:
        lines.append(f"  Theme '{g.theme}': {', '.join(g.member_names)}")

    lines.append("\n=== CROSS-TEAM BLOCKERS ===")
    if blocker_links:
        for b in blocker_links:
            lines.append(
                f"  {b.blocker_owner} blocked: '{b.blocker_text}' -> "
                f"{b.resolver_candidate} can help ({b.urgency} urgency)"
            )
    else:
        lines.append("  None")

    return "\n".join(lines)


def generate_digest(
    updates: List[StandupUpdate],
    clusters: List[ClusterGroup],
    blocker_links: List[BlockerLink],
) -> DailyDigest:
    """Generate the final markdown team digest."""
    today_str = date.today().isoformat()
    data_block = _build_data_block(updates, clusters, blocker_links)

    prompt = DIGEST_PROMPT.format(
        date=today_str,
        n=len(updates),
        data_block=data_block,
    )

    logger.info("Generating team digest...")
    markdown_digest = generate_with_fallback(prompt).strip()
    logger.info(f"Digest generated ({len(markdown_digest)} chars).")

    return DailyDigest(
        date=today_str,
        total_members=len(updates),
        updates=updates,
        blocker_links=blocker_links,
        clusters=clusters,
        markdown_digest=markdown_digest,
    )
