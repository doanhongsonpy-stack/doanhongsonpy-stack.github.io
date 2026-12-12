"""Fulfill Pending Queue image requests (data/image_requests.json + data/draft_articles.json) and rebuild site."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from build_seo import build_all
from config import ARTICLES_JSON, DRAFT_ARTICLES_JSON, IMAGE_REQUESTS_JSON, IMAGES_DIR
from gemini_client import GeminiClient
from media_engine import compress_to_editorial_jpeg, fetch_and_prepare_image


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _promote_article(
    draft_or_id: str,
    img_local: str,
    credit_html: str,
    drafts: List[Dict[str, Any]],
    articles: List[Dict[str, Any]],
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    draft = next((d for d in drafts if d.get("id") == draft_or_id), None)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    existing_idx = next((i for i, a in enumerate(articles) if a.get("id") == draft_or_id), None)
    if draft is not None:
        draft["image_local"] = img_local
        draft["media_credit_html"] = credit_html
        draft["status"] = "published"
        draft.setdefault("published_at", now_iso)
        if existing_idx is not None:
            articles[existing_idx] = draft
        else:
            articles.insert(0, draft)
        drafts = [d for d in drafts if d.get("id") != draft_or_id]
    elif existing_idx is not None:
        articles[existing_idx]["image_local"] = img_local
        articles[existing_idx]["media_credit_html"] = credit_html
        articles[existing_idx]["status"] = "published"
        articles[existing_idx].setdefault("published_at", now_iso)

    return drafts, articles


def fulfill_manual(
    article_id: str,
    image_path: Path,
    credit_html: str,
    rebuild: bool = True,
) -> bool:
    """Attach a visually verified local image to a pending request and promote the draft to published."""
    if not image_path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")

    requests_list: List[Dict[str, Any]] = _load_json(IMAGE_REQUESTS_JSON, [])
    drafts: List[Dict[str, Any]] = _load_json(DRAFT_ARTICLES_JSON, [])
    articles: List[Dict[str, Any]] = _load_json(ARTICLES_JSON, [])

    req = next((r for r in requests_list if r.get("article_id") == article_id), None)
    draft = next((d for d in drafts if d.get("id") == article_id), None)
    existing = next((a for a in articles if a.get("id") == article_id), None)

    slug = (req or draft or existing or {}).get("slug") or "story"
    hash6 = (req or draft or existing or {}).get("hash6") or hashlib.sha256(
        f"{article_id}|{slug}".encode("utf-8")
    ).hexdigest()[:6]

    dest_name = f"{hash6}.jpg"
    dest_path = IMAGES_DIR / dest_name
    compress_to_editorial_jpeg(image_path.read_bytes(), dest_path)
    img_local = f"/assets/images/{dest_name}"

    drafts, articles = _promote_article(article_id, img_local, credit_html, drafts, articles)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if req is not None:
        req["status"] = "fulfilled"
        req["image_local"] = img_local
        req["media_credit_html"] = credit_html
        req["updated_at"] = now_iso

    _save_json(DRAFT_ARTICLES_JSON, drafts)
    _save_json(ARTICLES_JSON, articles)
    _save_json(IMAGE_REQUESTS_JSON, requests_list)
    print(f"[fulfill_image_request] Fulfilled {article_id} -> {img_local}")

    if rebuild:
        build_all()
    return True


def fulfill_auto(limit: int = 10, rebuild: bool = True) -> int:
    """Process pending requests in data/image_requests.json via 2-round stock search + Vision QC."""
    requests_list: List[Dict[str, Any]] = _load_json(IMAGE_REQUESTS_JSON, [])
    pending = [r for r in requests_list if r.get("status") == "pending"]
    if not pending:
        print("[fulfill_image_request] No pending image requests.")
        return 0

    gemini = GeminiClient()
    if not gemini.has_keys():
        print("[fulfill_image_request] No Gemini API keys configured; use --article-id / --image-path for manual fulfillment.")
        return 0

    drafts: List[Dict[str, Any]] = _load_json(DRAFT_ARTICLES_JSON, [])
    articles: List[Dict[str, Any]] = _load_json(ARTICLES_JSON, [])

    fulfilled_count = 0
    for req in pending[:limit]:
        article_id = req["article_id"]
        title = req.get("title") or "Cozy Home Story"
        category = req.get("category") if req.get("category") in ("pet", "home", "world") else "pet"
        hash6 = req.get("hash6") or hashlib.sha256(
            f"{article_id}|{req.get('slug', '')}".encode("utf-8")
        ).hexdigest()[:6]
        queries = req.get("suggested_queries") or [title]
        primary_query = queries[0] if queries else title

        print(f"[fulfill_image_request] Processing {article_id}: {title}")
        img_local, credit_html = fetch_and_prepare_image(
            query=primary_query,
            title=title,
            category=category,
            slug_hash=hash6,
            gemini=gemini,
        )
        if not img_local or not credit_html:
            print(f"[fulfill_image_request] Still no Vision-approved stock photo for {article_id}; keeping pending.")
            continue

        drafts, articles = _promote_article(article_id, img_local, credit_html, drafts, articles)
        req["status"] = "fulfilled"
        req["image_local"] = img_local
        req["media_credit_html"] = credit_html
        req["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fulfilled_count += 1

    if fulfilled_count > 0:
        _save_json(DRAFT_ARTICLES_JSON, drafts)
        _save_json(ARTICLES_JSON, articles)
        _save_json(IMAGE_REQUESTS_JSON, requests_list)
        if rebuild:
            build_all()

    print(f"[fulfill_image_request] Fulfilled {fulfilled_count} pending request(s).")
    return fulfilled_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Fulfill pending image requests from data/image_requests.json.")
    parser.add_argument("--list", action="store_true", help="List pending requests and exit.")
    parser.add_argument("--limit", type=int, default=10, help="Max pending requests to process in auto mode.")
    parser.add_argument("--article-id", help="Specific article_id for direct manual fulfillment.")
    parser.add_argument("--image-path", help="Local verified photo path for manual fulfillment.")
    parser.add_argument("--credit", default="", help="Attribution HTML for manual fulfillment.")
    parser.add_argument("--no-build", action="store_true", help="Skip running build_seo.py after fulfilling.")
    args = parser.parse_args()

    if args.list:
        reqs: List[Dict[str, Any]] = _load_json(IMAGE_REQUESTS_JSON, [])
        pending = [r for r in reqs if r.get("status") == "pending"]
        print(f"Pending requests: {len(pending)}")
        for r in pending:
            print(f"- {r.get('article_id')} [{r.get('category')}] {r.get('title')} | queries={r.get('suggested_queries')}")
        return

    if args.article_id:
        if not args.image_path or not args.credit:
            parser.error("--article-id requires --image-path and --credit.")
        fulfill_manual(
            article_id=args.article_id,
            image_path=Path(args.image_path),
            credit_html=args.credit,
            rebuild=not args.no_build,
        )
        return

    fulfill_auto(limit=max(1, args.limit), rebuild=not args.no_build)


if __name__ == "__main__":
    main()
