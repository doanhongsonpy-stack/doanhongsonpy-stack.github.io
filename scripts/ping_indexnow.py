"""Ping IndexNow API (Bing, Yahoo, Copilot, Yandex) with freshly published URLs."""

from __future__ import annotations

import json
from typing import Any, Dict, List

import requests

from config import ARTICLES_JSON, SITE_URL

INDEXNOW_KEY = "c85a321e2a384f7b9a6d0e1c4b2f8d9a"
HOST = "cozyhomedispatch.com"
KEY_LOCATION = f"https://{HOST}/{INDEXNOW_KEY}.txt"
ENDPOINT = "https://api.indexnow.org/indexnow"

STATIC_TOPIC_PATHS = (
    "/",
    "/pet-alerts.html",
    "/dogs.html",
    "/cats.html",
    "/home-cleaning.html",
    "/kitchen.html",
    "/wildlife.html",
    "/eco-living.html",
    "/lifestyle.html",
    "/readiness.html",
    "/world-news.html",
)


def main() -> None:
    try:
        urls: List[str] = [f"{SITE_URL}{p}" for p in STATIC_TOPIC_PATHS]
        if ARTICLES_JSON.exists():
            articles: List[Dict[str, Any]] = json.loads(
                ARTICLES_JSON.read_text(encoding="utf-8")
            )
            published = [a for a in articles if a.get("status") == "published"]
            published.sort(key=lambda x: str(x.get("published_at", "")), reverse=True)
            for art in published[:15]:
                slug = str(art.get("slug", "")).strip()
                hash6 = str(art.get("hash6", "")).strip()
                if slug and hash6:
                    art_url = f"{SITE_URL}/articles/{slug}-{hash6}.html"
                    if art_url not in urls:
                        urls.append(art_url)

        payload = {
            "host": HOST,
            "key": INDEXNOW_KEY,
            "keyLocation": KEY_LOCATION,
            "urlList": urls,
        }
        resp = requests.post(
            ENDPOINT,
            json=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=15,
        )
        print(f"[ping_indexnow] Submitted {len(urls)} URLs -> HTTP {resp.status_code}")
    except Exception as exc:
        print(f"[ping_indexnow] Skipped after error: {exc}")


if __name__ == "__main__":
    main()
