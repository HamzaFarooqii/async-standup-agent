"""
APScheduler — Triggers the digest pipeline at the daily cutoff time.
"""
import logging
import os
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler = None


async def _run_daily_pipeline():
    """Triggered at cutoff time — runs the full digest pipeline."""
    logger.info(f"⏰ Daily cutoff triggered at {datetime.now().isoformat()}")

    # Import here to avoid circular import at startup
    from storage.store import load_updates, save_digest
    from pipeline.extract import extract_structured_update
    from pipeline.detect_blockers import detect_blockers
    from pipeline.cluster import run_clustering_pipeline
    from pipeline.generate_digest import generate_digest
    from pipeline.deliver import deliver_digest

    updates = load_updates()
    if not updates:
        logger.warning("No standup updates found for today. Skipping digest.")
        return

    logger.info(f"Processing {len(updates)} updates...")

    # Stage 3: Structured extraction (for any not yet extracted)
    for update in updates:
        if update.transcript and not update.done and not update.today:
            extracted = extract_structured_update(update.transcript)
            update.done = extracted["done"]
            update.today = extracted["today"]
            update.blockers = extracted["blockers"]

    # Stage 4: Cross-team blocker detection
    blocker_links = detect_blockers(updates)

    # Stage 5: Semantic clustering
    updates, clusters = run_clustering_pipeline(updates)

    # Stage 6: Generate digest
    digest = generate_digest(updates, clusters, blocker_links)

    # Save to storage
    save_digest(digest)

    # Stage 7: Deliver
    digest = deliver_digest(digest)

    logger.info("✅ Daily pipeline complete!")
    logger.info(f"   Slack: {digest.delivered_to_slack}, Notion: {digest.delivered_to_notion}")


def get_scheduler() -> AsyncIOScheduler:
    """Return (and lazy-init) the global scheduler."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
        cutoff_hour = int(os.getenv("CUTOFF_HOUR", "10"))
        cutoff_minute = int(os.getenv("CUTOFF_MINUTE", "0"))

        _scheduler.add_job(
            _run_daily_pipeline,
            trigger=CronTrigger(hour=cutoff_hour, minute=cutoff_minute),
            id="daily_digest",
            name="Daily Standup Digest",
            replace_existing=True,
        )
        logger.info(f"Scheduler configured: daily pipeline at {cutoff_hour:02d}:{cutoff_minute:02d}")

    return _scheduler
