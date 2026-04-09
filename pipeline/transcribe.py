"""
Stage 2: Speech-to-Text using OpenAI Whisper (runs locally, no API cost).
"""
import os
import whisper
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Load model once at startup (cached in memory)
_model = None


def _get_model():
    global _model
    if _model is None:
        model_size = os.getenv("WHISPER_MODEL", "base")
        logger.info(f"Loading Whisper model '{model_size}'...")
        _model = whisper.load_model(model_size)
        logger.info("Whisper model loaded.")
    return _model


def transcribe_audio(audio_path: str) -> str:
    """
    Transcribe an audio file to text using Whisper.

    Args:
        audio_path: Path to the audio file (.ogg, .mp3, .wav, .m4a, etc.)

    Returns:
        Clean transcript string.

    Raises:
        FileNotFoundError: If the audio file does not exist.
        RuntimeError: If transcription fails.
    """
    if not Path(audio_path).exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    logger.info(f"Transcribing: {audio_path}")
    model = _get_model()

    result = model.transcribe(
        audio_path,
        language=None,        # Auto-detect language
        task="transcribe",
        verbose=False,
        fp16=False,           # CPU safe
    )

    transcript = result["text"].strip()
    logger.info(f"Transcript ({len(transcript)} chars): {transcript[:100]}...")
    return transcript
