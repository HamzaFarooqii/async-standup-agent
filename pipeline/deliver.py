"""
Stage 7: Delivery — posts digest to Slack and Notion, DMs blocker owners.
"""
import logging
import os
from typing import Optional

from models.schemas import DailyDigest, BlockerLink

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Slack Delivery
# ─────────────────────────────────────────────

def deliver_to_slack(digest: DailyDigest) -> bool:
    """
    Post the digest to the configured Slack channel.
    Also DMs individuals who are involved in cross-team blockers.

    Returns:
        True if delivery succeeded, False otherwise.
    """
    try:
        from slack_sdk import WebClient
        from slack_sdk.errors import SlackApiError

        token = os.getenv("SLACK_BOT_TOKEN")
        channel = os.getenv("SLACK_CHANNEL_ID")

        if not token or not channel:
            logger.warning("Slack credentials not set. Skipping Slack delivery.")
            return False

        client = WebClient(token=token)

        # Post main digest
        response = client.chat_postMessage(
            channel=channel,
            text=digest.markdown_digest,
            mrkdwn=True,
        )
        logger.info(f"Digest posted to Slack channel {channel}.")

        # DM blocker owners and resolvers
        for link in digest.blocker_links:
            if link.confidence >= 0.5:
                dm_text = (
                    f"🚨 *Blocker Alert*\n"
                    f"*{link.blocker_owner}* is blocked: _{link.blocker_text}_\n"
                    f"👉 *{link.resolver_candidate}*, you may be able to help!\n"
                    f"_{link.resolver_rationale}_\n"
                    f"Urgency: *{link.urgency.upper()}*"
                )
                try:
                    # Find user by name (simplified — in production you'd use user lookup)
                    # Post to channel as a thread reply for now
                    client.chat_postMessage(
                        channel=channel,
                        text=dm_text,
                        thread_ts=response["ts"],
                        mrkdwn=True,
                    )
                    logger.info(f"Blocker DM posted for {link.blocker_owner} → {link.resolver_candidate}")
                except SlackApiError as e:
                    logger.warning(f"Failed to post blocker DM: {e}")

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
    Append the digest as a new child page under the configured Notion page.

    Returns:
        True if delivery succeeded, False otherwise.
    """
    try:
        from notion_client import Client

        token = os.getenv("NOTION_TOKEN")
        parent_page_id = os.getenv("NOTION_PAGE_ID")

        if not token or not parent_page_id:
            logger.warning("Notion credentials not set. Skipping Notion delivery.")
            return False

        client = Client(auth=token)

        # Create a new child page for today's digest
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
            children=[
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [
                            {
                                "type": "text",
                                "text": {"content": digest.markdown_digest},
                            }
                        ]
                    },
                }
            ],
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
    """
    Deliver the digest to all configured channels.
    Updates digest delivery status flags in-place.

    Args:
        digest: The generated DailyDigest.

    Returns:
        Updated DailyDigest with delivery status.
    """
    logger.info("Starting digest delivery...")

    slack_ok = deliver_to_slack(digest)
    notion_ok = deliver_to_notion(digest)

    digest.delivered_to_slack = slack_ok
    digest.delivered_to_notion = notion_ok

    logger.info(f"Delivery complete. Slack: {slack_ok}, Notion: {notion_ok}")
    return digest
