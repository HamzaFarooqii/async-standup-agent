"""
Shared Gemini client with automatic model fallback.
If the configured model is down (503) or rate-limited (429), 
it automatically tries the next model in the fallback list.
"""
import os
import time
import logging
from google import genai

logger = logging.getLogger(__name__)

# Fallback model order — first working one wins
FALLBACK_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]

_client = None


def get_client() -> genai.Client:
    """Return the shared Gemini client (lazy-initialized)."""
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY is not set in .env")
        _client = genai.Client(api_key=api_key)
    return _client


def get_model() -> str:
    """Return the configured model name."""
    return os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest")


def generate_with_fallback(contents: str, max_retries: int = 3) -> str:
    """
    Call Gemini with automatic model fallback.
    
    Tries the configured model first, then falls back down the list
    if we hit a 503 (overloaded) or 429 (rate limit) error.
    
    Args:
        contents: The prompt text.
        max_retries: Per-model retry attempts on transient errors.
    
    Returns:
        The response text from the model.
    
    Raises:
        RuntimeError: If all models fail.
    """
    client = get_client()
    primary = get_model()

    # Build model list: configured model first, then fallbacks
    models_to_try = [primary] + [m for m in FALLBACK_MODELS if m != primary]

    last_error = None
    for model in models_to_try:
        for attempt in range(1, max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                )
                if model != primary:
                    logger.info(f"Used fallback model: {model} (primary {primary} was unavailable)")
                return response.text
            except Exception as e:
                err_str = str(e)
                if "503" in err_str or "UNAVAILABLE" in err_str:
                    # Server overloaded — wait a bit and try next model
                    logger.warning(f"Model {model} is overloaded (attempt {attempt}). Waiting 3s...")
                    time.sleep(3)
                    if attempt == max_retries:
                        last_error = e
                        break  # Try next model
                elif "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    # Rate limited — skip to next model immediately
                    logger.warning(f"Model {model} is rate-limited. Trying next model...")
                    last_error = e
                    break
                else:
                    # Other error — re-raise immediately
                    raise

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


def embed_with_fallback(texts: list) -> list:
    """
    Generate embeddings with fallback support.
    
    Args:
        texts: List of strings to embed.
    
    Returns:
        List of embedding vectors (list of floats each).
    """
    client = get_client()
    embedding_models = ["gemini-embedding-001", "gemini-embedding-2-preview"]

    for model in embedding_models:
        try:
            result = client.models.embed_content(
                model=model,
                contents=texts,
            )
            return [e.values for e in result.embeddings]
        except Exception as e:
            logger.warning(f"Embedding model {model} failed: {str(e)[:100]}")

    raise RuntimeError("All embedding models failed.")
