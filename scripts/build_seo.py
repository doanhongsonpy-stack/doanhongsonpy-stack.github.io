"""Build static HTML pages (The Spruce + Apartment Therapy + Wirecutter style), XML sitemaps, RSS 2.0 feed.xml, and data/news.json."""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Any, Dict, List, Tuple
from urllib.parse import quote_plus
from xml.sax.saxutils import escape as xml_escape

from config import (
    ARTICLES_DIR,
    ARTICLES_JSON,
    BASE_DIR,
    BRAND_NAME,
    CONTACT_EMAIL,
    GA4_MEASUREMENT_ID,
    GOATCOUNTER_SITE,
    NEWS_JSON,
    SITE_URL,
)

GOOGLE_FONTS_HTML = """  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Merriweather:wght@700;900&display=swap" rel="stylesheet">"""

PWA_HEAD_HTML = """  <link rel="manifest" href="/manifest.json">
  <meta name="theme-color" content="#1E2A38">
  <link rel="apple-touch-icon" href="/assets/images/icon-192.png">"""

CORE_HERO_SUBCATS = {"pet-alerts", "dogs", "cats", "home-cleaning", "kitchen"}

TOPIC_PAGES: List[Dict[str, str]] = [
    {
        "slug": "home-cleaning",
        "path": "/home-cleaning.html",
        "label": "Home & Cleaning",
        "category": "home",
        "title": "Home & Cleaning Guides",
        "subtitle": "Pet-safe surface care, fur-removal shortcuts, and realistic 15-minute household resets.",
    },
    {
        "slug": "kitchen",
        "path": "/kitchen.html",
        "label": "Kitchen",
        "category": "home",
        "title": "Kitchen & Pantry Living",
        "subtitle": "Smart appliance care, counter safety, and fridge resets that cut weekly grocery waste.",
    },
    {
        "slug": "dogs",
        "path": "/dogs.html",
        "label": "Dogs",
        "category": "pet",
        "title": "Dogs: Care, Paws & Gear",
        "subtitle": "Practical canine wellness, entryway paw-wash routines, and everyday safety habits.",
    },
    {
        "slug": "cats",
        "path": "/cats.html",
        "label": "Cats",
        "category": "pet",
        "title": "Cats: Behavior & Indoor Living",
        "subtitle": "Hydration fixes, multi-cat harmony, litter maintenance, and enrichment checklists.",
    },
    {
        "slug": "pet-alerts",
        "path": "/pet-alerts.html",
        "label": "Pet Alerts",
        "category": "pet",
        "title": "Pet Safety & Recall Alerts",
        "subtitle": "FDA recall lot-code verification, toxin warnings, and veterinary preparedness.",
    },
    {
        "slug": "world-news",
        "path": "/world-news.html",
        "label": "World News",
        "category": "world",
        "title": "World & Breaking News Briefings",
        "subtitle": "Verified U.S. and global breaking developments from BBC, NPR, ABC, and international wire desks.",
    },
]

TOPIC_MAP = {t["slug"]: t for t in TOPIC_PAGES}

EXTENDED_SUB_MAP: Dict[str, Dict[str, str]] = {
    "wildlife": {
        "slug": "wildlife",
        "path": "/pet-alerts.html",
        "label": "Wildlife & Rescue",
        "category": "pet",
    },
    "eco": {
        "slug": "eco",
        "path": "/home-cleaning.html",
        "label": "Eco & Green Living",
        "category": "home",
    },
    "lifestyle": {
        "slug": "lifestyle",
        "path": "/home-cleaning.html",
        "label": "Home & Lifestyle",
        "category": "home",
    },
}


def _topic_meta_for(sub_cat: str) -> Dict[str, str]:
    if sub_cat in TOPIC_MAP:
        return TOPIC_MAP[sub_cat]
    if sub_cat in EXTENDED_SUB_MAP:
        return EXTENDED_SUB_MAP[sub_cat]
    return TOPIC_PAGES[0]


VETERINARY_DISCLAIMER_TEXT = (
    "This content is for informational purposes only and is not a substitute for "
    "professional veterinary advice."
)


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:72].strip("-") or "story"


def _stable_hash6(article: Dict[str, Any]) -> str:
    seed = f"{article.get('id', '')}|{article.get('slug', '')}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6]


