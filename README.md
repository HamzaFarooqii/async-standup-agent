# Async Standup Agent 🤖

An AI-powered async standup tool that replaces daily meetings. Record a voice note, and the GenAI pipeline automatically transcribes, extracts, clusters, detects cross-team blockers, and delivers a digest to your team.

## Features

- 🎤 **Voice Submission** via Web UI or Telegram Bot
- 🗣️ **Auto-Transcription** using OpenAI Whisper (local, free)
- 🧠 **Structured Extraction** of Done / Today / Blockers using Gemini
- 🚨 **Cross-Team Blocker Detection** — the novel AI feature that identifies who can resolve whose blocker
- 📌 **Semantic Clustering** of work themes using Gemini Embeddings + scikit-learn
- 📋 **AI-Generated Digest** synthesized by Gemini into professional Markdown
- 📤 **Delivery** to Slack and Notion automatically
- ⏰ **Daily Scheduler** — auto-triggers the pipeline at 10:00 AM

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend API | FastAPI + Uvicorn |
| Speech-to-Text | OpenAI Whisper (local) |
| AI / LLM | Google Gemini Flash (via `google-genai` SDK) |
| Embeddings | Gemini `text-embedding-001` |
| Clustering | scikit-learn AgglomerativeClustering |
| Delivery | Slack SDK + Notion Client |
| Bot Interface | python-telegram-bot |
| Scheduler | APScheduler |
| Storage | JSON flat files (no database needed) |
| Web UI | HTML5 + CSS3 (Glassmorphism) + Vanilla JS |

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Install ffmpeg (required by Whisper for audio decoding)
```bash
winget install --id Gyan.FFmpeg -e
```

### 3. Configure environment
Copy `.env.example` to `.env` and fill in your API keys:
```bash
copy .env.example .env
```

Required keys:
- `GEMINI_API_KEY` — [Get free key](https://aistudio.google.com/app/apikey)
- `NOTION_TOKEN` + `NOTION_PAGE_ID` — [Create integration](https://www.notion.so/my-integrations)
- `SLACK_BOT_TOKEN` + `SLACK_CHANNEL_ID` — [Create Slack App](https://api.slack.com/apps)
- `TELEGRAM_BOT_TOKEN` — Create via @BotFather on Telegram

### 4. Run the server
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Open the Web UI
Navigate to: **http://localhost:8000/web/index.html**

### 6. (Optional) Run the Telegram Bot
In a separate terminal:
```bash
python bot/telegram_bot.py
```

## API Documentation
Full interactive API docs available at: **http://localhost:8000/docs**

## Project Structure
```
async_standup_agent/
├── main.py                  # FastAPI application
├── scheduler.py             # Daily pipeline scheduler
├── test_pipeline.py         # End-to-end test (no audio needed)
├── pipeline/
│   ├── gemini_client.py     # Shared Gemini client with fallback
│   ├── transcribe.py        # Stage 2: Whisper transcription
│   ├── extract.py           # Stage 3: Gemini extraction
│   ├── detect_blockers.py   # Stage 4: Cross-team blocker detection
│   ├── cluster.py           # Stage 5: Semantic clustering
│   ├── generate_digest.py   # Stage 6: Digest generation
│   └── deliver.py           # Stage 7: Slack + Notion delivery
├── models/schemas.py        # Pydantic data models
├── storage/store.py         # JSON file storage
├── bot/telegram_bot.py      # Telegram bot interface
└── web/                     # Frontend (HTML/CSS/JS)
    ├── index.html
    ├── style.css
    └── app.js
```

## Course
Generative AI — Semester 8
