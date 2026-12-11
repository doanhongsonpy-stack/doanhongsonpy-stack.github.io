"""Gemini API client with mandatory JSON Guard, key rotation, and Vision helper."""

from __future__ import annotations

import base64
import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from config import DEFAULT_GEMINI_MODEL

GEMINI_ENDPOINT_TMPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def collect_api_keys() -> List[str]:
    """Collect Gemini API keys from GEMINI_API_KEYS + fallback env vars without duplicates."""
    raw_keys: List[str] = []
    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi:
        raw_keys.extend([k.strip() for k in multi.split(",") if k.strip()])
    for env_name in ("GEMINI_API_KEY", "GEMINI_API_KEY_4", "GEMINI_API_KEY_5"):
        val = os.environ.get(env_name, "").strip()
        if val:
            raw_keys.append(val)

    seen = set()
    ordered: List[str] = []
    for k in raw_keys:
        if k not in seen:
            seen.add(k)
            ordered.append(k)
    return ordered


def _extract_json(text: str) -> Dict[str, Any]:
    """Parse JSON safely, stripping optional markdown code fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


class GeminiClient:
    """Thread-safe/rotation-ready Gemini Flash client enforcing JSON Guard."""

    def __init__(self, model: Optional[str] = None, timeout: int = 45) -> None:
        self.model = model or DEFAULT_GEMINI_MODEL
        self.timeout = timeout
        self.keys = collect_api_keys()
        self._cursor = 0

    def has_keys(self) -> bool:
        return len(self.keys) > 0

    def _next_key_sequence(self) -> List[str]:
        if not self.keys:
            return []
        seq = self.keys[self._cursor :] + self.keys[: self._cursor]
        self._cursor = (self._cursor + 1) % len(self.keys)
        return seq

    def generate_json(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        max_output_tokens: int = 2048,
        temperature: float = 0.4,
        image_bytes: Optional[bytes] = None,
        image_mime: str = "image/jpeg",
        images: Optional[List[Tuple[bytes, str]]] = None,
    ) -> Dict[str, Any]:
        """Call Gemini Flash expecting JSON.

        Enforces:
        - thinkingConfig: {"thinkingBudget": 0}
        - maxOutputTokens >= 1024
        - responseMimeType: "application/json"
        - automatic rotation across GEMINI_API_KEYS + GEMINI_API_KEY_4/5
        """
        keys = self._next_key_sequence()
        if not keys:
            raise RuntimeError("No Gemini API keys found in environment.")

        safe_max_tokens = max(int(max_output_tokens), 1024)
        parts: List[Dict[str, Any]] = [{"text": prompt}]
        if image_bytes is not None:
            parts.append(
                {
                    "inlineData": {
                        "mimeType": image_mime,
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                }
            )
        if images:
            for raw_bytes, mime in images:
                if raw_bytes:
                    parts.append(
                        {
                            "inlineData": {
                                "mimeType": mime or "image/jpeg",
                                "data": base64.b64encode(raw_bytes).decode("ascii"),
                            }
                        }
                    )

        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": safe_max_tokens,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

        model_candidates: List[str] = []
        for m in (self.model, "gemini-3.1-flash-lite-preview"):
            if m and m not in model_candidates:
                model_candidates.append(m)

        last_error: Optional[Exception] = None
        for model_name in model_candidates:
            url = GEMINI_ENDPOINT_TMPL.format(model=model_name)
            for idx, api_key in enumerate(keys):
                try:
                    resp = requests.post(
                        url,
                        params={"key": api_key},
                        json=payload,
                        timeout=self.timeout,
                    )
                    if resp.status_code in (429, 403, 500, 503):
                        last_error = RuntimeError(
                            f"Gemini HTTP {resp.status_code} ({model_name}) on key #{idx + 1}: {resp.text[:250]}"
                        )
                        time.sleep(0.8)
                        continue
                    resp.raise_for_status()
                    body = resp.json()
                    candidates = body.get("candidates") or []
                    if not candidates:
                        raise RuntimeError(f"Empty Gemini candidates: {body}")
                    raw_text = (
                        candidates[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "")
                    )
                    return _extract_json(raw_text)
                except Exception as exc:
                    last_error = exc
                    time.sleep(0.5)

        raise RuntimeError(f"All Gemini API keys failed. Last error: {last_error}")