def _parse_dt(iso_str: str) -> datetime:
    try:
        dt = datetime.fromisoformat((iso_str or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def _reading_time_minutes(body_html: str) -> int:
    plain = re.sub(r"<[^>]+>", " ", body_html or "")
    words = len(re.findall(r"\b\w+\b", plain))
    return max(1, round(words / 220))


def _infer_sub_category(art: Dict[str, Any]) -> str:
    explicit = (art.get("sub_category") or "").strip().lower()
    if explicit in TOPIC_MAP or explicit in EXTENDED_SUB_MAP:
        return explicit

    text = f"{art.get('title', '')} {art.get('excerpt', '')}".lower()
    cat = art.get("category", "pet")
    if cat == "world":
        return "world-news"
    if cat == "pet":
        if any(k in text for k in ("recall", "fda", "toxin", "poison", "alert", "warning")):
            return "pet-alerts"
        if any(k in text for k in ("wildlife", "conservation", "endangered", "horse", "carriage", "animal welfare", "shelter", "aspca")):
            return "wildlife"
        if any(k in text for k in ("cat", "cats", "kitten", "feline", "litter")):
            return "cats"
        if any(k in text for k in ("dog", "dogs", "puppy", "puppies", "canine", "paw", "paws", "leash", "crate", "mudroom")):
            return "dogs"
        return "pet-alerts"
    if any(k in text for k in ("zero waste", "sustainable", "eco-friendly", "non-toxic", "green living")):
        return "eco"
    if any(k in text for k in ("electric bill", "cost of living", "household budget", "homeowners")):
        return "lifestyle"
    if any(k in text for k in ("kitchen", "fridge", "pantry", "counter", "dishwasher", "oven", "sink")):
        return "kitchen"
    return "home-cleaning"


def _extract_takeaways(art: Dict[str, Any]) -> List[str]:
    explicit = art.get("takeaways")
    if isinstance(explicit, list) and explicit:
        return [str(x).strip() for x in explicit[:4] if str(x).strip()]

    body = art.get("body_html") or ""
    li_matches = re.findall(r"<li[^>]*>(.*?)</li>", body, flags=re.I | re.S)
    cleaned: List[str] = []
    for raw in li_matches[:4]:
        plain = re.sub(r"<[^>]+>", "", raw)
        plain = re.sub(r"\s+", " ", html.unescape(plain)).strip()
        if plain:
            cleaned.append(plain)
    if cleaned:
        return cleaned

    excerpt = (art.get("excerpt") or "").strip()
    return [excerpt] if excerpt else ["Review the step-by-step checklist below before starting."]


def _inject_mid_article_promo(body_html: str) -> str:
    """Place NYT Wirecutter mobile inline card naturally mid-article."""
    slot = '\n<div id="promo-inline-mobile" class="promo-inline-mobile"></div>\n'
    h2_positions = [m.start() for m in re.finditer(r"<h2\b", body_html, flags=re.I)]
    if len(h2_positions) >= 2:
        pos = h2_positions[1]
        return body_html[:pos] + slot + body_html[pos:]

    p_ends = [m.end() for m in re.finditer(r"</p>", body_html, flags=re.I)]
    if len(p_ends) >= 2:
        pos = p_ends[1]
        return body_html[:pos] + slot + body_html[pos:]

    return body_html + slot


def _analytics_meta() -> str:
    lines = []
    if GA4_MEASUREMENT_ID:
        lines.append(f'  <meta name="ga4-id" content="{html.escape(GA4_MEASUREMENT_ID)}">')
    if GOATCOUNTER_SITE:
        lines.append(
            f'  <meta name="goatcounter-site" content="{html.escape(GOATCOUNTER_SITE)}">'
        )
    return "\n".join(lines)


def _header_html(active: str = "latest") -> str:
    nav_links = [
        ("latest", "/", "Latest"),
        ("home-cleaning", "/home-cleaning.html", "Home &amp; Cleaning"),
        ("kitchen", "/kitchen.html", "Kitchen"),
        ("dogs", "/dogs.html", "Dogs"),
        ("cats", "/cats.html", "Cats"),
        ("pet-alerts", "/pet-alerts.html", "Pet Alerts"),
        ("world-news", "/world-news.html", "World News"),
        ("tools", "/tools.html", "Tools"),
        ("about", "/about.html", "About"),
    ]
    nav_html = "\n      ".join(
        f'<a href="{href}"{" aria-current=\"page\"" if active == key else ""}>{label}</a>'
        for key, href, label in nav_links
    )
    return f"""<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="site-header">
  <div class="container header-inner">
    <div class="brand-row">
      <a class="brand" href="/">{html.escape(BRAND_NAME)}</a>
      <span class="brand-tag">U.S. Pets &amp; Home Journal</span>
    </div>
    <nav class="main-nav" aria-label="Primary Navigation">
      {nav_html}
    </nav>
  </div>
</header>"""


def _alert_ticker_html(published: List[Dict[str, Any]]) -> str:
    alerts = [
        a for a in published
        if (a.get("sub_category") == "pet-alerts" or a.get("tier") == "core")
    ]
    alerts.sort(
        key=lambda a: (0 if a.get("sub_category") == "pet-alerts" else 1, a.get("published_at", "")),
        reverse=False,
    )
    # Keep newest pet-alerts first, then newest core
    pet_alerts = [a for a in published if a.get("sub_category") == "pet-alerts"][:2]
    world_briefs = [a for a in published if a.get("sub_category") == "world-news"][:1]
    other_core = [a for a in published if a.get("sub_category") in CORE_HERO_SUBCATS and a not in pet_alerts][:2]
    picked = (pet_alerts + world_briefs + other_core)[:4]
    if not picked:
        return ""

    links = [
        f'<a href="{html.escape(it["rel_url"])}">{html.escape(it["title"])}</a>'
        for it in picked
    ]
    chunk = ' <span class="ticker-sep">&bull;</span> '.join(links)
    return f"""<div class="alert-ticker" role="region" aria-label="Latest Safety Alerts">
  <div class="container alert-ticker-inner">
    <span class="ticker-label">Alerts &amp; Briefs</span>
    <div class="ticker-viewport">
      <div class="ticker-track">{chunk} <span class="ticker-sep">&bull;</span> {chunk}</div>
    </div>
  </div>
</div>"""


def _topic_strip_html(active_slug: str = "") -> str:
    pills = [
        f'<a class="topic-pill{" active" if not active_slug else ""}" href="/">All Dispatches</a>'
    ]
    for tp in TOPIC_PAGES:
        cls = "topic-pill active" if active_slug == tp["slug"] else "topic-pill"
        pills.append(
            f'<a class="{cls}" href="{tp["path"]}">{html.escape(tp["label"])}</a>'
        )
    pills.append(
        f'<a class="topic-pill{" active" if active_slug == "tools" else ""}" href="/tools.html">Interactive Tools</a>'
    )
    return f'<nav class="topic-strip" aria-label="Topic Channels">{"".join(pills)}</nav>'


def _newsletter_block(context: str = "default") -> str:
    if context == "pet":
        heading = "Get Weekly FDA Pet Recall Alerts &amp; Safety Checklists"
        sub = "Veterinary-informed toxin warnings, recall lot updates, and printable dog &amp; cat routines."
    elif context == "home":
        heading = "Get the Weekly 15-Minute Pet-Friendly Home Reset"
        sub = "Non-toxic surface care, fur-control shortcuts, and kitchen maintenance reminders."
    elif context == "world":
        heading = "Get the Daily U.S. &amp; World Morning Briefing"
        sub = "Breaking international developments, U.S. policy updates, and daily household dispatches."
    elif context == "tools":
        heading = "Get New Safety Checkers &amp; Seasonal Pet Alerts by Email"
        sub = "Stay ahead of summer pavement heat waves, winter de-icers, and FDA recalls."
    else:
        heading = "Get Weekly Pet Safety &amp; Home Care Dispatches"
        sub = "FDA recall alerts, non-toxic home checklists, and seasonal routines—delivered every week."

    return f"""<section class="newsletter-box" aria-label="Newsletter signup">
  <h2>{heading}</h2>
  <p>{sub}</p>
  <form class="newsletter-form">
    <input type="email" name="email" placeholder="you@example.com" aria-label="Email address" required>
    <button type="submit">Subscribe Free</button>
  </form>
  <div class="newsletter-status" role="status" aria-live="polite"></div>
</section>"""


def _share_bar_html(title: str, canonical_url: str, img_url: str, extra_cls: str = "") -> str:
    enc_url = quote_plus(canonical_url)
    enc_title = quote_plus(title)
    enc_img = quote_plus(img_url)
    bsky_text = quote_plus(f"{title} {canonical_url}")
    return f"""<div class="share-bar {extra_cls}" aria-label="Share this guide">
  <span class="share-label">Share:</span>
  <a class="share-btn" data-share-network="facebook" href="https://www.facebook.com/sharer/sharer.php?u={enc_url}" target="_blank" rel="noopener noreferrer">Facebook</a>
  <a class="share-btn" data-share-network="bluesky" href="https://bsky.app/intent/compose?text={bsky_text}" target="_blank" rel="noopener noreferrer">Bluesky</a>
  <a class="share-btn" data-share-network="pinterest" href="https://pinterest.com/pin/create/button/?url={enc_url}&media={enc_img}&description={enc_title}" target="_blank" rel="noopener noreferrer">Pinterest</a>
  <button type="button" class="share-btn share-copy-btn" data-copy-url="{html.escape(canonical_url)}">Copy Link</button>
</div>"""


def _pick_related_articles(item: Dict[str, Any], all_published: List[Dict[str, Any]], limit: int = 4) -> List[Dict[str, Any]]:
    cur_id = item.get("id")
    cur_sub = item.get("sub_category") or _infer_sub_category(item)
    cur_cat = item.get("category", "pet")

    same_sub = [
        a for a in all_published
        if a.get("id") != cur_id and (a.get("sub_category") or _infer_sub_category(a)) == cur_sub
    ]
    same_cat = [
        a for a in all_published
        if a.get("id") != cur_id and a not in same_sub and a.get("category") == cur_cat
    ]
    others = [
        a for a in all_published
        if a.get("id") != cur_id and a not in same_sub and a not in same_cat
    ]
    return (same_sub + same_cat + others)[:limit]


def _related_dispatches_html(item: Dict[str, Any], all_published: List[Dict[str, Any]]) -> str:
    rel = _pick_related_articles(item, all_published, limit=4)
    if not rel:
        return ""
    cards = []
    for r in rel:
        sub_cat = r.get("sub_category") or _infer_sub_category(r)
        topic_label = _topic_meta_for(sub_cat)["label"]
        cards.append(
            f"""<article class="related-card">
  <a href="{html.escape(r['rel_url'])}">
    <img src="{html.escape(r['image_local'])}" alt="{html.escape(r.get('image_alt', r['title']))}" width="1200" height="675" loading="lazy" decoding="async">
  </a>
  <div class="related-card-body">
    <span class="category-pill">{html.escape(topic_label)}</span>
    <h3 class="related-card-title"><a href="{html.escape(r['rel_url'])}">{html.escape(r['title'])}</a></h3>
  </div>
</article>"""
        )
    return f"""<section class="related-dispatches" aria-label="Related Dispatches">
  <h2 class="related-heading">Related Dispatches &amp; Checklists</h2>
  <div class="related-grid">{"".join(cards)}</div>
</section>"""


def _essential_tools_strip_html(published: List[Dict[str, Any]]) -> str:
    evergreens = [a for a in published if a.get("is_evergreen")][:3]
    if not evergreens:
        evergreens = [a for a in published if a.get("sub_category") in CORE_HERO_SUBCATS][:3]
    if not evergreens:
        return ""

    items_html = []
    for it in evergreens:
        sub_cat = it.get("sub_category") or _infer_sub_category(it)
        topic_label = _topic_meta_for(sub_cat)["label"]
        items_html.append(
            f"""<article class="essential-item">
  <span class="category-pill">{html.escape(topic_label)}</span>
  <h3><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h3>
  <div class="card-meta">{_reading_time_minutes(it.get('body_html', ''))} min read</div>
</article>"""
        )

    return f"""<section class="essential-strip" aria-label="Essential Checklists and Tools">
  <div class="essential-head">
    <h2>Essential Checklists &amp; Interactive Safety Tools</h2>
    <a class="btn-primary" href="/tools.html">Open Free Tools &rarr;</a>
  </div>
  <div class="essential-grid">{"".join(items_html)}</div>
  <div class="essential-tools-links">
    <a class="topic-pill" href="/tools.html#toxin-checker">Pet Toxin Checker</a>
    <a class="topic-pill" href="/tools.html#asphalt-calc">Hot Asphalt Paw-Burn Test</a>
    <a class="topic-pill" href="/tools.html#hepa-calc">HEPA Air Purifier CADR Calculator</a>
  </div>
</section>"""


def _footer_html() -> str:
    return f"""<footer class="site-footer">
  <div class="container footer-inner">
    <p>&copy; 2026 {html.escape(BRAND_NAME)}. Newsroom: <a href="mailto:{html.escape(CONTACT_EMAIL)}">{html.escape(CONTACT_EMAIL)}</a></p>
    <div class="footer-links">
      <a href="/tools.html">Tools</a>
      <a href="/about.html">About</a>
      <a href="/editorial-policy.html">Editorial Policy</a>
      <a href="/privacy.html">Privacy</a>
      <a href="/dmca.html">DMCA</a>
      <a href="/feed.xml">RSS Feed</a>
    </div>
  </div>
</footer>"""


def _render_article_page(item: Dict[str, Any], all_published: List[Dict[str, Any]]) -> str:
    title = item["title"]
    excerpt = item.get("excerpt", "")
    category = item.get("category", "pet")
    sub_cat = item.get("sub_category") or _infer_sub_category(item)
    topic_meta = _topic_meta_for(sub_cat)
    canonical_url = item["url"]
    img_url = f"{SITE_URL}{item['image_local']}"
    dt = _parse_dt(item.get("published_at", ""))
    pub_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    pub_human = dt.strftime("%B %d, %Y")
    read_mins = _reading_time_minutes(item.get("body_html", ""))
    persona = item.get("persona") or f"{BRAND_NAME} Editorial Team"
    source_name = item.get("source_name") or BRAND_NAME
    source_url = item.get("source_url") or f"{SITE_URL}/editorial-policy.html"

    takeaways = _extract_takeaways(item)
    takeaways_li = "".join(f"<li>{html.escape(t)}</li>" for t in takeaways)
    takeaways_html = f"""<section class="takeaways-box" aria-label="Quick Takeaways">
  <h2 class="takeaways-title">Quick Takeaways &amp; Checklist</h2>
  <ul class="takeaways-list">{takeaways_li}</ul>
</section>"""

    body_with_inline = _inject_mid_article_promo(item["body_html"])
    share_top = _share_bar_html(title, canonical_url, img_url)
    share_bottom = _share_bar_html(title, canonical_url, img_url, extra_cls="share-bar--bottom")
    related_html = _related_dispatches_html(item, all_published)

    raw_faqs = item.get("faqs") if isinstance(item.get("faqs"), list) else []
    faqs: List[Dict[str, str]] = []
    for entry in raw_faqs:
        if not isinstance(entry, dict):
            continue
        q = str(entry.get("question", "")).strip()
        a = str(entry.get("answer", "")).strip()
        if q and a:
            faqs.append({"question": q, "answer": a})
        if len(faqs) >= 4:
            break

    faq_ld_tag = ""
    faq_section_html = ""
    if faqs:
        faq_ld = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f["question"],
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f["answer"],
                        },
                    }
                    for f in faqs
                ],
            },
            ensure_ascii=False,
        )
        faq_ld_tag = f'\n  <script type="application/ld+json">{faq_ld}</script>'
        faq_items_html = "".join(
            f'<details class="faq-item"><summary>{html.escape(f["question"])}</summary>'
            f'<p>{html.escape(f["answer"])}</p></details>'
            for f in faqs
        )
        faq_section_html = f"""<section class="faq-box" aria-label="Frequently Asked Questions">
        <h2 class="faq-heading">Frequently Asked Questions</h2>
        {faq_items_html}
      </section>"""

    is_pet_article = category == "pet" or sub_cat in ("dogs", "cats", "pet-alerts", "wildlife")
    vet_disclaimer_html = ""
    if is_pet_article:
        vet_disclaimer_html = (
            '<aside class="vet-disclaimer" role="note" aria-label="Veterinary Disclaimer">'
            f"<strong>Veterinary Disclaimer:</strong> {html.escape(VETERINARY_DISCLAIMER_TEXT)}"
            "</aside>"
        )

    news_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": title,
            "description": excerpt,
            "image": [img_url],
            "datePublished": pub_iso,
            "dateModified": pub_iso,
            "mainEntityOfPage": {"@type": "WebPage", "@id": canonical_url},
            "author": {"@type": "Organization", "name": persona},
            "publisher": {
                "@type": "NewsMediaOrganization",
                "name": BRAND_NAME,
                "url": SITE_URL,
                "publishingPrinciples": f"{SITE_URL}/editorial-policy.html",
            },
        },
        ensure_ascii=False,
    )
    breadcrumb_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_URL}/"},
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": topic_meta["label"],
                    "item": f"{SITE_URL}{topic_meta['path']}",
                },
                {"@type": "ListItem", "position": 3, "name": title, "item": canonical_url},
            ],
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} | {html.escape(BRAND_NAME)}</title>
  <meta name="description" content="{html.escape(excerpt)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{html.escape(canonical_url)}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{html.escape(BRAND_NAME)}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(excerpt)}">
  <meta property="og:url" content="{html.escape(canonical_url)}">
  <meta property="og:image" content="{html.escape(img_url)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="675">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(title)}">
  <meta name="twitter:description" content="{html.escape(excerpt)}">
  <meta name="twitter:image" content="{html.escape(img_url)}">
  <link rel="alternate" type="application/rss+xml" title="{html.escape(BRAND_NAME)} RSS" href="/feed.xml">
{PWA_HEAD_HTML}
{GOOGLE_FONTS_HTML}
  <link rel="stylesheet" href="/assets/css/style.css">
{_analytics_meta()}
  <script type="application/ld+json">{news_ld}</script>
  <script type="application/ld+json">{breadcrumb_ld}</script>{faq_ld_tag}
