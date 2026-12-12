"""Publish 1 daily Evergreen SEO checklist article (800-1,050 words) for US pet & home readers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import ARTICLES_JSON, BRAND_NAME, SEO_BACKLOG_JSON, SITE_URL
from editorial_guard import audit_article
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image, queue_pending_image_request

def _current_us_season(dt: datetime | None = None) -> str:
    month = (dt or datetime.now(timezone.utc)).month
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    return "fall"


EVERGREEN_TOPICS: List[Dict[str, str]] = [
    {
        "category": "pet",
        "sub_category": "dogs",
        "season": "spring",
        "topic": "Spring & Summer Tick, Lawn Chemical, and Paw-Wash Safety Checklist for U.S. Dog Owners",
        "query": "dog walking green backyard lawn sunlight",
    },
    {
        "category": "pet",
        "sub_category": "pet-alerts",
        "season": "winter",
        "topic": "Winter De-Icer Salt, Antifreeze & Holiday Toxic Food Checklist for U.S. Dogs and Cats",
        "query": "dog walking snowy winter sidewalk daylight",
    },
    {
        "category": "pet",
        "sub_category": "dogs",
        "season": "summer",
        "topic": "Summer Heatstroke & Hot Asphalt Paw-Burn Prevention Checklist for U.S. Pet Owners",
        "query": "dog walking on shaded suburban sidewalk morning",
    },
    {
        "category": "pet",
        "sub_category": "pet-alerts",
        "season": "fall",
        "topic": "Holiday & Fall Toxic Foods Checklist: Chocolate, Xylitol, Grapes, and Lily Safety for Pets",
        "query": "dog and cat resting inside cozy kitchen",
    },
    {
        "category": "home",
        "sub_category": "kitchen",
        "season": "all",
        "topic": "The Weekly Pet-Safe Kitchen & Pantry Reset Checklist for Busy U.S. Households",
        "query": "organized modern kitchen pantry glass jars",
    },
    {
        "category": "pet",
        "sub_category": "cats",
        "season": "all",
        "topic": "Multi-Cat Litter Box & Odor Control Checklist: Placement, Substrate, and Daily Maintenance",
        "query": "indoor cat relaxing bright living room",
    },
    {
        "category": "home",
        "sub_category": "home-cleaning",
        "season": "all",
        "topic": "Hardwood Floor & Area Rug Protection Checklist for Homes With Large Dogs",
        "query": "dog sleeping on clean living room rug",
    },
    {
        "category": "pet",
        "sub_category": "pet-alerts",
        "season": "all",
        "topic": "Emergency Pet First-Aid & Poison-Proofing Checklist Every U.S. Home Needs",
        "query": "veterinarian checking happy golden retriever",
    },
    {
        "category": "home",
        "sub_category": "home-cleaning",
        "season": "all",
        "topic": "Washing Machine, Dishwasher, and Refrigerator Coil Maintenance Checklist to Prevent Odor",
        "query": "clean laundry room folded towels home",
    },
    {
        "category": "home",
        "sub_category": "readiness",
        "season": "winter",
        "topic": "Winter Storm & Power Outage Home and Pet Readiness Checklist for U.S. Families",
        "query": "cozy home emergency flashlight candles winter evening",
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

    current_season = _current_us_season()
    published_sub_counts: Dict[str, int] = {}
    for art in articles:
        if art.get("status") == "published":
            sc = str(art.get("sub_category", "")).strip().lower()
            if sc:
                published_sub_counts[sc] = published_sub_counts.get(sc, 0) + 1

    backlog: List[Dict[str, Any]] = []
    selected_backlog_idx: int | None = None
    if SEO_BACKLOG_JSON.exists():
        try:
            loaded_backlog = json.loads(SEO_BACKLOG_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded_backlog, list):
                backlog = loaded_backlog
                best_score = -1.0
                for idx, entry in enumerate(backlog):
                    if isinstance(entry, dict) and entry.get("status", "pending") == "pending":
                        score = float(entry.get("priority_score", 0.0))
                        entry_season = str(entry.get("season", "all")).lower()
                        if entry_season == current_season:
                            score += 5.0
                        elif entry_season == "all":
                            score += 1.5
                        entry_sub = str(entry.get("sub_category", "")).strip().lower()
                        if entry_sub:
                            sub_cnt = published_sub_counts.get(entry_sub, 0)
                            if sub_cnt < 4:
                                score += 4.0
                            elif sub_cnt < 6:
                                score += 2.0
                        if selected_backlog_idx is None or score > best_score:
                            best_score = score
                            selected_backlog_idx = idx
        except Exception:
            backlog = []

    if selected_backlog_idx is not None:
        topic_meta = backlog[selected_backlog_idx]
    else:
        seasonal_pool = [t for t in EVERGREEN_TOPICS if t.get("season") == current_season] or EVERGREEN_TOPICS
        day_idx = datetime.now(timezone.utc).timetuple().tm_yday
        topic_meta = seasonal_pool[day_idx % len(seasonal_pool)]

    category = topic_meta["category"]
    sub_category = topic_meta.get("sub_category", "")
    target_keyword = topic_meta.get("target_keyword", "")
    secondary_kws = topic_meta.get("gsc_secondary_keywords") or []
    secondary_guidance = (
        f"\nSecondary GSC keywords to weave in naturally: {', '.join(secondary_kws[:5])}"
        if secondary_kws
        else ""
    )
    seed_faqs = topic_meta.get("faqs") if isinstance(topic_meta.get("faqs"), list) else []
    faq_guidance = (
        f"Seed FAQ questions to answer concisely: {json.dumps([f.get('question') for f in seed_faqs], ensure_ascii=False)}"
        if seed_faqs
        else "Include 3-4 practical U.S. reader FAQ question-and-answer pairs."
    )

    prompt = f"""You are Senior Evergreen Editor at "{BRAND_NAME}" ({SITE_URL}), a U.S. Pets & Home lifestyle publication.
