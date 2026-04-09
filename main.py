"""
Main FastAPI Application — Async Standup Agent
Serves the REST API, handles voice uploads, and orchestrates the pipeline.
"""
import logging
import os
import shutil
import uuid

# Automatically add the ffmpeg winget installation to the system path
ffmpeg_path = r"C:\Users\muham\AppData\Local\Microsoft\WinGet\Links"
if ffmpeg_path not in os.environ["PATH"]:
    os.environ["PATH"] += os.pathsep + ffmpeg_path

from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import aiofiles
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Load environment variables from .env
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# App Lifespan (startup / shutdown)
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Async Standup Agent starting up...")

    # Ensure directories exist
    Path(os.getenv("UPLOAD_DIR", "uploads")).mkdir(exist_ok=True)
    Path("data").mkdir(exist_ok=True)

    # Start scheduler
    from scheduler import get_scheduler
    scheduler = get_scheduler()
    scheduler.start()
    logger.info("Scheduler started.")

    yield  # App runs here

    # Shutdown
    scheduler.shutdown()
    logger.info("Scheduler stopped. Goodbye!")


# ─────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────

app = FastAPI(
    title="Async Standup Agent",
    description="AI-powered async standup — voice notes → GenAI digest → Slack/Notion",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow the web UI to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the web UI from the /web directory
web_dir = Path(__file__).parent / "web"
if web_dir.exists():
    app.mount("/web", StaticFiles(directory=str(web_dir), html=True), name="web")


# ─────────────────────────────────────────────
# Background Pipeline Task
# ─────────────────────────────────────────────

async def _process_submission(update_id: str, audio_path: str, member_name: str, member_id: str):
    """
    Background task: runs Stages 2 & 3 of the pipeline after audio upload.
    (Stages 4–7 run at cutoff time via scheduler.)
    """
    from storage.store import save_update, load_updates
    from pipeline.transcribe import transcribe_audio
    from pipeline.extract import extract_structured_update
    from models.schemas import StandupUpdate

    try:
        logger.info(f"Processing submission {update_id} for {member_name}...")

        # Stage 2: Transcribe
        transcript = transcribe_audio(audio_path)
        logger.info(f"Transcript for {member_name}: {transcript[:100]}...")

        # Stage 3: Extract structured fields
        extracted = extract_structured_update(transcript)

        # Save update
        update = StandupUpdate(
            id=update_id,
            member_name=member_name,
            member_id=member_id,
            audio_path=audio_path,
            transcript=transcript,
            done=extracted["done"],
            today=extracted["today"],
            blockers=extracted["blockers"],
        )
        save_update(update)
        logger.info(f"✅ Update saved for {member_name}.")

    except Exception as e:
        logger.error(f"Background processing failed for {update_id}: {e}")


# ─────────────────────────────────────────────
# API Routes
# ─────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    """Redirect to the web UI."""
    return """
    <html><body>
    <h2>Async Standup Agent API is running! 🚀</h2>
    <p><a href="/web/index.html">Open Web UI</a></p>
    <p><a href="/docs">API Docs</a></p>
    </body></html>
    """


@app.post("/submit")
async def submit_standup(
    background_tasks: BackgroundTasks,
    audio: UploadFile = File(...),
    member_name: str = Form(...),
    member_id: str = Form(...),
):
    """
    Stage 1: Accept a voice note upload.
    Saves the audio and queues background processing (Stages 2–3).
    """
    if not member_name.strip():
        raise HTTPException(status_code=400, detail="member_name is required.")

    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads"))
    update_id = str(uuid.uuid4())

    # Save audio file
    ext = Path(audio.filename).suffix if audio.filename else ".ogg"
    file_path = upload_dir / f"{update_id}{ext}"

    async with aiofiles.open(file_path, "wb") as f:
        content = await audio.read()
        await f.write(content)

    logger.info(f"Audio saved: {file_path} ({len(content)} bytes) for {member_name}")

    # Queue background processing
    background_tasks.add_task(
        _process_submission,
        update_id=update_id,
        audio_path=str(file_path),
        member_name=member_name.strip(),
        member_id=member_id.strip(),
    )

    return JSONResponse({
        "success": True,
        "message": f"Update received for {member_name}. Processing in background.",
        "update_id": update_id,
        "member_name": member_name,
    })


@app.get("/status")
async def get_status():
    """Return today's submission status."""
    from storage.store import load_updates
    updates = load_updates()
    return {
        "date": date.today().isoformat(),
        "total": len(updates),
        "submitted_members": [u.member_name for u in updates],
        "updates": [
            {
                "member_name": u.member_name,
                "submitted_at": str(u.submitted_at),
                "has_transcript": bool(u.transcript),
                "done": u.done,
                "today": u.today,
                "blockers": u.blockers,
            }
            for u in updates
        ],
    }


@app.get("/digest/latest")
async def get_latest_digest():
    """Return the latest generated digest."""
    from storage.store import load_digest
    digest = load_digest()
    if not digest:
        return JSONResponse(
            {"message": "No digest generated yet for today."},
            status_code=404,
        )
    return {
        "date": digest.date,
        "total_members": digest.total_members,
        "markdown_digest": digest.markdown_digest,
        "blocker_links": [b.model_dump() for b in digest.blocker_links],
        "clusters": [c.model_dump() for c in digest.clusters],
        "delivered_to_slack": digest.delivered_to_slack,
        "delivered_to_notion": digest.delivered_to_notion,
        "generated_at": str(digest.generated_at),
    }


@app.post("/digest/trigger")
async def trigger_digest_now(background_tasks: BackgroundTasks):
    """
    Manually trigger the digest pipeline (for testing).
    Runs all stages 3–7 in the background.
    """
    from scheduler import _run_daily_pipeline
    background_tasks.add_task(_run_daily_pipeline)
    return {"message": "Digest pipeline triggered. Check /digest/latest in ~30 seconds."}


@app.get("/history")
async def get_history():
    """Return dates with stored digests."""
    from storage.store import list_all_dates
    return {"dates": list_all_dates()}


@app.get("/digest/{target_date}")
async def get_digest_by_date(target_date: str):
    """Return digest for a specific date (YYYY-MM-DD)."""
    from storage.store import load_digest
    digest = load_digest(target_date)
    if not digest:
        raise HTTPException(status_code=404, detail=f"No digest found for {target_date}.")
    return {
        "date": digest.date,
        "markdown_digest": digest.markdown_digest,
        "total_members": digest.total_members,
    }


@app.delete("/data/clear")
async def clear_today():
    """Clear today's data (for testing). USE WITH CARE."""
    today_file = Path("data") / f"{date.today().isoformat()}.json"
    if today_file.exists():
        today_file.unlink()
    # Clear uploads
    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads"))
    cleared = 0
    for f in upload_dir.iterdir():
        if f.is_file():
            f.unlink()
            cleared += 1
    return {"message": f"Today's data cleared. Removed {cleared} audio file(s)."}