</head>
<body data-category="{html.escape(category)}" data-sub-category="{html.escape(sub_cat)}">
  <div class="reading-progress" aria-hidden="true"><div id="reading-progress-bar"></div></div>
  {_header_html(sub_cat if sub_cat in TOPIC_MAP else ("pet-alerts" if sub_cat == "wildlife" else "home-cleaning"))}

  <main id="main-content" class="container article-layout">
    <article class="article-main">
      <nav class="breadcrumbs" aria-label="Breadcrumb">
        <a href="/">Home</a> &rsaquo; <a href="{topic_meta['path']}">{html.escape(topic_meta['label'])}</a>
      </nav>
      <span class="category-pill">{html.escape(topic_meta['label'])}</span>
      <h1>{html.escape(title)}</h1>
      <p class="article-deck">{html.escape(excerpt)}</p>
      <div class="article-byline">
        By <strong>{html.escape(persona)}</strong> &middot; Updated <time datetime="{pub_iso}">{pub_human}</time> &middot; {read_mins} min read
      </div>
      {share_top}

      <figure class="hero-figure">
        <img src="{html.escape(item['image_local'])}" alt="{html.escape(item.get('image_alt', title))}" width="1200" height="675" fetchpriority="high" decoding="async">
        <figcaption class="media-credit">{item.get('media_credit_html', '')}</figcaption>
      </figure>

      {takeaways_html}

      <div class="article-content">
        {body_with_inline}
      </div>

      {faq_section_html}

      {vet_disclaimer_html}

      <aside class="source-box" aria-label="Source citation">
        <strong>Original Source &amp; Reference:</strong>
        <a href="{html.escape(source_url)}" target="_blank" rel="nofollow noopener noreferrer">{html.escape(source_name)}</a>
      </aside>

      {share_bottom}

      {related_html}

      {_newsletter_block("world" if category == "world" else ("pet" if is_pet_article else "home"))}
    </article>

    <aside class="article-sidebar" aria-label="Wirecutter-style Editor Pick">
      <div id="promo-sidebar-pc" class="promo-sticky-pc"></div>
    </aside>
  </main>

  <div id="promo-sticky-mobile" class="promo-sticky-mobile"></div>

  {_footer_html()}
  <script src="/assets/js/promo.js" defer></script>
  <script src="/assets/js/article-ux.js" defer></script>
  <script src="/assets/js/newsletter.js" defer></script>
  <script src="/assets/js/analytics.js" defer></script>
  <script src="/assets/js/pwa.js" defer></script>
