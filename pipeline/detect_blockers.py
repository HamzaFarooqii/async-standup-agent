"""
Stage 4: Cross-Team Blocker Detection using Gemini.
Ingests ALL team updates simultaneously and identifies who can resolve whose blocker.
This is the novel capability not found in any existing standup tool.
"""
import json
import logging
import re
from typing import List

from pipeline.gemini_client import generate_with_fallback
from models.schemas import StandupUpdate, BlockerLink

logger = logging.getLogger(__name__)

BLOCKER_DETECTION_PROMPT = """You are an expert engineering team analyst. You will receive standup updates from all members of a software team.

Your job: Identify cross-team blocker relationships — situations where one person's blocker is something another person is working on or has expertise in.

Return ONLY a valid JSON array (no preamble, no markdown fences). Each element:
{{
  "blocker_owner": "<name of the person who has the blocker>",
  "blocker_text": "<description of the blocker>",
  "resolver_candidate": "<name of the team member most likely able to help>",
  "resolver_rationale": "<one sentence: why this person can help>",
  "confidence": <0.0 to 1.0>,
  "urgency": "<low|medium|high>"
}}

Rules:
- Only include genuine, identifiable cross-team blocker relationships.
- If no blockers or connections found, return: []
- Do NOT fabricate relationships.

Team standup updates:
{updates_block}
"""


def _format_updates_block(updates: List[StandupUpdate]) -> str:
    lines = []
    for u in updates:
        lines.append(f"--- {u.member_name} ---")
        if u.done:
            lines.append(f"  Completed: {u.done}")
        if u.today:
            lines.append(f"  Today: {u.today}")
        lines.append(f"  Blockers: {u.blockers or 'None'}")
        lines.append("")
    return "\n".join(lines)


def detect_blockers(updates: List[StandupUpdate], max_retries: int = 3) -> List[BlockerLink]:
    """
    Analyze all team updates for cross-team blocker relationships.
    """
    updates_with_context = [u for u in updates if u.blockers or u.today or u.done]
    if len(updates_with_context) < 2:
        logger.info("Not enough updates for blocker detection.")
        return []

    updates_block = _format_updates_block(updates_with_context)
    prompt = BLOCKER_DETECTION_PROMPT.format(updates_block=updates_block)

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Blocker detection attempt {attempt}...")
            raw = generate_with_fallback(prompt).strip()

            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)

            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("Expected JSON array")

            links = []
            for item in parsed:
                try:
                    links.append(BlockerLink(
                        blocker_owner=item["blocker_owner"],
                        blocker_text=item["blocker_text"],
                        resolver_candidate=item["resolver_candidate"],
                        resolver_rationale=item.get("resolver_rationale", ""),
                        confidence=float(item.get("confidence", 0.5)),
                        urgency=item.get("urgency", "medium"),
                    ))
                except (KeyError, TypeError) as e:
                    logger.warning(f"Skipping malformed entry: {e}")

            logger.info(f"Detected {len(links)} blocker link(s).")
            return links

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Attempt {attempt} failed: {e}")
            if attempt == max_retries:
                return []

    return []
