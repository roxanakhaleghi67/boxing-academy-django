"""LLM client with two zero/near-zero-cost providers.

- ``LLM_PROVIDER=ollama``  → a model on this machine (no key, no cost).
- ``LLM_PROVIDER=openai``  → any OpenAI-compatible endpoint with a free tier
  (Groq, OpenRouter, Google Gemini, …): set LLM_BASE_URL/LLM_MODEL/LLM_API_KEY.

The key is only read on the server; the browser never sees it.
"""
import json
import urllib.request

from django.conf import settings

# Aya (and other chat models) leak their raw end-of-turn token into the text;
# stop on it so the reply ends cleanly.
STOP_TOKENS = [
    "<|END_OF_TURN_TOKEN|>", "<|START_OF_TURN_TOKEN|>",
    "<|END_OF_TEXT|>", "<|START_OF_TEXT|>",
]


def _ollama_options(**extra):
    opts = {"temperature": 0.4, "num_predict": 300, "stop": STOP_TOKENS}
    opts.update(extra)
    return opts


def _post(url, payload, headers=None, timeout=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=timeout or settings.AI_TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def available():
    if not getattr(settings, "AI_ENABLED", False):
        return False
    provider = getattr(settings, "LLM_PROVIDER", "ollama")
    try:
        if provider == "ollama":
            with urllib.request.urlopen(settings.OLLAMA_URL.rstrip("/") + "/api/tags", timeout=3):
                return True
        return bool(getattr(settings, "LLM_API_KEY", ""))
    except Exception:
        return False


def generate(system, user, timeout=None, options=None):
    """Return the model's text, or None when it is unreachable or too slow."""
    if not getattr(settings, "AI_ENABLED", False):
        return None
    provider = getattr(settings, "LLM_PROVIDER", "ollama")
    timeout = timeout or settings.AI_TIMEOUT
    try:
        if provider == "ollama":
            data = _post(
                settings.OLLAMA_URL.rstrip("/") + "/api/chat",
                {
                    "model": settings.OLLAMA_MODEL,
                    "stream": False,
                    "think": False,
                    "options": _ollama_options(**(options or {})),
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=timeout,
            )
            text = (data.get("message") or {}).get("content", "").strip()
        else:
            data = _post(
                settings.LLM_BASE_URL.rstrip("/") + "/chat/completions",
                {
                    "model": settings.LLM_MODEL,
                    "temperature": 0.4,
                    "max_tokens": 320,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                headers={"Authorization": "Bearer " + settings.LLM_API_KEY},
                timeout=timeout,
            )
            text = (data["choices"][0]["message"]["content"] or "").strip()
        return text or None
    except Exception:
        return None


def generate_stream(system, user, timeout=None, options=None):
    """Yield the model's text piece by piece, for live typing in the chat.

    Yields nothing when the model is unreachable, so the caller can fall back.
    """
    if not getattr(settings, "AI_ENABLED", False):
        return
    provider = getattr(settings, "LLM_PROVIDER", "ollama")
    timeout = timeout or settings.AI_TIMEOUT
    try:
        if provider != "ollama":
            text = generate(system, user, timeout=timeout)
            if text:
                yield text
            return
        payload = {
            "model": settings.OLLAMA_MODEL,
            "stream": True,
            "think": False,
            "options": _ollama_options(**(options or {})),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        req = urllib.request.Request(
            settings.OLLAMA_URL.rstrip("/") + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8"))
                except Exception:
                    continue
                piece = (obj.get("message") or {}).get("content", "")
                if piece:
                    yield piece
                if obj.get("done"):
                    break
    except Exception:
        return