</body>
</html>
"""


def _render_card_html(it: Dict[str, Any]) -> str:
    sub_cat = it.get("sub_category") or _infer_sub_category(it)
    topic_label = _topic_meta_for(sub_cat)["label"]
    dt = _parse_dt(it.get("published_at", ""))
    read_mins = _reading_time_minutes(it.get("body_html", ""))
    return f"""<article class="article-card">
  <a href="{html.escape(it['rel_url'])}">
    <img src="{html.escape(it['image_local'])}" alt="{html.escape(it.get('image_alt', it['title']))}" width="1200" height="675" loading="lazy" decoding="async">
  </a>
  <div class="card-body">
    <span class="category-pill">{html.escape(topic_label)}</span>
    <h2 class="card-title"><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h2>
    <p class="card-excerpt">{html.escape(it.get('excerpt', ''))}</p>
    <div class="card-meta">{dt.strftime('%b %d, %Y')} &middot; {read_mins} min read &middot; {html.escape(it.get('persona', BRAND_NAME))}</div>
  </div>
</article>"""


def _pick_hero_article(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Hero Quality Gate: prioritize core U.S. Pet & Home dispatches over extended wildlife/lifestyle items."""
    for it in items:
        sub = it.get("sub_category") or _infer_sub_category(it)
        if sub in CORE_HERO_SUBCATS and it.get("tier", "core") != "extended":
            return it
    for it in items:
        sub = it.get("sub_category") or _infer_sub_category(it)
        if sub in CORE_HERO_SUBCATS:
            return it
    return items[0]


