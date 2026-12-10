"""Fetch 7 trusted US Pet & Home RSS/Atom feeds, filter short stubs, tag pet/home, persist to data/articles.json."""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any, Dict, List

import requests
from bs4 import BeautifulSoup

from config import ARTICLES_JSON

US_RSS_FEEDS: List[Dict[str, str]] = [
    {
        "name": "FDA Animal & Veterinary Recalls",
        "url": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/animal-veterinary-recalls/rss.xml",
        "default_category": "pet",
    },
    {
        "name": "ASPCA News & Pet Safety",
        "url": "https://www.aspca.org/rss.xml",
        "default_category": "pet",
    },
    {
        "name": "AVMA Veterinary News",
        "url": "https://www.avma.org/news/rss.xml",
        "default_category": "pet",
    },
    {
        "name": "PetMD Health & Nutrition",
        "url": "https://www.petmd.com/rss.xml",
        "default_category": "pet",
    },
    {
        "name": "Clean Mama Home & Cleaning",
        "url": "https://cleanmama.com/feed/",
        "default_category": "home",
    },
    {
        "name": "The Kitchn Home & Kitchen Care",
        "url": "https://www.thekitchn.com/main.rss",
        "default_category": "home",
    },
    {
        "name": "Apartment Therapy Living & Organization",
        "url": "https://www.apartmenttherapy.com/main.rss",
        "default_category": "home",
    },
]

PET_KEYWORDS = {
    "dog", "dogs", "puppy", "puppies", "canine", "cat", "cats", "kitten",
    "feline", "pet", "pets", "vet", "veterinary", "kibble", "litter", "leash",
    "fda", "recall", "treat", "treats", "flea", "tick", "grooming",
}


def _clean_text(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(unescape(raw), "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _is_stub_title(title: str) -> bool:
    cleaned = title.strip()
    if len(cleaned) < 28 or len(cleaned.split()) < 5:
        return True
    lower = cleaned.lower()
    if lower.startswith(("watch:", "video:", "quiz:", "poll:")):
        return True
    return False


def _classify_category(title: str, summary: str, default_cat: str) -> str:
    tokens = set(re.findall(r"[a-z]+", f"{title} {summary}".lower()))
    if tokens & PET_KEYWORDS:
        return "pet"
    return default_cat if default_cat in ("pet", "home") else "home"


def _parse_pub_date(raw_date: str) -> str:
    if not raw_date:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:72].strip("-") or "dispatch-story"


def _load_articles() -> List[Dict[str, Any]]:
    if not ARTICLES_JSON.exists():
        return []
    try:
        return json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    except Exception:
        return []


def _parse_feed_items(xml_bytes: bytes, feed_meta: Dict[str, str]) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_bytes)
    items: List[Dict[str, Any]] = []

    # RSS 2.0 <item>
    for item in root.findall(".//item"):
        title = _clean_text(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        desc = _clean_text(item.findtext("description") or "")
        pub_raw = item.findtext("pubDate") or ""
        if not title or not link or _is_stub_title(title):
            continue
        items.append(
            {
                "title": title,
                "link": link,
                "summary": desc[:600],
                "published_at": _parse_pub_date(pub_raw),
                "source_name": feed_meta["name"],
                "category": _classify_category(title, desc, feed_meta["default_category"]),
            }
        )

    # Atom <entry>
    atom_ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall(".//atom:entry", atom_ns):
        title = _clean_text(entry.findtext("atom:title", default="", namespaces=atom_ns))
        link_el = entry.find("atom:link", atom_ns)
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        summary = _clean_text(
            entry.findtext("atom:summary", default="", namespaces=atom_ns)
            or entry.findtext("atom:content", default="", namespaces=atom_ns)
        )
        pub_raw = (
            entry.findtext("atom:updated", default="", namespaces=atom_ns)
            or entry.findtext("atom:published", default="", namespaces=atom_ns)
        )
        if not title or not link or _is_stub_title(title):
            continue
        items.append(
            {
                "title": title,
                "link": link,
                "summary": summary[:600],
                "published_at": _parse_pub_date(pub_raw),
                "source_name": feed_meta["name"],
                "category": _classify_category(title, summary, feed_meta["default_category"]),
            }
        )

    return items


def run_fetch(max_per_feed: int = 5) -> int:
    articles = _load_articles()
    known_urls = {a.get("source_url") for a in articles if a.get("source_url")}
    known_titles = {a.get("raw_title", a.get("title", "")).lower() for a in articles}
    added = 0

    for feed in US_RSS_FEEDS:
        try:
            resp = requests.get(
                feed["url"],
                headers={"User-Agent": "CozyHomeDispatchBot/1.0 (+https://cozyhomedispatch.com)"},
                timeout=15,
            )
            resp.raise_for_status()
            parsed = _parse_feed_items(resp.content, feed)[:max_per_feed]
            for entry in parsed:
                if entry["link"] in known_urls or entry["title"].lower() in known_titles:
                    continue
                item_hash = hashlib.sha256(entry["link"].encode("utf-8")).hexdigest()[:8]
                articles.append(
                    {
                        "id": f"rss-{item_hash}",
                        "raw_title": entry["title"],
                        "title": entry["title"],
                        "slug": _slugify(entry["title"]),
                        "category": entry["category"],
                        "status": "queued",
                        "is_evergreen": False,
                        "raw_summary": entry["summary"],
                        "excerpt": entry["summary"][:220],
                        "body_html": "",
                        "source_name": entry["source_name"],
                        "source_url": entry["link"],
                        "published_at": entry["published_at"],
                        "image_local": "",
                        "image_alt": entry["title"],
                        "media_credit_html": "",
                    }
                )
                known_urls.add(entry["link"])
                known_titles.add(entry["title"].lower())
                added += 1
        except Exception as exc:
            print(f"[fetch_feeds] Skipping {feed['name']}: {exc}")

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[fetch_feeds] Added {added} new queued articles. Total stored: {len(articles)}")
    return added


if __name__ == "__main__":
    run_fetch()
