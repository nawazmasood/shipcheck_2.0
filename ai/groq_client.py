"""Groq (OpenAI-compatible) chat client with selectable model and live model listing."""
from __future__ import annotations

import json
import re
from typing import List, Optional

import httpx

import config

FALLBACK_MODELS = ["llama-3.1-8b-instant", "llama-3.3-70b-versatile"]
NON_CHAT = ("whisper", "guard", "tts", "playai", "orpheus", "embed", "safeguard", "transcribe")


def available() -> bool:
    return bool(config.GROQ_API_KEY)


def _extract_json(text: str) -> Optional[dict]:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except Exception:
            return None


def chat_json(system: str, user: str, model: Optional[str] = None) -> Optional[dict]:
    body = {"model": model or config.GROQ_MODEL, "temperature": 0.2, "max_tokens": 1500,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
    url = f"{config.GROQ_URL}/chat/completions"
    try:
        r = httpx.post(url, headers=headers, timeout=config.GROQ_TIMEOUT_S, json={**body, "response_format": {"type": "json_object"}})
        if r.status_code == 400:  # some models reject JSON mode; retry as plain text and parse ourselves
            r = httpx.post(url, headers=headers, timeout=config.GROQ_TIMEOUT_S, json=body)
        r.raise_for_status()
        return _extract_json(r.json()["choices"][0]["message"]["content"])
    except Exception:
        return None  # rate limit, network error or bad output -> caller uses deterministic fallback


def list_models() -> List[str]:
    """Chat-capable model ids available to this API key (falls back to a small static list)."""
    try:
        r = httpx.get(f"{config.GROQ_URL}/models", headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"}, timeout=10)
        r.raise_for_status()
        ids = sorted({m["id"] for m in r.json().get("data", []) if m.get("active", True)
                      and not any(x in m["id"].lower() for x in NON_CHAT)})
        return ids or FALLBACK_MODELS
    except Exception:
        return FALLBACK_MODELS