def _render_listing_page(
    items: List[Dict[str, Any]],
    page_title: str,
    heading: str,
    subtitle: str,
    canonical_path: str,
    active_nav: str,
    active_topic_slug: str = "",
    show_hero: bool = True,
    is_homepage: bool = False,
    ticker_items: List[Dict[str, Any]] | None = None,
) -> str:
    hero_html = ""
    grid_items = items
    if show_hero and items:
        lead = _pick_hero_article(items) if is_homepage else items[0]
        grid_items = [it for it in items if it is not lead] if len(items) > 1 else items
        lead_sub = lead.get("sub_category") or _infer_sub_category(lead)
        lead_topic = _topic_meta_for(lead_sub)["label"]
        lead_dt = _parse_dt(lead.get("published_at", ""))
        lead_mins = _reading_time_minutes(lead.get("body_html", ""))
        hero_html = f"""<article class="hero-feature">
  <a class="hero-media" href="{html.escape(lead['rel_url'])}">
    <img src="{html.escape(lead['image_local'])}" alt="{html.escape(lead.get('image_alt', lead['title']))}" width="1200" height="675" fetchpriority="high" decoding="async">
  </a>
  <div class="hero-body">
    <span class="hero-kicker">Featured &bull; {html.escape(lead_topic)}</span>
    <h1><a href="{html.escape(lead['rel_url'])}">{html.escape(lead['title'])}</a></h1>
    <p class="hero-excerpt">{html.escape(lead.get('excerpt', ''))}</p>
    <div class="hero-meta">{lead_dt.strftime('%B %d, %Y')} &middot; {lead_mins} min read &middot; {html.escape(lead.get('persona', BRAND_NAME))}</div>
    <a class="btn-primary" href="{html.escape(lead['rel_url'])}">Read Full Guide</a>
  </div>
</article>"""

    essential_html = _essential_tools_strip_html(items) if is_homepage else ""
    ticker_html = _alert_ticker_html(ticker_items if ticker_items is not None else items)

    cards = (
        "".join(_render_card_html(it) for it in grid_items)
        if grid_items
        else '<p class="section-sub">New guides for this topic are currently being prepared. Check back soon.</p>'
    )
    section_heading_tag = "h2" if (show_hero and items) else "h1"

    org_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "NewsMediaOrganization",
            "name": BRAND_NAME,
            "url": SITE_URL,
            "email": CONTACT_EMAIL,
            "publishingPrinciples": f"{SITE_URL}/editorial-policy.html",
        },
        ensure_ascii=False,
    )

    canonical_url = f"{SITE_URL}{canonical_path}"
    first_img = f"{SITE_URL}{items[0]['image_local']}" if items else f"{SITE_URL}/assets/images/default.jpg"
    body_cat = "home" if active_nav in ("home", "home-cleaning", "kitchen", "world-news") else "pet"
    nl_ctx = (
        "world"
        if active_nav == "world-news"
        else ("home" if body_cat == "home" else ("pet" if active_nav in ("dogs", "cats", "pet-alerts") else "default"))
    )

    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(page_title)}</title>
  <meta name="description" content="{html.escape(subtitle)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{html.escape(canonical_url)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{html.escape(BRAND_NAME)}">
  <meta property="og:title" content="{html.escape(page_title)}">
  <meta property="og:description" content="{html.escape(subtitle)}">
  <meta property="og:url" content="{html.escape(canonical_url)}">
  <meta property="og:image" content="{html.escape(first_img)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="675">
  <link rel="alternate" type="application/rss+xml" title="{html.escape(BRAND_NAME)} RSS" href="/feed.xml">
{PWA_HEAD_HTML}
{GOOGLE_FONTS_HTML}
  <link rel="stylesheet" href="/assets/css/style.css">
{_analytics_meta()}
  <script type="application/ld+json">{org_ld}</script>
