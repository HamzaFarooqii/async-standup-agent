"""
Stage 7: Delivery — posts digest to Slack and Notion, DMs blocker owners.
Uses proper native formatting for each platform:
  - Slack: Block Kit with mrkdwn (*bold*, not **bold**)
  - Notion: Rich text blocks (heading_2, bulleted_list_item, paragraph)
"""
import logging
import os
import re
from typing import Optional

from models.schemas import DailyDigest, BlockerLink

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _md_to_slack(text: str) -> str:
    """Convert Markdown formatting to Slack mrkdwn."""
    # **bold** → *bold*
    text = re.sub(r"\*\*(.*?)\*\*", r"*\1*", text)
    # Remove ## heading markers (keep the text, Slack doesn't support headings inline)
    text = re.sub(r"^#{1,3}\s+", "", text, flags=re.MULTILINE)
    return text.strip()


def _md_to_slack_blocks(markdown: str) -> list:
    """
    Convert the markdown digest into Slack Block Kit blocks.
    Each ## heading becomes a bold header section.
    Each bullet/paragraph becomes a section block.
    """
    blocks = []
    lines = markdown.strip().split("\n")
    buffer = []

    def flush_buffer():
        if buffer:
            joined = "\n".join(buffer).strip()
            if joined:
                blocks.append({
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": _md_to_slack(joined)}
                })
            buffer.clear()

    for line in lines:
        if line.startswith("## "):
            flush_buffer()
            heading_text = line[3:].strip()
            # Remove markdown bold from headings, use Slack bold
            heading_text = re.sub(r"\*\*(.*?)\*\*", r"*\1*", heading_text)
            blocks.append({"type": "divider"})
            blocks.append({
                "type": "header",
                "text": {"type": "plain_text", "text": heading_text, "emoji": True}
            })
        elif line.strip() == "":
            flush_buffer()
        else:
            buffer.append(line)

    flush_buffer()
    return blocks


def _parse_markdown_to_notion_blocks(markdown: str) -> list:
    """
    Parse the markdown digest into proper Notion API block objects.
    Supports: ## headings, * bullet lists, **bold** inline, plain paragraphs.
    """
    blocks = []
    lines = markdown.strip().split("\n")

    def rich_text(text: str) -> list:
        """Split a line into Notion rich_text segments handling **bold**."""
        segments = []
        parts = re.split(r"(\*\*.*?\*\*)", text)
        for part in parts:
            if part.startswith("**") and part.endswith("**"):
                segments.append({
                    "type": "text",
                    "text": {"content": part[2:-2]},
                    "annotations": {"bold": True}
                })
            elif part:
                segments.append({
                    "type": "text",
                    "text": {"content": part},
                    "annotations": {"bold": False}
                })
        return segments

    for line in lines:
        line_stripped = line.strip()

        if not line_stripped:
            continue

        # ## Heading → heading_2
        if line_stripped.startswith("## "):
            heading_text = re.sub(r"\*\*(.*?)\*\*", r"\1", line_stripped[3:])
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"type": "text", "text": {"content": heading_text}}]
                }
            })

        # ### Heading → heading_3
        elif line_stripped.startswith("### "):
            heading_text = re.sub(r"\*\*(.*?)\*\*", r"\1", line_stripped[4:])
            blocks.append({
                "object": "block",
                "type": "heading_3",
                "heading_3": {
                    "rich_text": [{"type": "text", "text": {"content": heading_text}}]
                }
            })

        # * or - bullet → bulleted_list_item
        elif line_stripped.startswith("* ") or line_stripped.startswith("- "):
            content = line_stripped[2:]
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {
                    "rich_text": rich_text(content)
                }
            })

        # Normal paragraph
        else:
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {
                    "rich_text": rich_text(line_stripped)
                }
            })

    return blocks


# ─────────────────────────────────────────────
# Slack Delivery
# ─────────────────────────────────────────────

def deliver_to_slack(digest: DailyDigest) -> bool:
    """
    Post the digest to the configured Slack channel using Block Kit.
    Also posts blocker alert threads.
    """
    try:
        from slack_sdk import WebClient
        from slack_sdk.errors import SlackApiError

        token = os.getenv("SLACK_BOT_TOKEN")
        channel = os.getenv("SLACK_CHANNEL_ID")

        if not token or not channel or token.startswith("xoxb-your"):
            logger.warning("Slack credentials not set. Skipping Slack delivery.")
            return False

        client = WebClient(token=token)

        # Build Block Kit blocks from the markdown digest
        blocks = _md_to_slack_blocks(digest.markdown_digest)

        # Post the digest using Block Kit
        response = client.chat_postMessage(
            channel=channel,
            text=f"Daily Standup Digest - {digest.date}",  # fallback for notifications
            blocks=blocks,
        )
        logger.info(f"Digest posted to Slack channel {channel}.")

        # Post blocker alerts as thread replies
        for link in digest.blocker_links:
            if link.confidence >= 0.5:
                dm_text = (
                    f":rotating_light: *Blocker Alert*\n"
                    f"*{link.blocker_owner}* is blocked: _{link.blocker_text}_\n"
                    f":point_right: *{link.resolver_candidate}*, you may be able to help!\n"
                    f"_{link.resolver_rationale}_\n"
                    f"Urgency: *{link.urgency.upper()}*"
                )
                try:
                    client.chat_postMessage(
                        channel=channel,
                        text=dm_text,
                        thread_ts=response["ts"],
                        mrkdwn=True,
                    )
                except SlackApiError as e:
                    logger.warning(f"Failed to post blocker thread: {e}")

        return True

    except ImportError:
        logger.error("slack-sdk not installed.")
        return False
    except Exception as e:
        logger.error(f"Slack delivery failed: {e}")
        return False


# ─────────────────────────────────────────────
# Notion Delivery
# ─────────────────────────────────────────────

def deliver_to_notion(digest: DailyDigest) -> bool:
    """
    Append the digest as a new child page with proper Notion rich-text blocks.
    Headings, bullet points, and bold text are rendered natively — no raw markdown.
    """
    try:
        from notion_client import Client

        token = os.getenv("NOTION_TOKEN")
        parent_page_id = os.getenv("NOTION_PAGE_ID")

        if not token or not parent_page_id or parent_page_id == "your_notion_page_id":
            logger.warning("Notion credentials not set. Skipping Notion delivery.")
            return False

        client = Client(auth=token)

        # Parse markdown into proper Notion blocks
        notion_blocks = _parse_markdown_to_notion_blocks(digest.markdown_digest)

        new_page = client.pages.create(
            parent={"page_id": parent_page_id},
            properties={
                "title": [
                    {
                        "type": "text",
                        "text": {"content": f"Standup Digest — {digest.date}"},
                    }
                ]
            },
            children=notion_blocks,
        )
        logger.info(f"Digest posted to Notion page: {new_page['id']}")
        return True

    except ImportError:
        logger.error("notion-client not installed.")
        return False
    except Exception as e:
        logger.error(f"Notion delivery failed: {e}")
        return False


# ─────────────────────────────────────────────
# Combined Delivery
# ─────────────────────────────────────────────

def deliver_digest(digest: DailyDigest) -> DailyDigest:
    """Deliver the digest to all configured channels."""
    logger.info("Starting digest delivery...")

    slack_ok = deliver_to_slack(digest)
    notion_ok = deliver_to_notion(digest)

    digest.delivered_to_slack = slack_ok
    digest.delivered_to_notion = notion_ok

    logger.info(f"Delivery complete. Slack: {slack_ok}, Notion: {notion_ok}")
    return digest
