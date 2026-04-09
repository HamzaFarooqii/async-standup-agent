"""
Stage 3: Structured Extraction using Gemini.
Extracts done / today / blockers from a raw transcript as validated JSON.
"""
import json
import logging
import os
import re
from typing import Optional

from pipeline.gemini_client import generate_with_fallback

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """You are an assistant that extracts structured information from daily standup voice transcripts.

Extract exactly three fields from the transcript below and return ONLY valid JSON — no preamble, no explanation, no markdown fences.

Schema:
{{
  "done": "<what the person completed since last standup, or null if not mentioned>",
  "today": "<what the person plans to do today, or null if not mentioned>",
  "blockers": "<any blockers, impediments, or things they are waiting on, or null if none>"
}}

Rules:
- Return ONLY the JSON object. Nothing else.
- If a field is genuinely absent or unclear, set it to null (not an empty string).
- Keep each field concise (1-3 sentences max).
- Do not add extra fields.

Transcript:
\"\"\"
{transcript}
\"\"\"
"""


def extract_structured_update(transcript: str, max_retries: int = 3) -> dict:
    """
    Extract done/today/blockers from a transcript using Gemini.

    Args:
        transcript: Raw text from Whisper transcription.
        max_retries: Number of retry attempts on parse failure.

    Returns:
        dict with keys: done, today, blockers (each str or None)
    """
    prompt = EXTRACTION_PROMPT.format(transcript=transcript)

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Extraction attempt {attempt}...")
            raw = generate_with_fallback(prompt)
            raw = raw.strip()

            # Strip markdown fences if model disobeys
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)

            parsed = json.loads(raw)

            result = {
                "done": parsed.get("done") or None,
                "today": parsed.get("today") or None,
                "blockers": parsed.get("blockers") or None,
            }
            logger.info(f"Extraction success: {result}")
            return result

        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Attempt {attempt} JSON parse failed: {e}")
            if attempt == max_retries:
                logger.error("All extraction attempts failed. Using raw transcript.")
                return {"done": transcript[:300], "today": None, "blockers": None}

    return {"done": None, "today": None, "blockers": None}