Topic: {topic_meta['topic']}
Category: {category}
Target Long-Tail Keyword: {target_keyword or topic_meta['topic']}{secondary_guidance}

Write a deeply practical, original evergreen checklist guide strictly between 800 and 1,050 words.
Requirements:
- U.S. English, measurements in inches/feet/cups/Fahrenheit where relevant.
- Grounded, practical checklist style for American households with pets and chores—no fluff, no robotic transitions.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "tapestry", "game-changer", "unlock the secrets", "in conclusion", "look no further").
- Structure body_html with 4-5 clear <h2> headings, bulleted checklists (<ul><li><strong>...</strong> ...</li></ul>), and a short maintenance schedule.
- {faq_guidance}

Return strictly JSON:
{{
  "title": "SEO-friendly U.S. headline (55-82 chars)",
  "excerpt": "Compelling 1-2 sentence meta summary (130-165 chars)",
  "takeaways": ["Concise takeaway 1", "Concise takeaway 2", "Concise takeaway 3"],
  "body_html": "<p>...</p><h2>...</h2>...",
  "faqs": [
    {{"question": "Specific U.S. homeowner/pet-owner question?", "answer": "Direct 1-3 sentence practical answer."}}
  ],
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
    item_id = f"evergreen-{today_str}-{topic_meta.get('id', category)}"
    short_hash = hashlib.sha256(f"{item_id}|{slug}".encode("utf-8")).hexdigest()[:6]
    img_local, credit_html = fetch_and_prepare_image(
        topic_meta["query"], title, category, short_hash, gemini=gemini
    )

    draft_faqs = [
        {"question": str(f.get("question", "")).strip(), "answer": str(f.get("answer", "")).strip()}
        for f in (draft.get("faqs") or [])
        if isinstance(f, dict) and str(f.get("question", "")).strip() and str(f.get("answer", "")).strip()
    ][:4]
    final_faqs = draft_faqs or seed_faqs[:4]

    published_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    article_record: Dict[str, Any] = {
        "id": item_id,
        "title": title,
        "slug": slug,
        "hash6": short_hash,
        "category": category,
        "persona": f"{BRAND_NAME} Evergreen Desk",
        "status": "published",
        "is_evergreen": True,
        "is_pillar": bool(topic_meta.get("is_pillar", True)),
        "season": str(topic_meta.get("season") or current_season),
        "excerpt": draft.get("excerpt", "").strip()[:220],
        "body_html": body_html,
        "source_name": f"{BRAND_NAME} Editorial Standards",
        "source_url": f"{SITE_URL}/editorial-policy.html",
        "published_at": published_at,
        "image_local": img_local or "",
        "image_alt": draft.get("image_alt", title).strip(),
        "image_query": topic_meta["query"],
        "media_credit_html": credit_html or "",
        "word_count": metrics["word_count"],
    }
    if sub_category:
        article_record["sub_category"] = sub_category
    if target_keyword:
        article_record["target_keyword"] = target_keyword
    if isinstance(draft.get("takeaways"), list) and draft["takeaways"]:
        article_record["takeaways"] = [str(x).strip() for x in draft["takeaways"][:4] if str(x).strip()]
    if final_faqs:
        article_record["faqs"] = final_faqs

    if not img_local or not credit_html:
        queue_pending_image_request(
            article_record,
            [topic_meta["query"], title],
            reason="no_clean_stock_passed_vision_qc",
        )
        print(f"[publish_niche_seo] Queued evergreen draft {item_id} into Pending Queue (no clean stock photo).")
        return False

    articles.insert(0, article_record)

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if selected_backlog_idx is not None:
        backlog[selected_backlog_idx]["status"] = "published"
        backlog[selected_backlog_idx]["published_at"] = published_at
        SEO_BACKLOG_JSON.write_text(
            json.dumps(backlog, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    print(f"[publish_niche_seo] Published evergreen guide ({metrics['word_count']} words): {title}")
    return True


if __name__ == "__main__":
    publish_daily_evergreen()
