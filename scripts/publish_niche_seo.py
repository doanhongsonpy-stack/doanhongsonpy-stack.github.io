"""Publish 1 daily Evergreen SEO checklist article (800-1,050 words) for US pet & home readers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import ARTICLES_JSON, BRAND_NAME, SITE_URL
from editorial_guard import audit_article
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image

EVERGREEN_TOPICS: List[Dict[str, str]] = [
    {
        "category": "pet",
        "topic": "Spring & Summer Tick, Lawn Chemical, and Paw-Wash Safety Checklist for U.S. Dog Owners",
        "query": "dog walking green backyard lawn sunlight",
    },
    {
        "category": "home",
        "topic": "The Weekly Pet-Safe Kitchen & Pantry Reset Checklist for Busy U.S. Households",
        "query": "organized modern kitchen pantry glass jars",
    },
    {
        "category": "pet",
        "topic": "Multi-Cat Litter Box & Odor Control Checklist: Placement, Substrate, and Daily Maintenance",
        "query": "indoor cat relaxing bright living room",
    },
    {
        "category": "home",
        "topic": "Hardwood Floor & Area Rug Protection Checklist for Homes With Large Dogs",
        "query": "dog sleeping on clean living room rug",
    },
    {
        "category": "pet",
        "topic": "Emergency Pet First-Aid & Poison-Proofing Checklist Every U.S. Home Needs",
        "query": "veterinarian checking happy golden retriever",
    },
    {
        "category": "home",
        "topic": "Washing Machine, Dishwasher, and Refrigerator Coil Maintenance Checklist to Prevent Odor",
        "query": "clean laundry room folded towels home",
    },
]


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:72].strip("-") or "evergreen-home-guide"


def publish_daily_evergreen() -> bool:
    articles: List[Dict[str, Any]] = []
    if ARTICLES_JSON.exists():
        articles = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    already_today = any(
        a.get("is_evergreen") and str(a.get("published_at", "")).startswith(today_str)
        for a in articles
    )
    if already_today:
        print(f"[publish_niche_seo] Evergreen guide already published for {today_str}.")
        return False

    gemini = GeminiClient()
    if not gemini.has_keys():
        print("[publish_niche_seo] No Gemini API keys configured; skipping evergreen generation.")
        return False

    day_idx = datetime.now(timezone.utc).timetuple().tm_yday
    topic_meta = EVERGREEN_TOPICS[day_idx % len(EVERGREEN_TOPICS)]
    category = topic_meta["category"]

    prompt = f"""You are Senior Evergreen Editor at "{BRAND_NAME}" ({SITE_URL}), a U.S. Pets & Home lifestyle publication.
Topic: {topic_meta['topic']}
Category: {category}

Write a deeply practical, original evergreen checklist guide strictly between 800 and 1,050 words.
Requirements:
- U.S. English, measurements in inches/feet/cups/Fahrenheit where relevant.
- Grounded, practical checklist style for American households with pets and chores—no fluff, no robotic transitions.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "tapestry", "game-changer", "unlock the secrets", "in conclusion", "look no further").
- Structure body_html with 4-5 clear <h2> headings, bulleted checklists (<ul><li><strong>...</strong> ...</li></ul>), and a short maintenance schedule.

Return strictly JSON:
{{
  "title": "SEO-friendly U.S. headline (55-82 chars)",
  "excerpt": "Compelling 1-2 sentence meta summary (130-165 chars)",
  "body_html": "<p>...</p><h2>...</h2>...",
  "image_alt": "Descriptive alt text for cover photo"
}}"""

    draft = gemini.generate_json(prompt, max_output_tokens=3072, temperature=0.4)
    title = draft["title"].strip()
    body_html = draft["body_html"].strip()

    passed, issues, metrics = audit_article(
        title, body_html, category, min_words=750, max_words=1150
    )
    if not passed:
        print(f"[publish_niche_seo] Evergreen draft failed editorial_guard: {issues}")
        return False

    slug = _slugify(title)
    item_id = f"evergreen-{today_str}-{category}"
    short_hash = hashlib.sha256(f"{slug}-{item_id}".encode("utf-8")).hexdigest()[:6]
    img_local, credit_html = fetch_and_prepare_image(
        topic_meta["query"], title, category, short_hash, gemini=gemini
    )

    articles.insert(
        0,
        {
            "id": item_id,
            "title": title,
            "slug": slug,
            "category": category,
            "persona": f"{BRAND_NAME} Evergreen Desk",
            "status": "published",
            "is_evergreen": True,
            "excerpt": draft.get("excerpt", "").strip()[:220],
            "body_html": body_html,
            "source_name": f"{BRAND_NAME} Editorial Standards",
            "source_url": f"{SITE_URL}/editorial-policy.html",
            "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "image_local": img_local,
            "image_alt": draft.get("image_alt", title).strip(),
            "media_credit_html": credit_html,
            "word_count": metrics["word_count"],
        },
    )

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[publish_niche_seo] Published evergreen guide ({metrics['word_count']} words): {title}")
    return True


if __name__ == "__main__":
    publish_daily_evergreen()
