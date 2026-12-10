"""Backfill clean editorial images (stock + Vision audit or FLUX.1-schnell AI) for existing articles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from typing import Any, Dict, List

from config import ARTICLES_JSON, BASE_DIR
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image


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

    # Small local fallback cards are typically < 15KB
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
    for art in articles:
        if updated >= limit:
            break
        if not _needs_backfill(art, mode):
            continue

        title = art.get("title") or "Cozy Home Story"
        category = art.get("category") if art.get("category") in ("pet", "home") else "pet"
        hash6 = art.get("hash6") or hashlib.sha256(
            f"{art.get('id', '')}|{art.get('slug', '')}".encode("utf-8")
        ).hexdigest()[:6]
        query = art.get("image_query") or title

        print(f"[backfill_clean_images] Refreshing ({updated + 1}/{limit}): {art.get('id')} — {title}")
        img_local, credit_html = fetch_and_prepare_image(
            query=query,
            title=title,
            category=category,
            slug_hash=hash6,
            gemini=gemini,
        )
        art["image_local"] = img_local
        art["media_credit_html"] = credit_html
        art["hash6"] = hash6
        updated += 1

    if updated > 0:
        ARTICLES_JSON.write_text(json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[backfill_clean_images] Completed. Updated {updated} article image(s) (mode={mode}).")
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill clean images for Cozy Home Dispatch articles.")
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
        help="Maximum number of articles to refresh in one run.",
    )
    args = parser.parse_args()
    backfill_images(mode=args.mode, limit=max(1, args.limit))


if __name__ == "__main__":
    main()
