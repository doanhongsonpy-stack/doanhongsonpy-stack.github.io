"""Weekly storage hygiene: prune stale queued drafts and orphaned local images."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from config import ARTICLES_DIR, ARTICLES_JSON, IMAGES_DIR


def run_cleanup(retention_days: int = 120) -> None:
    if not ARTICLES_JSON.exists():
        print("[cleanup_storage] Nothing to clean.")
        return

    articles: List[Dict[str, Any]] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    kept: List[Dict[str, Any]] = []
    removed_queued = 0
    for art in articles:
        if art.get("status") == "queued":
            try:
                dt = datetime.fromisoformat(str(art.get("published_at", "")).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < cutoff:
                    removed_queued += 1
                    continue
            except Exception:
                pass
        kept.append(art)

    referenced_images = {
        Path(a.get("image_local", "")).name
        for a in kept
        if a.get("status") == "published" and a.get("image_local")
    }
    referenced_html = {
        f"{a.get('slug')}-{a.get('hash6')}.html"
        for a in kept
        if a.get("status") == "published" and a.get("slug") and a.get("hash6")
    }

    removed_imgs = 0
    for img_path in IMAGES_DIR.glob("*.jpg"):
        if img_path.name not in referenced_images:
            img_path.unlink(missing_ok=True)
            removed_imgs += 1

    removed_html = 0
    for html_path in ARTICLES_DIR.glob("*.html"):
        if html_path.name not in referenced_html:
            html_path.unlink(missing_ok=True)
            removed_html += 1

    ARTICLES_JSON.write_text(
        json.dumps(kept, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"[cleanup_storage] Pruned {removed_queued} stale queued drafts, "
        f"{removed_imgs} orphan images, {removed_html} orphan article HTML files."
    )


if __name__ == "__main__":
    run_cleanup()
