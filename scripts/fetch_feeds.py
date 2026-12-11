"""Fetch 35 verified US Pet, Recall, Home, Eco & Wildlife RSS/Atom feeds via feedparser,
deduplicate news events across sources, classify core/extended tiers, and persist to data/articles.json."""

from __future__ import annotations

import concurrent.futures
import difflib
import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any, Dict, List, Optional, Set, Tuple

import feedparser
import requests
from bs4 import BeautifulSoup

from config import ARTICLES_JSON, DRAFT_ARTICLES_JSON

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
BOT_UA = "CozyHomeDispatchBot/1.0 (+https://cozyhomedispatch.com)"

# All 35 URLs below are verified HTTP 200 + parseable entries via feedparser across 8 groups.
US_RSS_FEEDS: List[Dict[str, str]] = [
    # --- GROUP 1: US Govt Recalls & Safety (tier=core) ---
    {
        "name": "FDA Recalls & Safety Alerts",
        "url": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/recalls/rss.xml",
        "default_category": "pet",
        "sub_category": "pet-alerts",
        "tier": "core",
        "group": "1-govt",
    },
    {
        "name": "FDA Food Safety Recalls",
        "url": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/food-safety-recalls/rss.xml",
        "default_category": "home",
        "sub_category": "kitchen",
        "tier": "core",
        "group": "1-govt",
    },
    {
        "name": "CPSC Consumer Product Recalls",
        "url": "https://www.cpsc.gov/Newsroom/CPSC-RSS-Feed/Recalls-RSS",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "1-govt",
    },
    {
        "name": "Google News: USDA & FDA Recalls",
        "url": "https://news.google.com/rss/search?q=(%22USDA+recall%22+OR+%22FSIS+recall%22+OR+%22FDA+recall%22+OR+%22CPSC+recall%22)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "pet-alerts",
        "tier": "core",
        "group": "1-govt",
    },
    # --- GROUP 2: Dogs (tier=core) ---
    {
        "name": "Dogster",
        "url": "https://www.dogster.com/feed/",
        "default_category": "pet",
        "sub_category": "dogs",
        "tier": "core",
        "group": "2-dogs",
    },
    {
        "name": "ASPCA News & Pet Safety",
        "url": "https://www.aspca.org/rss.xml",
        "default_category": "pet",
        "sub_category": "pet-alerts",
        "tier": "core",
        "group": "2-dogs",
    },
    {
        "name": "Whole Dog Journal",
        "url": "https://www.whole-dog-journal.com/feed/",
        "default_category": "pet",
        "sub_category": "dogs",
        "tier": "core",
        "group": "2-dogs",
    },
    {
        "name": "DogTime",
        "url": "https://dogtime.com/feed",
        "default_category": "pet",
        "sub_category": "dogs",
        "tier": "core",
        "group": "2-dogs",
    },
    {
        "name": "iHeartDogs",
        "url": "https://iheartdogs.com/feed/",
        "default_category": "pet",
        "sub_category": "dogs",
        "tier": "core",
        "group": "2-dogs",
    },
    # --- GROUP 3: Cats (tier=core) ---
    {
        "name": "Catster",
        "url": "https://www.catster.com/feed/",
        "default_category": "pet",
        "sub_category": "cats",
        "tier": "core",
        "group": "3-cats",
    },
    {
        "name": "CatTime",
        "url": "https://cattime.com/feed",
        "default_category": "pet",
        "sub_category": "cats",
        "tier": "core",
        "group": "3-cats",
    },
    {
        "name": "Modern Cat",
        "url": "https://moderncat.com/feed/",
        "default_category": "pet",
        "sub_category": "cats",
        "tier": "core",
        "group": "3-cats",
    },
    {
        "name": "Hauspanther",
        "url": "https://www.hauspanther.com/feed/",
        "default_category": "pet",
        "sub_category": "cats",
        "tier": "core",
        "group": "3-cats",
    },
    # --- GROUP 4: Home, Cleaning & Kitchen (tier=core) ---
    {
        "name": "Apartment Therapy",
        "url": "https://www.apartmenttherapy.com/main.rss",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "4-home",
    },
    {
        "name": "The Kitchn",
        "url": "https://www.thekitchn.com/main.rss",
        "default_category": "home",
        "sub_category": "kitchen",
        "tier": "core",
        "group": "4-home",
    },
    {
        "name": "Clean Mama",
        "url": "https://cleanmama.com/feed/",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "4-home",
        "ua_mode": "bot",
    },
    {
        "name": "Bob Vila",
        "url": "https://www.bobvila.com/feed/",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "4-home",
    },
    {
        "name": "Lifehacker",
        "url": "https://lifehacker.com/rss",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "4-home",
    },
    {
        "name": "A Bowl Full of Lemons",
        "url": "https://www.abowlfulloflemons.net/feed",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "4-home",
    },
    # --- GROUP 5: Google News US Core (tier=core) ---
    {
        "name": "Google News: Pet Food Recalls",
        "url": "https://news.google.com/rss/search?q=(%22pet+food+recall%22+OR+%22dog+food+recall%22+OR+%22cat+food+recall%22+OR+%22dog+treat+recall%22)+when:14d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "pet",
        "sub_category": "pet-alerts",
        "tier": "core",
        "group": "5-gnews-core",
    },
    {
        "name": "Google News: Pet Health & Vet Alerts",
        "url": "https://news.google.com/rss/search?q=(%22dog+health%22+OR+%22cat+health%22+OR+%22veterinarian+warns%22)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "pet",
        "sub_category": "pet-alerts",
        "tier": "core",
        "group": "5-gnews-core",
    },
    {
        "name": "Google News: Home & Appliance Recalls/Hacks",
        "url": "https://news.google.com/rss/search?q=(%22appliance+recall%22+OR+%22cleaning+hack%22+OR+%22kitchen+hack%22)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "kitchen",
        "tier": "core",
        "group": "5-gnews-core",
    },
    {
        "name": "Google News: Pet-Friendly Home",
        "url": "https://news.google.com/rss/search?q=(%22pet+hair+removal%22+OR+%22cat+litter%22+OR+%22pet+odor%22)+when:7d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "pet",
        "sub_category": "cats",
        "tier": "core",
        "group": "5-gnews-core",
    },
    {
        "name": "Google News: Home Organization & Laundry",
        "url": "https://news.google.com/rss/search?q=(%22home+organization%22+OR+%22laundry+hack%22+OR+%22kitchen+organization%22)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "home-cleaning",
        "tier": "core",
        "group": "5-gnews-core",
    },
    # --- GROUP 6: US Lifestyle & Consumer (tier=extended) ---
    {
        "name": "NPR Life Kit",
        "url": "https://feeds.npr.org/510338/podcast.xml",
        "default_category": "home",
        "sub_category": "lifestyle",
        "tier": "extended",
        "group": "6-lifestyle",
    },
    {
        "name": "NPR Consumer & Business",
        "url": "https://feeds.npr.org/1006/rss.xml",
        "default_category": "home",
        "sub_category": "lifestyle",
        "tier": "extended",
        "group": "6-lifestyle",
    },
    {
        "name": "Google News: US Lifestyle & Household Savings",
        "url": "https://news.google.com/rss/search?q=(%22cost+of+living%22+OR+%22save+on+electric+bill%22+OR+%22household+tips%22+OR+%22homeowners+us%22)+when:2d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "lifestyle",
        "tier": "extended",
        "group": "6-lifestyle",
    },
    # --- GROUP 7: Eco & Green Living (tier=extended) ---
    {
        "name": "Grist Climate & Living",
        "url": "https://grist.org/feed/",
        "default_category": "home",
        "sub_category": "eco",
        "tier": "extended",
        "group": "7-eco",
    },
    {
        "name": "Going Zero Waste",
        "url": "https://www.goingzerowaste.com/feed/",
        "default_category": "home",
        "sub_category": "eco",
        "tier": "extended",
        "group": "7-eco",
    },
    {
        "name": "Good News Network Earth",
        "url": "https://www.goodnewsnetwork.org/category/news/earth/feed/",
        "default_category": "home",
        "sub_category": "eco",
        "tier": "extended",
        "group": "7-eco",
    },
    {
        "name": "Google News: Eco-Friendly Home & Non-Toxic",
        "url": "https://news.google.com/rss/search?q=(%22eco-friendly+home%22+OR+%22zero+waste+kitchen%22+OR+%22sustainable+living%22+OR+%22non-toxic+cleaning%22)+when:3d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "eco",
        "tier": "extended",
        "group": "7-eco",
    },
    # --- GROUP 8: Wildlife, Rescue & Animal Welfare (tier=extended) ---
    {
        "name": "Mongabay Conservation News",
        "url": "https://news.mongabay.com/feed/",
        "default_category": "pet",
        "sub_category": "wildlife",
        "tier": "extended",
        "group": "8-wildlife",
    },
    {
        "name": "National Wildlife Federation",
        "url": "https://blog.nwf.org/feed/",
        "default_category": "pet",
        "sub_category": "wildlife",
        "tier": "extended",
        "group": "8-wildlife",
    },
    {
        "name": "Defenders of Wildlife",
        "url": "https://defenders.org/rss.xml",
        "default_category": "pet",
        "sub_category": "wildlife",
        "tier": "extended",
        "group": "8-wildlife",
    },
    {
        "name": "Google News: Animal Rescue & Wildlife",
        "url": "https://news.google.com/rss/search?q=(%22animal+rescue%22+OR+%22wildlife+conservation%22+OR+%22animal+shelter+us%22+OR+%22endangered+species%22)+when:2d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "pet",
        "sub_category": "wildlife",
        "tier": "extended",
        "group": "8-wildlife",
    },
    # --- GROUP 9: World & Breaking News (mwnwire.live style) ---
    {
        "name": "BBC World News",
        "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    {
        "name": "BBC Top Stories",
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    {
        "name": "NPR World News",
        "url": "https://feeds.npr.org/1004/rss.xml",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    {
        "name": "NPR National US News",
        "url": "https://feeds.npr.org/1003/rss.xml",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    {
        "name": "Al Jazeera World",
        "url": "https://www.aljazeera.com/xml/rss/all.xml",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    {
        "name": "ABC News International",
        "url": "https://abcnews.go.com/abcnews/internationalheadlines",
        "default_category": "world",
        "sub_category": "world-news",
        "tier": "core",
        "group": "9-world",
    },
    # --- GROUP 10: U.S. Home Readiness & Storm Prep (tier=core) ---
    {
        "name": "Google News: U.S. Home Storm & Power Outage Prep",
        "url": "https://news.google.com/rss/search?q=(%22power+outage+prep%22+OR+%22freeze+pipes%22+OR+%22emergency+kit+home%22+OR+%22pet+evacuation+plan%22)+when:7d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "home",
        "sub_category": "readiness",
        "tier": "core",
        "group": "10-readiness",
    },
    {
        "name": "FEMA News & Emergency Alerts",
        "url": "https://www.fema.gov/about/news-multimedia/press-releases/rss.xml",
        "default_category": "home",
        "sub_category": "readiness",
        "tier": "core",
        "group": "10-readiness",
    },
]

PET_KEYWORDS = {
    "dog", "dogs", "puppy", "puppies", "canine", "cat", "cats", "kitten",
    "feline", "pet", "pets", "vet", "veterinary", "kibble", "litter", "leash",
    "treat", "treats", "flea", "tick", "grooming", "wildlife", "animal",
    "animals", "shelter", "rescue", "species",
}

KITCHEN_KEYWORDS = {
    "kitchen", "food", "pantry", "fridge", "refrigerator", "oven", "stove",
    "dishwasher", "cookware", "recipe", "coffee", "blender", "air", "fryer",
    "meat", "beef", "poultry", "chicken", "eggs", "produce", "usda", "fsis",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "for",
    "from", "has", "have", "how", "in", "into", "is", "it", "its", "more",
    "new", "not", "of", "on", "or", "out", "over", "should", "that", "the",
    "their", "this", "to", "up", "us", "was", "what", "when", "why", "will",
    "with", "you", "your", "after", "about", "all", "over", "says", "said",
}


def _clean_text(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(unescape(raw), "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _strip_source_suffix(title: str) -> str:
    """Strip Google News trailing ' - Publisher' suffix for accurate event dedup."""
    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        if len(head) >= 24 and len(tail.split()) <= 6:
            return head.strip()
    return title.strip()


def _normalize_title_signature(title: str) -> Tuple[str, Set[str]]:
    base = _strip_source_suffix(title).lower()
    norm_str = re.sub(r"[^a-z0-9\s]", " ", base)
    norm_str = re.sub(r"\s+", " ", norm_str).strip()
    tokens = {
        w for w in norm_str.split()
        if len(w) >= 3 and w not in STOPWORDS
    }
    return norm_str, tokens


def _is_duplicate_event(
    cand_norm: str,
    cand_tokens: Set[str],
    existing_sigs: List[Tuple[str, Set[str]]],
) -> bool:
    for ex_norm, ex_tokens in existing_sigs:
        if not ex_norm:
            continue
        if cand_norm == ex_norm:
            return True
        if len(cand_tokens) >= 3 and len(ex_tokens) >= 3:
            union = cand_tokens | ex_tokens
            if union and (len(cand_tokens & ex_tokens) / len(union)) >= 0.55:
                return True
        if len(cand_norm) >= 20 and len(ex_norm) >= 20:
            if difflib.SequenceMatcher(None, cand_norm, ex_norm).ratio() >= 0.78:
                return True
    return False


OFF_NICHE_TERMS = (
    "rare earth", "mining", "geopolitic", "tariff", "election", "senate",
    "congress", "bodybuilding", "strength goal", "marathon", "crypto",
    "bitcoin", "stock market", "wall street", "red panda", "ivory trade",
    "deep sea", "arctic drilling", "tropical forest", "ancient oaks",
)


def _is_stub_title(title: str) -> bool:
    cleaned = title.strip()
    if len(cleaned) < 28 or len(cleaned.split()) < 5:
        return True
    lower = cleaned.lower()
    if lower.startswith(("watch:", "video:", "quiz:", "poll:", "sponsored:")):
        return True
    return False


def _is_off_niche_title(title: str) -> bool:
    lower = (title or "").lower()
    return any(term in lower for term in OFF_NICHE_TERMS)


def _classify_item(
    title: str, summary: str, feed_meta: Dict[str, str]
) -> Tuple[str, str]:
    """Return (category, sub_category) aligned with promos & site topic pages."""
    group = feed_meta.get("group", "")
    default_cat = feed_meta.get("default_category", "home")
    default_sub = feed_meta.get("sub_category", "home-cleaning")
    if group == "9-world":
        return "world", "world-news"
    tokens = set(re.findall(r"[a-z]+", f"{title} {summary}".lower()))

    if group == "1-govt":
        if tokens & (PET_KEYWORDS - {"wildlife", "animal", "animals"}):
            return "pet", "pet-alerts"
        if "recall" in tokens and ("pet" in tokens or "dog" in tokens or "cat" in tokens):
            return "pet", "pet-alerts"
        if tokens & KITCHEN_KEYWORDS:
            return "home", "kitchen"
        return "home", "home-cleaning"

    if feed_meta.get("tier") == "extended":
        return default_cat, default_sub

    # Core groups 2-5
    if group == "2-dogs":
        if "recall" in tokens or "fda" in tokens:
            return "pet", "pet-alerts"
        return "pet", "dogs"
    if group == "3-cats":
        if "recall" in tokens or "fda" in tokens:
            return "pet", "pet-alerts"
        return "pet", "cats"
    if group == "4-home":
        if tokens & PET_KEYWORDS and ("hair" in tokens or "litter" in tokens or "odor" in tokens):
            return "pet", "cats" if "litter" in tokens else "dogs"
        if tokens & KITCHEN_KEYWORDS:
            return "home", "kitchen"
        return "home", "home-cleaning"

    # Group 5 Google News core
    if default_cat == "pet" or (tokens & PET_KEYWORDS and "appliance" not in tokens):
        if "recall" in tokens or "fda" in tokens or "warns" in tokens or "vet" in tokens:
            return "pet", "pet-alerts"
        if "cat" in tokens or "cats" in tokens or "litter" in tokens:
            return "pet", "cats"
        return "pet", "dogs"
    if tokens & KITCHEN_KEYWORDS:
        return "home", "kitchen"
    return "home", "home-cleaning"


def _parse_pub_date(entry: Any) -> str:
    for key in ("published", "updated", "pubDate"):
        raw = getattr(entry, key, None) or entry.get(key)
        if not raw:
            continue
        try:
            dt = parsedate_to_datetime(str(raw))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            try:
                dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                continue
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if struct:
        try:
            dt = datetime(*struct[:6], tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:72].strip("-") or "dispatch-story"


def _load_json_list(path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _fetch_single_feed(
    feed_meta: Dict[str, str], max_per_feed: int
) -> Dict[str, Any]:
    url = feed_meta["url"]
    ua_list = (
        [BOT_UA]
        if feed_meta.get("ua_mode") == "bot"
        else [BROWSER_UA, BOT_UA]
    )
    last_err = ""
    resp: Optional[requests.Response] = None

    for ua in ua_list:
        try:
            r = requests.get(
                url,
                headers={
                    "User-Agent": ua,
                    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
                },
                timeout=12,
                allow_redirects=True,
            )
            if r.status_code == 200:
                resp = r
                break
            last_err = f"HTTP {r.status_code}"
        except Exception as exc:
            last_err = type(exc).__name__

    if resp is None or resp.status_code != 200:
        return {
            "feed": feed_meta,
            "ok": False,
            "status": last_err or "error",
            "items": [],
        }

    parsed = feedparser.parse(resp.content)
    entries = getattr(parsed, "entries", []) or []
    if not entries:
        return {
            "feed": feed_meta,
            "ok": False,
            "status": "HTTP 200 (0 entries)",
            "items": [],
        }

    items: List[Dict[str, Any]] = []
    for entry in entries[: max_per_feed * 3]:
        raw_title = _clean_text(entry.get("title", ""))
        title = _strip_source_suffix(raw_title) if "news.google.com" in url else raw_title
        link = (entry.get("link") or "").strip()
        raw_desc = (
            entry.get("summary")
            or entry.get("description")
            or (entry.get("content", [{}])[0].get("value", "") if entry.get("content") else "")
        )
        desc = _clean_text(raw_desc)
        is_world_feed = feed_meta.get("group") == "9-world"
        if not title or not link or _is_stub_title(title) or (not is_world_feed and _is_off_niche_title(title)):
            continue
        cat, sub_cat = _classify_item(title, desc, feed_meta)
        items.append(
            {
                "title": title,
                "link": link,
                "summary": desc[:600],
                "published_at": _parse_pub_date(entry),
                "source_name": feed_meta["name"],
                "category": cat,
                "sub_category": sub_cat,
                "tier": feed_meta["tier"],
                "group": feed_meta["group"],
            }
        )
        if len(items) >= max_per_feed:
            break

    return {
        "feed": feed_meta,
        "ok": len(entries) > 0,
        "status": f"HTTP 200 ({len(entries)} raw)",
        "items": items,
    }


def run_fetch(max_per_feed: int = 3) -> int:
    articles = _load_json_list(ARTICLES_JSON)
    drafts = _load_json_list(DRAFT_ARTICLES_JSON)

    known_urls: Set[str] = {
        a.get("source_url")
        for a in (articles + drafts)
        if a.get("source_url")
    }
    existing_sigs: List[Tuple[str, Set[str]]] = []
    for a in articles + drafts:
        for t in (a.get("raw_title", ""), a.get("title", "")):
            if t:
                existing_sigs.append(_normalize_title_signature(t))

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(lambda f: _fetch_single_feed(f, max_per_feed), US_RSS_FEEDS)
        )

    live_feeds = 0
    dedup_skipped = 0
    added = 0
    group_stats: Dict[str, Tuple[int, int]] = {}

    for res in results:
        feed = res["feed"]
        grp = feed["group"]
        ok_cnt, tot_cnt = group_stats.get(grp, (0, 0))
        tot_cnt += 1
        if res["ok"]:
            live_feeds += 1
            ok_cnt += 1
        else:
            print(f"[fetch_feeds] WARN {feed['name']} ({grp}): {res['status']}")
        group_stats[grp] = (ok_cnt, tot_cnt)

        for entry in res["items"]:
            if entry["link"] in known_urls:
                dedup_skipped += 1
                continue
            cand_norm, cand_tokens = _normalize_title_signature(entry["title"])
            if _is_duplicate_event(cand_norm, cand_tokens, existing_sigs):
                dedup_skipped += 1
                continue

            item_hash = hashlib.sha256(entry["link"].encode("utf-8")).hexdigest()[:8]
            articles.append(
                {
                    "id": f"rss-{item_hash}",
                    "raw_title": entry["title"],
                    "title": entry["title"],
                    "slug": _slugify(entry["title"]),
                    "category": entry["category"],
                    "sub_category": entry["sub_category"],
                    "tier": entry["tier"],
                    "group": entry["group"],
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
            existing_sigs.append((cand_norm, cand_tokens))
            added += 1

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    grp_summary = ", ".join(
        f"{g}: {group_stats[g][0]}/{group_stats[g][1]}"
        for g in sorted(group_stats)
    )
    print(f"[fetch_feeds] Live HTTP 200 RSS feeds: {live_feeds}/{len(US_RSS_FEEDS)} ({grp_summary})")
    print(
        f"[fetch_feeds] Added {added} new queued articles "
        f"(dedup_skipped={dedup_skipped}). Total stored: {len(articles)}"
    )
    return added


if __name__ == "__main__":
    run_fetch()
