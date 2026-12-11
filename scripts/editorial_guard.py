"""Editorial quality guard against AI clichés, thin content, and unsafe advice."""

from __future__ import annotations

import re
from html import unescape
from typing import Dict, List, Tuple

AI_CLICHES = [
    "in today's fast-paced world",
    "in conclusion",
    "delve into",
    "let's dive in",
    "tapestry of",
    "game-changer",
    "unlock the secrets",
    "testament to",
    "look no further",
    "at the end of the day",
    "it is important to note",
    "moreover, it is worth noting",
    "elevate your",
    "embark on a journey",
]

UNSAFE_MEDICAL_CLAIMS = [
    "cure cancer",
    "replaces veterinary care",
    "skip the vet",
    "guaranteed cure",
]


def strip_html(html_text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html_text or "")
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def count_words(html_text: str) -> int:
    plain = strip_html(html_text)
    return len(plain.split()) if plain else 0


def audit_article(
    title: str,
    body_html: str,
    category: str,
    min_words: int = 350,
    max_words: int = 1300,
) -> Tuple[bool, List[str], Dict[str, int]]:
    """Return (passed, issues, metrics) for an article draft."""
    issues: List[str] = []
    plain = strip_html(body_html)
    lower_plain = plain.lower()
    lower_title = (title or "").lower()
    words = count_words(body_html)

    if len((title or "").strip()) < 18:
        issues.append("Title too short (<18 chars).")

    if words < min_words:
        issues.append(f"Word count {words} below minimum {min_words}.")
    if words > max_words:
        issues.append(f"Word count {words} above maximum {max_words}.")

    found_cliches = [c for c in AI_CLICHES if c in lower_plain or c in lower_title]
    if found_cliches:
        issues.append(f"AI clichés detected: {', '.join(found_cliches)}")

    found_unsafe = [u for u in UNSAFE_MEDICAL_CLAIMS if u in lower_plain]
    if found_unsafe:
        issues.append(f"Unsafe health claims detected: {', '.join(found_unsafe)}")

    if "<h2>" not in (body_html or "").lower():
        issues.append("Missing <h2> section subheadings.")

    if category not in ("pet", "home", "world"):
        issues.append(f"Invalid category '{category}'. Expected 'pet', 'home', or 'world'.")

    metrics = {
        "word_count": words,
        "cliche_count": len(found_cliches),
        "h2_count": len(re.findall(r"<h2\b", body_html or "", flags=re.I)),
    }
    return len(issues) == 0, issues, metrics
