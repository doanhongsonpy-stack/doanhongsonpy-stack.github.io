"""Rewrite queued RSS items into original US English articles across 5 editorial personas
with >=60% Core / <=40% Extended pacing and even pet/home alternation."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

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
    {
        "name": "World & Breaking News Desk",
        "tone": "objective, crisp wire-service journalist delivering verified U.S. & global breaking briefings and context",
    },
]


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:72].strip("-") or "cozy-home-story"


def _parse_iso(ts: str) -> datetime:
    try:
        dt = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.fromtimestamp(0, tz=timezone.utc)


def _pick_persona(category: str, sub_category: str, index: int) -> Dict[str, str]:
    if category == "world" or sub_category == "world-news":
        return EDITORIAL_PERSONAS[5]
    if category == "pet" or sub_category == "wildlife":
        if sub_category in ("pet-alerts", "wildlife"):
            return EDITORIAL_PERSONAS[0]
        if sub_category == "cats":
            return EDITORIAL_PERSONAS[2]
        if sub_category == "dogs":
            return EDITORIAL_PERSONAS[1]
        pet_pool = EDITORIAL_PERSONAS[:3]
        return pet_pool[index % len(pet_pool)]

    if sub_category == "kitchen":
        return EDITORIAL_PERSONAS[4]
    if sub_category in ("home-cleaning", "eco", "lifestyle", "readiness"):
        return EDITORIAL_PERSONAS[3] if index % 2 == 0 else EDITORIAL_PERSONAS[4]
    home_pool = EDITORIAL_PERSONAS[3:5]
    return home_pool[index % len(home_pool)]


def _compute_recent_balance(
    articles: List[Dict[str, Any]],
) -> Tuple[int, int, int, int, str]:
    """Return (core_count, ext_count, pet_count, home_count, last_category)."""
    published = [a for a in articles if a.get("status") == "published"]
    if not published:
        return 0, 0, 0, 0, ""

    published_sorted = sorted(
        published, key=lambda x: _parse_iso(x.get("published_at", "")), reverse=True
    )
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_24h = [a for a in published_sorted if _parse_iso(a.get("published_at", "")) >= cutoff]
    window = recent_24h if len(recent_24h) >= 12 else published_sorted[:12]

    core_count = sum(1 for a in window if (a.get("tier") or "core") == "core")
    ext_count = sum(1 for a in window if (a.get("tier") or "core") == "extended")
    pet_count = sum(1 for a in window if a.get("category", "pet") == "pet")
    home_count = sum(1 for a in window if a.get("category", "pet") == "home")
    last_category = published_sorted[0].get("category", "")
    return core_count, ext_count, pet_count, home_count, last_category


def _select_next_queued_item(
    articles: List[Dict[str, Any]],
    tried_ids: Set[str],
) -> Optional[Tuple[int, Dict[str, Any]]]:
    """Select next queued item enforcing >=60% Core / <=40% Extended and pet/home alternation."""
    candidates: List[Tuple[int, Dict[str, Any]]] = [
        (i, a)
        for i, a in enumerate(articles)
        if a.get("status") == "queued" and a.get("id") not in tried_ids
    ]
    if not candidates:
        return None

    core_cnt, ext_cnt, pet_cnt, home_cnt, last_cat = _compute_recent_balance(articles)
    total = core_cnt + ext_cnt
    allow_extended = ((ext_cnt + 1) / max(1, total + 1)) <= 0.40
    prefer_core = total == 0 or (core_cnt / max(1, total)) < 0.65

    has_world = any(a.get("category") == "world" for _, a in candidates)
    if last_cat == "pet":
        preferred_cat = "home"
    elif last_cat == "home":
        preferred_cat = "world" if has_world else "pet"
    elif last_cat == "world":
        preferred_cat = "pet"
    else:
        preferred_cat = "pet" if pet_cnt <= home_cnt else "home"

    has_core = any((a.get("tier") or "core") == "core" for _, a in candidates)

    sub_counts: Dict[str, int] = {}
    for art in articles:
        if art.get("status") == "published":
            sc = (art.get("sub_category") or "").strip().lower()
            if sc:
                sub_counts[sc] = sub_counts.get(sc, 0) + 1

    def _score(pair: Tuple[int, Dict[str, Any]]) -> Tuple[int, int, int, int, int, datetime]:
        _, item = pair
        tier = (item.get("tier") or "core").lower()
        cat = item.get("category", "pet")
        sub = (item.get("sub_category") or "").strip().lower()
        sub_cnt = sub_counts.get(sub, 0)
        sub_starved = 1 if (sub and sub_cnt < 4) else 0

        if not allow_extended and has_core:
            tier_ok = 1 if tier == "core" else 0
        else:
            tier_ok = 1

        tier_pref = 1 if (prefer_core and tier == "core") or (not prefer_core and tier == "extended") else 0
        cat_pref = 1 if cat == preferred_cat else 0
        pub_dt = _parse_iso(item.get("published_at", ""))
        return (tier_ok, sub_starved, cat_pref, tier_pref, -sub_cnt, pub_dt)

    best_idx, best_item = max(candidates, key=_score)
    return best_idx, best_item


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
    tried_ids: Set[str] = set()
    max_attempts = max_per_run + 3

    for attempt in range(max_attempts):
        if published_count >= max_per_run:
            break

        picked = _select_next_queued_item(articles, tried_ids)
        if not picked:
            break

        idx, item = picked
        tried_ids.add(item.get("id", f"idx-{idx}"))

        category = item.get("category", "pet")
        sub_category = item.get("sub_category", "")
        tier = item.get("tier") or "core"
        persona = _pick_persona(category, sub_category, idx + attempt)
        raw_title = item.get("raw_title") or item.get("title", "")
        raw_summary = item.get("raw_summary") or item.get("excerpt", "")
        source_name = item.get("source_name", "US Consumer Advisory")

        if category == "world":
            prompt = f"""You are a senior wire journalist at "{BRAND_NAME}", delivering a crisp, factual global news briefing.