</head>
<body data-category="{body_cat}">
  {_header_html(active_nav)}
  {ticker_html}

  <main id="main-content" class="container">
    {_topic_strip_html(active_topic_slug)}
    {hero_html}
    {essential_html}

    <div class="section-header">
      <{section_heading_tag}>{html.escape(heading)}</{section_heading_tag}>
    </div>
    <p class="section-sub">{html.escape(subtitle)}</p>

    <section class="articles-grid" aria-label="Published dispatches">
      {cards}
    </section>

    {_newsletter_block(nl_ctx)}
  </main>

  {_footer_html()}
  <script src="/assets/js/newsletter.js" defer></script>
  <script src="/assets/js/analytics.js" defer></script>
  <script src="/assets/js/pwa.js" defer></script>
</body>
</html>
"""


def _render_tools_page(published: List[Dict[str, Any]]) -> str:
    canonical_url = f"{SITE_URL}/tools.html"
    page_title = f"Interactive Pet Safety & Home Calculators | {BRAND_NAME}"
    desc = "Free U.S. pet toxin food & plant checker, hot asphalt paw-burn calculator, and HEPA air purifier CADR sizing tool."
    first_img = f"{SITE_URL}{published[0]['image_local']}" if published else f"{SITE_URL}/assets/images/icon-512.png"

    app_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebApplication",
            "name": f"{BRAND_NAME} Pet & Home Safety Tools",
            "url": canonical_url,
            "applicationCategory": "UtilitiesApplication",
            "operatingSystem": "Web",
            "description": desc,
        },
        ensure_ascii=False,
    )
    faq_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": "What foods and houseplants are most dangerous to dogs and cats?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": "Grapes, raisins, xylitol, onions, garlic, chocolate, and sago palm pose severe hazards to dogs, while true lilies and concentrated tea tree or pine oils can cause acute organ failure in cats.",
                    },
                },
                {
                    "@type": "Question",
                    "name": "How hot does asphalt get for dog paws at 85 degrees Fahrenheit?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": "In direct afternoon sunlight, 85°F air temperature can heat dark blacktop asphalt to 135°F or higher—hot enough to blister unprotected paw pads in under 60 seconds.",
                    },
                },
                {
                    "@type": "Question",
                    "name": "What CADR rating do you need for a HEPA purifier in a pet home?",
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": "Aim for a Clean Air Delivery Rate (CADR) equal to roughly two-thirds to one hundred percent of your room's square footage depending on shedding volume, with zero ozone generation.",
                    },
                },
            ],
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(page_title)}</title>
  <meta name="description" content="{html.escape(desc)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{html.escape(canonical_url)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{html.escape(BRAND_NAME)}">
  <meta property="og:title" content="{html.escape(page_title)}">
  <meta property="og:description" content="{html.escape(desc)}">
  <meta property="og:url" content="{html.escape(canonical_url)}">
  <meta property="og:image" content="{html.escape(first_img)}">
{PWA_HEAD_HTML}
{GOOGLE_FONTS_HTML}
  <link rel="stylesheet" href="/assets/css/style.css">
{_analytics_meta()}
  <script type="application/ld+json">{app_ld}</script>
  <script type="application/ld+json">{faq_ld}</script>
</head>
<body data-category="pet">
  {_header_html("tools")}
  {_alert_ticker_html(published)}

  <main id="main-content" class="container">
    {_topic_strip_html("tools")}

    <section class="tools-hero">
      <span class="hero-kicker">Free Household &amp; Vet-Informed Utilities</span>
      <h1>Pet Safety &amp; Home Care Interactive Tools</h1>
      <p class="section-sub" style="margin-bottom:0;">Instant U.S. lookups for toxic foods &amp; plants, summer sidewalk paw heat, and pet-dander HEPA purifier sizing. Works offline once installed.</p>
    </section>

    <div class="tools-grid">
      <section id="toxin-checker" class="tool-card" aria-label="Pet Toxin Checker">
        <h2>1. Pet Food, Plant &amp; Cleaner Safety Checker</h2>
        <p class="tool-sub">Type any ingredient, houseplant, or household cleaner below. For suspected poisoning, call <strong>ASPCA Poison Control: (888) 426-4435</strong>.</p>
        <input id="toxin-search" class="tool-input" type="search" placeholder="Search e.g. grapes, lily, xylitol, tea tree, chocolate, pumpkin..." aria-label="Search pet toxins">
        <div class="toxin-chips">
          <button type="button" class="toxin-chip" data-query="Lily">Lilies</button>
          <button type="button" class="toxin-chip" data-query="Xylitol">Xylitol</button>
          <button type="button" class="toxin-chip" data-query="Grapes">Grapes</button>
          <button type="button" class="toxin-chip" data-query="Tea Tree">Tea Tree Oil</button>
          <button type="button" class="toxin-chip" data-query="Pine">Pine Cleaner</button>
          <button type="button" class="toxin-chip" data-query="Pumpkin">Pumpkin</button>
        </div>
        <div id="toxin-results" class="toxin-results"></div>
      </section>

      <section id="asphalt-calc" class="tool-card" aria-label="Hot Asphalt Paw Burn Calculator">
        <h2>2. Summer Asphalt Paw-Burn Safety Calculator</h2>
        <p class="tool-sub">Estimate pavement surface temperature from local U.S. air forecast and sun exposure before stepping out.</p>
        <div class="tool-row">
          <div class="tool-field">
            <label for="air-temp">Air Temperature: <span id="air-temp-val">85°F</span></label>
            <input id="air-temp" type="range" min="65" max="115" value="85" style="width:100%;">
          </div>
          <div class="tool-field">
            <label for="surface-type">Walking Surface</label>
            <select id="surface-type" class="tool-select">
              <option value="asphalt" selected>Blacktop Asphalt</option>
              <option value="turf">Artificial Turf</option>
              <option value="concrete">Light Concrete Sidewalk</option>
              <option value="grass">Natural Grass</option>
            </select>
          </div>
          <div class="tool-field">
            <label for="sun-level">Sun Exposure</label>
            <select id="sun-level" class="tool-select">
              <option value="direct" selected>Direct Sunlight</option>
              <option value="partial">Partly Cloudy</option>
              <option value="shade">Full Shade</option>
            </select>
          </div>
        </div>
        <div id="asphalt-result" class="calc-result-box"></div>
      </section>

      <section id="hepa-calc" class="tool-card" aria-label="HEPA Purifier CADR Calculator">
        <h2>3. Pet-Dander HEPA Air Purifier CADR Calculator</h2>
        <p class="tool-sub">Size your room purifier accurately for 4.8–5 air changes per hour based on square footage and shedding load.</p>
        <div class="tool-row">
          <div class="tool-field">
            <label for="room-len">Room Length (ft)</label>
            <input id="room-len" class="tool-input" type="number" min="4" max="80" value="16">
          </div>
          <div class="tool-field">
            <label for="room-wid">Room Width (ft)</label>
            <input id="room-wid" class="tool-input" type="number" min="4" max="80" value="18">
          </div>
          <div class="tool-field">
            <label for="pet-shed-tier">Household Shedding Load</label>
            <select id="pet-shed-tier" class="tool-select">
              <option value="0.65">1 Low-Shedding Pet</option>
              <option value="0.75" selected>1–2 Shedding Dogs or Cats</option>
              <option value="0.90">Multi-Pet / Heavy Double-Coat</option>
            </select>
          </div>
        </div>
        <div id="hepa-result" class="calc-result-box"></div>
      </section>
    </div>

    <aside class="vet-disclaimer" role="note">
      <strong>Veterinary Disclaimer:</strong> {html.escape(VETERINARY_DISCLAIMER_TEXT)}
    </aside>

    {_newsletter_block("tools")}
  </main>

  {_footer_html()}
  <script src="/assets/js/tools.js" defer></script>
  <script src="/assets/js/newsletter.js" defer></script>
  <script src="/assets/js/analytics.js" defer></script>
  <script src="/assets/js/pwa.js" defer></script>
</body>
</html>
"""


