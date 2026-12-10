"""Rewrite queued RSS items into original US English articles across 5 editorial personas."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List

from config import ARTICLES_JSON, BRAND_NAME
from editorial_guard import audit_article
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image, queue_pending_image_request

EDITORIAL_PERSONAS: List[Dict[str, str]] = [
    {
        "name": "Pet Safety & Recall Desk",
        "tone": "calm, urgent-when-needed, consumer-safety reporter focused on FDA lot checks and vet action steps",
    },
    {
        "name": "Canine Care & Training Editor",
        "tone": "practical, empathetic US dog-parent specialist translating behavior and nutrition guidance",
    },
    {
        "name": "Feline Behavior Editor",
        "tone": "observant, science-grounded indoor-cat specialist focusing on stress reduction and daily habits",
    },
    {
        "name": "Clean & Cozy Home Desk",
        "tone": "crisp, realistic household maintenance writer giving pet-safe, time-boxed cleaning methods",
    },
    {
        "name": "Smart Kitchen & Living Editor",
        "tone": "methodical home-systems editor covering small appliances, pantry longevity, and material care",
    },
]


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:72].strip("-") or "cozy-home-story"


def _pick_persona(category: str, index: int) -> Dict[str, str]:
    pet_pool = EDITORIAL_PERSONAS[:3]
    home_pool = EDITORIAL_PERSONAS[3:]
    pool = pet_pool if category == "pet" else home_pool
    return pool[index % len(pool)]


def rewrite_queued_articles(max_per_run: int = 3) -> int:
    if not ARTICLES_JSON.exists():
        print("[write_articles] data/articles.json missing.")
        return 0

    articles: List[Dict[str, Any]] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    gemini = GeminiClient()
    if not gemini.has_keys():
        print("[write_articles] No Gemini API keys configured; skipping rewrite.")
        return 0

    published_count = 0
    for idx, item in enumerate(articles):
        if item.get("status") != "queued":
            continue
        if published_count >= max_per_run:
            break

        category = item.get("category", "pet")
        persona = _pick_persona(category, idx)
        raw_title = item.get("raw_title") or item.get("title", "")
        raw_summary = item.get("raw_summary") or item.get("excerpt", "")
        source_name = item.get("source_name", "US Consumer Advisory")

        prompt = f"""You are writing for "{BRAND_NAME}", a trusted U.S. lifestyle publication for pet parents and households.
Assigned Editorial Desk: {persona['name']} ({persona['tone']}).
Category: {category}
Source Headline: {raw_title}
Source Notes: {raw_summary}
Source Organization: {source_name}

Write a 100% original, deeply practical U.S. English article (450 to 700 words).
Rules:
- Use clean semantic HTML in body_html (<p>, <h2>, <ul>, <li>, <strong>) with at least two <h2> headings.
- Include concrete, real-world U.S. household steps or a quick checklist.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "game-changer", "in conclusion", "look no further").
- Do not fabricate quotes or statistics not implied by the notes; remind readers to consult a licensed vet for pet illness.
- Suggest a clean 3-5 word landscape stock-photo search query in image_query (no brand names).

Return strictly JSON:
{{
  "title": "Sharp U.S. headline (50-80 chars)",
  "excerpt": "1-2 sentence deck summary (120-180 chars)",
  "body_html": "<p>...</p><h2>...</h2>...",
  "image_query": "short landscape photo search phrase",
  "image_alt": "descriptive alt text for accessibility"
}}"""

        try:
            draft = gemini.generate_json(prompt, max_output_tokens=2048, temperature=0.45)
            new_title = draft["title"].strip()
            body_html = draft["body_html"].strip()
            passed, issues, metrics = audit_article(
                new_title, body_html, category, min_words=350, max_words=1000
            )
            if not passed:
                print(f"[write_articles] Editorial guard flagged {item['id']}: {issues}")
                continue

            slug = _slugify(new_title)
            short_hash = hashlib.sha256(f"{item['id']}|{slug}".encode("utf-8")).hexdigest()[:6]
            img_query = (draft.get("image_query") or new_title).strip()
            img_local, credit_html = fetch_and_prepare_image(
                img_query,
                new_title,
                category,
                short_hash,
                gemini=gemini,
            )

            item["title"] = new_title
            item["slug"] = slug
            item["hash6"] = short_hash
            item["persona"] = persona["name"]
            item["excerpt"] = draft.get("excerpt", "").strip()[:220]
            item["body_html"] = body_html
            item["image_alt"] = draft.get("image_alt", new_title).strip()
            item["image_query"] = img_query
            item["word_count"] = metrics["word_count"]

            if not img_local or not credit_html:
                item["status"] = "pending_image"
                queue_pending_image_request(
                    dict(item),
                    [img_query, new_title],
                    reason="no_clean_stock_passed_vision_qc",
                )
                print(f"[write_articles] Queued {item['id']} into draft_articles.json / image_requests.json (no real photo passed QC).")
                continue

            item["image_local"] = img_local
            item["media_credit_html"] = credit_html
            item["status"] = "published"
            published_count += 1
        except Exception as exc:
            print(f"[write_articles] Failed item {item.get('id')}: {exc}")

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[write_articles] Published {published_count} rewritten articles.")
    return published_count


if __name__ == "__main__":
    rewrite_queued_articles()
