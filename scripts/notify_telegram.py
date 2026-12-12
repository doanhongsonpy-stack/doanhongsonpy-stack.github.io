"""Send an optional compact editorial status report via Telegram Bot API."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

import requests

from config import ARTICLES_JSON, IMAGE_REQUESTS_JSON, SITE_URL


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[notify_telegram] Telegram secrets not configured; skipping.")
        return

    try:
        published_cnt = 0
        latest_line = "N/A"
        if ARTICLES_JSON.exists():
            articles: List[Dict[str, Any]] = json.loads(
                ARTICLES_JSON.read_text(encoding="utf-8")
            )
            published = [a for a in articles if a.get("status") == "published"]
            published.sort(key=lambda x: str(x.get("published_at", "")), reverse=True)
            published_cnt = len(published)
            if published:
                top = published[0]
                slug = str(top.get("slug", "")).strip()
                hash6 = str(top.get("hash6", "")).strip()
                top_url = f"{SITE_URL}/articles/{slug}-{hash6}.html" if (slug and hash6) else SITE_URL
                latest_line = f"{top.get('title', 'Untitled')}\n{top_url}"

        pending_cnt = 0
        if IMAGE_REQUESTS_JSON.exists():
            reqs: List[Dict[str, Any]] = json.loads(
                IMAGE_REQUESTS_JSON.read_text(encoding="utf-8")
            )
            pending_cnt = sum(1 for r in reqs if r.get("status") == "pending")

        text = (
            "Cozy Home Dispatch — Sync Report\n"
            f"Published articles: {published_cnt}\n"
            f"Pending image queue: {pending_cnt}\n"
            f"Latest: {latest_line}"
        )
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            timeout=15,
        )
        print(f"[notify_telegram] Sent status -> HTTP {resp.status_code}")
    except Exception as exc:
        print(f"[notify_telegram] Skipped after error: {exc}")


if __name__ == "__main__":
    main()