def _write_sitemaps_and_rss(published: List[Dict[str, Any]]) -> None:
    static_urls: List[Tuple[str, str, str]] = [
        ("/", "hourly", "1.0"),
        ("/world-news.html", "hourly", "0.9"),
        ("/tools.html", "weekly", "0.9"),
        ("/pet.html", "hourly", "0.9"),
        ("/home.html", "hourly", "0.9"),
        ("/home-cleaning.html", "hourly", "0.9"),
        ("/kitchen.html", "hourly", "0.9"),
        ("/dogs.html", "hourly", "0.9"),
        ("/cats.html", "hourly", "0.9"),
        ("/pet-alerts.html", "hourly", "0.9"),
        ("/about.html", "monthly", "0.5"),
        ("/editorial-policy.html", "monthly", "0.5"),
        ("/privacy.html", "monthly", "0.4"),
        ("/dmca.html", "monthly", "0.4"),
    ]
    url_nodes = [
        f"  <url><loc>{xml_escape(SITE_URL + path)}</loc><changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        for path, freq, prio in static_urls
    ]
    for it in published:
        dt = _parse_dt(it["published_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
        url_nodes.append(
            f"  <url><loc>{xml_escape(it['url'])}</loc><lastmod>{dt}</lastmod><changefreq>weekly</changefreq><priority>0.8</priority></url>"
        )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_nodes)
        + "\n</urlset>\n"
    )
    (BASE_DIR / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    news_nodes = []
    for it in published[:50]:
        dt = _parse_dt(it["published_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
        news_nodes.append(
            "  <url>\n"
            f"    <loc>{xml_escape(it['url'])}</loc>\n"
            "    <news:news>\n"
            "      <news:publication>\n"
            f"        <news:name>{xml_escape(BRAND_NAME)}</news:name>\n"
            "        <news:language>en</news:language>\n"
            "      </news:publication>\n"
            f"      <news:publication_date>{dt}</news:publication_date>\n"
            f"      <news:title>{xml_escape(it['title'])}</news:title>\n"
            "    </news:news>\n"
            "  </url>"
        )
    news_sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n'
        + "\n".join(news_nodes)
        + "\n</urlset>\n"
    )
    (BASE_DIR / "news-sitemap.xml").write_text(news_sitemap_xml, encoding="utf-8")

    now_rfc = format_datetime(datetime.now(timezone.utc))
    rss_items = []
    for it in published[:30]:
        dt = _parse_dt(it["published_at"])
        rfc_date = format_datetime(dt)
        img_full = f"{SITE_URL}{it['image_local']}"
        creator = it.get("persona") or BRAND_NAME
        rss_items.append(
            "    <item>\n"
            f"      <title>{xml_escape(it['title'])}</title>\n"
            f"      <link>{xml_escape(it['url'])}</link>\n"
            f"      <guid isPermaLink=\"true\">{xml_escape(it['url'])}</guid>\n"
            f"      <pubDate>{rfc_date}</pubDate>\n"
            f"      <dc:creator>{xml_escape(creator)}</dc:creator>\n"
            f"      <category>{xml_escape(it['category'])}</category>\n"
            f"      <description>{xml_escape(it.get('excerpt', ''))}</description>\n"
            f"      <media:content url=\"{xml_escape(img_full)}\" medium=\"image\" type=\"image/jpeg\" width=\"1200\" height=\"675\" />\n"
            "    </item>"
        )
    feed_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" '
        'xmlns:media="http://search.yahoo.com/mrss/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{xml_escape(BRAND_NAME)}</title>\n"
        f"    <link>{xml_escape(SITE_URL)}/</link>\n"
        f"    <description>{xml_escape('Practical U.S. reporting on dog & cat safety, veterinary recalls, and clean household living.')}</description>\n"
        "    <language>en-US</language>\n"
        f"    <lastBuildDate>{now_rfc}</lastBuildDate>\n"
        f"    <atom:link href=\"{xml_escape(SITE_URL)}/feed.xml\" rel=\"self\" type=\"application/rss+xml\" />\n"
        + "\n".join(rss_items)
        + "\n  </channel>\n</rss>\n"
    )
    (BASE_DIR / "feed.xml").write_text(feed_xml, encoding="utf-8")


def build_all() -> int:
    if not ARTICLES_JSON.exists():
        print("[build_seo] No data/articles.json found.")
        return 0

    articles: List[Dict[str, Any]] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    published: List[Dict[str, Any]] = []

    for art in articles:
        if art.get("status") != "published":
            continue
        slug = art.get("slug") or _slugify(art.get("title", "story"))
        hash6 = _stable_hash6(art)
        filename = f"{slug}-{hash6}.html"
        rel_url = f"/articles/{filename}"
        full_url = f"{SITE_URL}{rel_url}"

        img_local = art.get("image_local") or ""
        img_disk = BASE_DIR / img_local.lstrip("/") if img_local else None
        credit_lower = (art.get("media_credit_html") or "").lower()
        if not img_local or not img_disk or not img_disk.exists():
            print(f"[build_seo] Skipping {art.get('id')} — missing local image ({img_local}).")
            continue
        if "editorial graphic" in credit_lower or "editorial illustration" in credit_lower:
            print(f"[build_seo] Skipping {art.get('id')} — Editorial Graphic is disallowed.")
            continue

        art["slug"] = slug
        art["hash6"] = hash6
        art["rel_url"] = rel_url
        art["url"] = full_url
        art["sub_category"] = _infer_sub_category(art)
        published.append(art)

    published.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    for it in published:
        out_path = ARTICLES_DIR / f"{it['slug']}-{it['hash6']}.html"
        out_path.write_text(_render_article_page(it, published), encoding="utf-8")

    # Homepage (1 Quality-Gated Hero + Essential Tools + 3-col Grid)
    (BASE_DIR / "index.html").write_text(
        _render_listing_page(
            published,
            f"{BRAND_NAME} — U.S. Pet Care, Vet Alerts & Home Living",
            "Latest Dispatches & Checklists",
            "Daily FDA pet safety alerts, veterinary-informed cat and dog care, and practical U.S. household routines.",
            "/",
            "latest",
            active_topic_slug="",
            show_hero=True,
            is_homepage=True,
            ticker_items=published,
        ),
        encoding="utf-8",
    )

    # Interactive Tools Hub (/tools.html)
    (BASE_DIR / "tools.html").write_text(_render_tools_page(published), encoding="utf-8")

    # 5 Topic Pages (strict filtering — never mix cats/dogs/kitchen across topics)
    for tp in TOPIC_PAGES:
        sub_items = [
            a for a in published
            if a.get("sub_category") == tp["slug"]
            or (tp["slug"] == "pet-alerts" and a.get("sub_category") == "wildlife")
            or (tp["slug"] == "home-cleaning" and a.get("sub_category") in ("eco", "lifestyle"))
        ]
        (BASE_DIR / tp["path"].lstrip("/")).write_text(
            _render_listing_page(
                sub_items,
                f"{tp['label']} | {BRAND_NAME}",
                tp["title"],
                tp["subtitle"],
                tp["path"],
                tp["slug"],
                active_topic_slug=tp["slug"],
                show_hero=(tp["slug"] == "world-news"),
                ticker_items=published,
            ),
            encoding="utf-8",
        )

    # Backward-compatible pet.html & home.html
    pet_items = [a for a in published if a.get("category") == "pet"]
    (BASE_DIR / "pet.html").write_text(
        _render_listing_page(
            pet_items,
            f"Pets & Vet Alerts | {BRAND_NAME}",
            "Pets & Veterinary Safety Alerts",
            "Dog and cat nutrition, FDA recall tracking, indoor hydration, and household pet safety.",
            "/pet.html",
            "pet-alerts",
            active_topic_slug="pet-alerts",
            show_hero=True,
            ticker_items=published,
        ),
        encoding="utf-8",
    )
    home_items = [a for a in published if a.get("category") == "home"]
    (BASE_DIR / "home.html").write_text(
        _render_listing_page(
            home_items,
            f"Home & Living | {BRAND_NAME}",
            "Clean, Pet-Safe Home & Kitchen Guides",
            "Time-boxed fur removal, non-toxic cleaning, and durable kitchen organization checklists.",
            "/home.html",
            "home-cleaning",
            active_topic_slug="home-cleaning",
            show_hero=True,
            ticker_items=published,
        ),
        encoding="utf-8",
    )

    _write_sitemaps_and_rss(published)

    news_payload = {
        "brand": BRAND_NAME,
        "site_url": SITE_URL,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(published),
        "articles": [
            {
                "id": it["id"],
                "title": it["title"],
                "excerpt": it.get("excerpt", ""),
                "category": it.get("category", "pet"),
                "sub_category": it.get("sub_category", ""),
                "tier": it.get("tier", "core"),
                "url": it["url"],
                "image_url": f"{SITE_URL}{it['image_local']}",
                "published_at": it.get("published_at", ""),
                "is_evergreen": bool(it.get("is_evergreen", False)),
                "persona": it.get("persona", BRAND_NAME),
            }
            for it in published[:60]
        ],
    }
    NEWS_JSON.write_text(
        json.dumps(news_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[build_seo] Built {len(published)} articles, homepage, /tools.html, 5 topic pages + pet/home, sitemaps, feed.xml, and data/news.json.")
    return len(published)


if __name__ == "__main__":
    build_all()
