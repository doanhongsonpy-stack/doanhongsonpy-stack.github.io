"""Backfill clean real photographs for existing articles; never generates Editorial Graphic cards."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from typing import Any, Dict, List

from config import ARTICLES_JSON, BASE_DIR
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image, queue_pending_image_request


def _needs_backfill(article: Dict[str, Any], mode: str) -> bool:
    if article.get("status") != "published":
        return False
    if mode == "all":
        return True

    credit = (article.get("media_credit_html") or "").lower()
    if "editorial graphic" in credit or "editorial illustration" in credit:
        return True

    img_rel = (article.get("image_local") or "").lstrip("/")
    if not img_rel:
        return True

    img_path = BASE_DIR / img_rel
    if not img_path.exists():
        return True

    if img_path.stat().st_size < 15 * 1024:
        return True

    return False


def backfill_images(mode: str = "fallback_only", limit: int = 10) -> int:
    if not ARTICLES_JSON.exists():
        print("[backfill_clean_images] data/articles.json not found.")
        return 0

    articles: List[Dict[str, Any]] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    gemini = GeminiClient()

    updated = 0
    queued = 0
    processed = 0
    for art in articles:
        if processed >= limit:
            break
        if not _needs_backfill(art, mode):
            continue
        processed += 1

        title = art.get("title") or "Cozy Home Story"
        category = art.get("category") if art.get("category") in ("pet", "home") else "pet"
        hash6 = art.get("hash6") or hashlib.sha256(
            f"{art.get('id', '')}|{art.get('slug', '')}".encode("utf-8")
        ).hexdigest()[:6]
        query = art.get("image_query") or title

        print(f"[backfill_clean_images] Refreshing ({processed}/{limit}): {art.get('id')} — {title}")
        img_local, credit_html = fetch_and_prepare_image(
            query=query,
            title=title,
            category=category,
            slug_hash=hash6,
            gemini=gemini,
        )
        if not img_local or not credit_html:
            print(f"[backfill_clean_images] No clean stock photo passed QC for {art.get('id')}; queuing pending request.")
            art["hash6"] = hash6
            queue_pending_image_request(dict(art), [query, title], reason="backfill_no_clean_stock")
            queued += 1
            continue

        art["image_local"] = img_local
        art["media_credit_html"] = credit_html
        art["hash6"] = hash6
        updated += 1

    if updated > 0:
        ARTICLES_JSON.write_text(json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[backfill_clean_images] Completed. Updated {updated} article(s), queued {queued} pending request(s) (mode={mode})."
    )
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill clean real photos for Cozy Home Dispatch articles.")
    parser.add_argument(
        "--mode",
        choices=("fallback_only", "all"),
        default=os.environ.get("BACKFILL_MODE", "fallback_only"),
        help="Replace only fallback/broken images or refresh all published articles.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=int(os.environ.get("BACKFILL_LIMIT", "10")),
        help="Maximum number of articles to check in one run.",
    )
    args = parser.parse_args()
    backfill_images(mode=args.mode, limit=max(1, args.limit))


if __name__ == "__main__":
    main()