Assigned Editorial Desk: {persona['name']} ({persona['tone']}).
Category: world (Channel: world-news)
Source Headline: {raw_title}
Source Notes: {raw_summary}
Source Organization: {source_name}

Write a 100% original, objective U.S. English breaking news briefing strictly between 520 and 750 words (never under 450 words).
Rules:
- Use clean semantic HTML in body_html (<p>, <h2>, <ul>, <li>, <strong>) with 3-4 detailed <h2> sections such as "What Happened", "Background & Context", "Why It Matters Globally", and "What to Watch Next", each with 2 substantive paragraphs plus a bulleted summary list.
- Stick strictly to facts implied by the source notes; never invent quotes, casualties, or statistics.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "game-changer", "in conclusion", "look no further").
- Suggest a clean 3-5 word landscape documentary/editorial photo search query in image_query (city, parliament, diplomacy, landmark—no brand names).

Return strictly JSON:
{{
  "title": "Sharp wire-style headline (50-82 chars)",
  "excerpt": "1-2 sentence news summary (120-180 chars)",
  "body_html": "<p>...</p><h2>...</h2>...",
  "image_query": "short editorial landscape photo query",
  "image_alt": "descriptive alt text for accessibility"
}}"""
        else:
            prompt = f"""You are writing for "{BRAND_NAME}", a trusted U.S. lifestyle publication for pet parents and households.
Assigned Editorial Desk: {persona['name']} ({persona['tone']}).
Category: {category} (Channel: {sub_category or category}, Tier: {tier})
Source Headline: {raw_title}
Source Notes: {raw_summary}
Source Organization: {source_name}

Write a 100% original, deeply practical U.S. English article strictly between 520 and 750 words (never under 450 words).
Rules:
- Use clean semantic HTML in body_html (<p>, <h2>, <ul>, <li>, <strong>) with at least three <h2> headings and substantive paragraphs plus a practical bulleted checklist.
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
            draft = gemini.generate_json(prompt, max_output_tokens=2600, temperature=0.45)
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
            item["tier"] = tier
            if sub_category:
                item["sub_category"] = sub_category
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
            item["published_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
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
