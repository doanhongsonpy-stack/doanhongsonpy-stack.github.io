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

from PIL import Image

from config import (
    ARTICLES_DIR,
    ARTICLES_JSON,
    BASE_DIR,
    BRAND_NAME,
    CONTACT_EMAIL,
    GA4_MEASUREMENT_ID,
    GOATCOUNTER_SITE,
    NEWS_JSON,
    PRODUCTS_JSON,
    SITE_URL,
)

GOOGLE_FONTS_HTML = """  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Merriweather:wght@700;900&display=swap" rel="stylesheet">"""

PWA_HEAD_HTML = """  <link rel="manifest" href="/manifest.json">
  <meta name="theme-color" content="#1E2A38">
  <link rel="apple-touch-icon" href="/assets/images/icon-192.png">"""


def _build_minified_css() -> str:
    """Minify assets/css/style.css -> assets/css/style.min.css and return 8-char hash."""
    src = BASE_DIR / "assets" / "css" / "style.css"
    dst = BASE_DIR / "assets" / "css" / "style.min.css"
    try:
        raw = src.read_text(encoding="utf-8")
    except OSError:
        return "1"
    stripped = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
    collapsed = re.sub(r"\s+", " ", stripped).strip()
    minified = re.sub(r"\s*([{}:;,])\s*", r"\1", collapsed).replace(";}", "}")
    dst.write_text(minified, encoding="utf-8")
    return hashlib.md5(minified.encode("utf-8")).hexdigest()[:8]


def _css_version() -> str:
    min_path = BASE_DIR / "assets" / "css" / "style.min.css"
    if min_path.exists():
        try:
            return hashlib.md5(min_path.read_bytes()).hexdigest()[:8]
        except OSError:
            pass
    return _build_minified_css()


def _css_href() -> str:
    return f"/assets/css/style.min.css?v={_css_version()}"


def _hero_preload_html(img_local: str) -> str:
    if not img_local:
        return ""
    webp_local = _ensure_webp_for_local_image(img_local)
    if webp_local:
        return f'  <link rel="preload" as="image" href="{html.escape(webp_local)}" type="image/webp" fetchpriority="high">\n'
    return f'  <link rel="preload" as="image" href="{html.escape(img_local)}" fetchpriority="high">\n'


def _asset_url(rel_path: str) -> str:
    disk_path = BASE_DIR / rel_path.lstrip("/")
    try:
        h = hashlib.sha256(disk_path.read_bytes()).hexdigest()[:8]
        return f"{rel_path}?v={h}"
    except OSError:
        return f"{rel_path}?v=1"

CORE_HERO_SUBCATS = {"pet-alerts", "dogs", "cats", "home-cleaning", "kitchen"}

TOPIC_PAGES: List[Dict[str, str]] = [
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
        "slug": "wildlife",
        "path": "/wildlife.html",
        "label": "Wildlife & Rescue",
        "category": "pet",
        "title": "Wildlife, Shelters & Animal Rescue",
        "subtitle": "U.S. backyard wildlife safety, shelter adoption trends, and conservation dispatches.",
    },
    {
        "slug": "eco",
        "path": "/eco-living.html",
        "label": "Eco Living",
        "category": "home",
        "title": "Eco & Non-Toxic Green Living",
        "subtitle": "Zero-waste kitchen swaps, chemical-free cleaning, and sustainable household habits.",
    },
    {
        "slug": "lifestyle",
        "path": "/lifestyle.html",
        "label": "Lifestyle & Budget",
        "category": "home",
        "title": "Household Budget & U.S. Living",
        "subtitle": "Energy-saving home routines, practical consumer guidance, and cost-of-living tips.",
    },
    {
        "slug": "readiness",
        "path": "/readiness.html",
        "label": "Home Readiness",
        "category": "home",
        "title": "Home & Pet Storm Readiness",
        "subtitle": "Power-outage prep, frozen pipe prevention, and emergency evacuation checklists for pet homes.",
    },
    {
        "slug": "world-news",
        "path": "/world-news.html",
        "label": "World & U.S.",
        "category": "world",
        "title": "World & U.S. Breaking Briefings",
        "subtitle": "Verified U.S. and global breaking developments from BBC, NPR, ABC, and international wire desks.",
    },
]

TOPIC_MAP = {t["slug"]: t for t in TOPIC_PAGES}

EXTENDED_SUB_MAP: Dict[str, Dict[str, str]] = {}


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
    if any(k in text for k in ("power outage", "blackout", "wildfire", "flash flood", "hurricane", "freeze pipes", "frozen pipe", "evacuation", "emergency kit", "fema", "storm prep")):
        return "readiness"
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
        cleaned_explicit = [
            re.sub(r"\s+", " ", str(x)).strip()
            for x in explicit
            if str(x).strip()
        ]
        if cleaned_explicit:
            return cleaned_explicit[:3]

    body = art.get("body_html") or ""
    cleaned: List[str] = []

    li_matches = re.findall(r"<li[^>]*>(.*?)</li>", body, flags=re.I | re.S)
    for raw in li_matches:
        plain = re.sub(r"<[^>]+>", " ", raw)
        plain = re.sub(r"\s+", " ", html.unescape(plain)).strip()
        if len(plain) >= 30:
            if plain[-1] not in ".!?":
                plain += "."
            if plain not in cleaned:
                cleaned.append(plain)
        if len(cleaned) >= 3:
            return cleaned[:3]

    p_matches = re.findall(r"<p[^>]*>(.*?)</p>", body, flags=re.I | re.S)
    for raw_p in p_matches:
        plain_p = re.sub(r"<[^>]+>", " ", raw_p)
        plain_p = re.sub(r"\s+", " ", html.unescape(plain_p)).strip()
        if not plain_p:
            continue
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", plain_p)
        for sent in sentences:
            s = sent.strip()
            if len(s) >= 35 and s[-1] in ".!?" and s not in cleaned:
                cleaned.append(s)
            if len(cleaned) >= 3:
                return cleaned[:3]

    excerpt = re.sub(r"\s+", " ", (art.get("excerpt") or "").strip())
    if excerpt and excerpt not in cleaned:
        cleaned.append(excerpt if excerpt[-1] in ".!?" else excerpt + ".")
    while len(cleaned) < 3:
        fallback_items = [
            "Review the step-by-step safety guidance below before making changes at home.",
            "Double-check product labels, lot codes, and pet-safe ingredients for your household.",
            "Consult a licensed U.S. veterinarian promptly if your pet shows sudden or unusual symptoms.",
        ]
        candidate = fallback_items[len(cleaned)]
        if candidate not in cleaned:
            cleaned.append(candidate)
        else:
            break
    return cleaned[:3]


def _pick_in_article_related(item: Dict[str, Any], all_published: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    cur_id = item.get("id")
    cur_sub = item.get("sub_category") or _infer_sub_category(item)
    cur_cat = item.get("category", "pet")

    for a in all_published:
        if a.get("id") != cur_id and (a.get("sub_category") or _infer_sub_category(a)) == cur_sub:
            return a
    for a in all_published:
        if a.get("id") != cur_id and a.get("category") == cur_cat:
            return a
    return None


def _ensure_webp_for_local_image(img_local: str) -> str:
    """Return local .webp path for a local image, generating it from JPG/PNG if missing."""
    if not img_local or not img_local.startswith("/assets/images/"):
        return ""
    src_disk = BASE_DIR / img_local.lstrip("/")
    if not src_disk.exists() or src_disk.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        return ""
    webp_disk = src_disk.with_suffix(".webp")
    if not webp_disk.exists():
        try:
            with Image.open(src_disk) as im:
                im.convert("RGB").save(webp_disk, format="WEBP", quality=80, method=6)
        except Exception:
            return ""
    return "/" + webp_disk.relative_to(BASE_DIR).as_posix()


def _picture_img_html(
    img_local: str,
    alt: str,
    width: int = 1200,
    height: int = 675,
    eager: bool = False,
) -> str:
    """Render responsive <picture> with WebP <source> and JPG fallback."""
    load_attr = 'fetchpriority="high"' if eager else 'loading="lazy"'
    img_tag = (
        f'<img src="{html.escape(img_local)}" alt="{html.escape(alt)}" '
        f'width="{width}" height="{height}" {load_attr} decoding="async">'
    )
    webp_local = _ensure_webp_for_local_image(img_local)
    if not webp_local:
        return img_tag
    return (
        f"<picture>"
        f'<source srcset="{html.escape(webp_local)}" type="image/webp">'
        f"{img_tag}"
        f"</picture>"
    )


def _optimize_shopify_img(url: str, width: int = 600) -> str:
    if not url or "cdn.shopify.com" not in url or "width=" in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}width={width}"


def _in_article_related_html(rel: Dict[str, Any]) -> str:
    sub_cat = rel.get("sub_category") or _infer_sub_category(rel)
    label = "RELATED ALERT" if sub_cat == "pet-alerts" else "READ ALSO"
    media_html = _picture_img_html(
        rel["image_local"],
        rel.get("image_alt", rel["title"]),
        eager=False,
    )
    return f"""<aside class="in-article-related" aria-label="Related Story">
  <a class="in-article-related-media" href="{html.escape(rel['rel_url'])}">
    {media_html}
  </a>
  <div class="in-article-related-body">
    <span class="in-article-related-label">{label}</span>
    <p class="in-article-related-title"><a href="{html.escape(rel['rel_url'])}">{html.escape(rel['title'])}</a></p>
  </div>
</aside>"""


def _inject_in_article_elements(body_html: str, related_item: Dict[str, Any] | None) -> str:
    """Insert editorial Cozy Home Pick slot and mid-article Related Story card cleanly."""
    promo_slot = '\n<div id="promo-inline-mobile" class="promo-inline-editorial"></div>\n'
    p_ends = [m.end() for m in re.finditer(r"</p>", body_html, flags=re.I)]

    insertions: List[Tuple[int, str]] = []
    if len(p_ends) >= 4 and related_item is not None:
        mid_idx = max(2, len(p_ends) // 2)
        if mid_idx >= len(p_ends):
            mid_idx = len(p_ends) - 1
        promo_pos = p_ends[1]
        related_pos = p_ends[mid_idx]
        if promo_pos == related_pos:
            promo_pos = p_ends[0]
        insertions.append((promo_pos, promo_slot))
        insertions.append((related_pos, "\n" + _in_article_related_html(related_item) + "\n"))
    else:
        h2_positions = [m.start() for m in re.finditer(r"<h2\b", body_html, flags=re.I)]
        if len(h2_positions) >= 2:
            insertions.append((h2_positions[1], promo_slot))
        elif len(p_ends) >= 2:
            insertions.append((p_ends[1], promo_slot))
        else:
            insertions.append((len(body_html), promo_slot))

    out = body_html
    for pos, snippet in sorted(insertions, key=lambda x: x[0], reverse=True):
        out = out[:pos] + snippet + out[pos:]
    return out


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
        ("latest", "/", "Home"),
        ("dogs", "/dogs.html", "Dogs"),
        ("cats", "/cats.html", "Cats"),
        ("pet-alerts", "/pet-alerts.html", "Pet Alerts"),
        ("home-cleaning", "/home-cleaning.html", "Home &amp; Cleaning"),
        ("kitchen", "/kitchen.html", "Kitchen"),
        ("wildlife", "/wildlife.html", "Wildlife"),
        ("eco", "/eco-living.html", "Eco Living"),
        ("lifestyle", "/lifestyle.html", "Lifestyle"),
        ("readiness", "/readiness.html", "Readiness"),
        ("world-news", "/world-news.html", "World &amp; U.S."),
    ]
    nav_parts = [
        f'<a href="{href}"{" aria-current=\"page\"" if active == key else ""}>{label}</a>'
        for key, href, label in nav_links
    ]
    nav_parts.append(
        f'<a class="category-nav-accent" href="/tools.html"{" aria-current=\"page\"" if active == "tools" else ""}>Alerts &amp; Tools</a>'
    )
    nav_parts.append(
        '<a class="category-nav-accent" href="https://meovant.com/?utm_source=cozyhomedispatch&amp;utm_medium=editorial_pick&amp;utm_campaign=header_nav" target="_blank" rel="noopener sponsored">Meovant Picks &#8599;</a>'
    )
    nav_html = "\n      ".join(nav_parts)
    now_label = datetime.now(timezone.utc).strftime("%b %d, %Y")
    return f"""<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="site-header">
  <div class="masthead-bar">
    <div class="container masthead-inner">
      <div class="site-search-wrap">
        <label class="skip-link" for="site-search-input">Search dispatches</label>
        <input id="site-search-input" type="search" placeholder="Search U.S. pet &amp; home news..." autocomplete="off" aria-label="Search Cozy Home Dispatch">
        <div id="site-search-results" class="site-search-results" hidden></div>
      </div>
      <div class="masthead-center">
        <a class="brand" href="/">{html.escape(BRAND_NAME)}</a>
        <span class="brand-tag">U.S. Pets, Home &amp; News Journal</span>
      </div>
      <div class="masthead-right">
        <span class="live-pill"><span class="live-dot" aria-hidden="true"></span> LIVE &bull; {now_label}</span>
      </div>
    </div>
  </div>
</header>
<nav class="category-nav-bar" aria-label="Primary Navigation">
  <div class="container category-nav-inner">
    {nav_html}
  </div>
</nav>"""


def _quick_topic_pills_html(active_slug: str = "") -> str:
    pill_items = [
        ("pet-alerts", "/pet-alerts.html", "FDA Recalls"),
        ("tools", "/tools.html#toxin-checker", "Vet Warnings"),
        ("cats", "/cats.html", "Indoor Cats"),
        ("dogs", "/dogs.html", "Rainy Day Paws"),
        ("home-cleaning", "/home-cleaning.html", "Clean Home"),
    ]
    pills = [
        f'<a class="topic-pill{" active" if active_slug == slug else ""}" href="{href}">{html.escape(label)}</a>'
        for slug, href, label in pill_items
    ]
    return f"""<div class="quick-topic-bar">
  <div class="container">
    <nav class="quick-topic-pills" aria-label="Quick Topic Channels">
      <span class="quick-topic-label">Hot Topics</span>
      {"".join(pills)}
    </nav>
  </div>
</div>"""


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
    extra_cls = ""
    btn_label = "Subscribe Free"
    placement = "article_digest"

    if context == "homepage_compact":
        extra_cls = " newsletter-box--compact"
        heading = "Never Miss a U.S. Pet Recall or Seasonal Home Reset"
        sub = "Free Friday Safety Dispatch — FDA alerts &amp; practical pet-home checklists, zero spam."
        btn_label = "Join Free Dispatch"
        placement = "homepage_compact"
    elif context == "pet-alert":
        heading = "Never miss a U.S. pet food recall &mdash; Get our free Friday Safety Dispatch"
        sub = "One concise Friday email covering active FDA pet recalls, CPSC household warnings, and vet-checked seasonal checklists."
        btn_label = "Get Friday Safety Dispatch"
        placement = "article_alert_digest"
    elif context == "pet":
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

    return f"""<section id="newsletter" class="newsletter-box{extra_cls}" aria-label="Newsletter signup">
  <div class="newsletter-copy">
    <h2>{heading}</h2>
    <p>{sub}</p>
  </div>
  <div class="newsletter-actions">
    <form class="newsletter-form" data-placement="{placement}">
      <input type="email" name="email" placeholder="you@example.com" aria-label="Email address" required>
      <button type="submit">{btn_label}</button>
    </form>
    <div class="newsletter-status" role="status" aria-live="polite"></div>
  </div>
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


PILLAR_KEYWORDS = (
    "rain", "mud", "paw", "winter", "salt", "de-icer", "holiday", "chocolate",
    "xylitol", "summer", "asphalt", "heat", "senior", "hardwood", "slip",
    "litter", "hydration", "kitchen", "pantry", "recall", "toxin", "fur",
    "cleaner", "carpet", "floor",
)


def _pick_pillar_for_article(item: Dict[str, Any], all_published: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    if item.get("is_evergreen"):
        return None
    cur_id = item.get("id")
    cur_sub = item.get("sub_category") or _infer_sub_category(item)
    cur_cat = item.get("category", "pet")
    cur_text = f"{item.get('title', '')} {item.get('excerpt', '')}".lower()

    best_score = -1
    best_pillar: Dict[str, Any] | None = None
    for cand in all_published:
        if cand.get("id") == cur_id or not cand.get("is_evergreen"):
            continue
        score = 0
        cand_sub = cand.get("sub_category") or _infer_sub_category(cand)
        if cand_sub == cur_sub:
            score += 10
        if cand.get("category") == cur_cat:
            score += 4
        cand_text = f"{cand.get('title', '')} {cand.get('target_keyword', '')}".lower()
        for kw in PILLAR_KEYWORDS:
            if kw in cur_text and kw in cand_text:
                score += 3
        if score > best_score:
            best_score = score
            best_pillar = cand
    return best_pillar


def _pillar_callout_html(pillar: Dict[str, Any] | None) -> str:
    if not pillar:
        return ""
    sub_cat = pillar.get("sub_category") or _infer_sub_category(pillar)
    topic_label = _topic_meta_for(sub_cat)["label"]
    return f"""<aside class="pillar-callout-box" aria-label="Essential Seasonal Pillar Guide">
  <span class="pillar-callout-eyebrow">ESSENTIAL SEASONAL PILLAR GUIDE &bull; {html.escape(topic_label)}</span>
  <h3 class="pillar-callout-title"><a href="{html.escape(pillar['rel_url'])}">{html.escape(pillar['title'])}</a></h3>
  <p class="pillar-callout-excerpt">{html.escape(pillar.get('excerpt', ''))}</p>
  <a class="pillar-callout-link" href="{html.escape(pillar['rel_url'])}">Read the complete checklist &rarr;</a>
</aside>"""


def _pick_related_articles(
    item: Dict[str, Any],
    all_published: List[Dict[str, Any]],
    limit: int = 3,
    exclude_ids: List[str] | None = None,
) -> List[Dict[str, Any]]:
    cur_id = item.get("id")
    cur_sub = item.get("sub_category") or _infer_sub_category(item)
    cur_cat = item.get("category", "pet")
    excluded = {cur_id}
    if exclude_ids:
        excluded.update(x for x in exclude_ids if x)

    same_sub = [
        a for a in all_published
        if a.get("id") not in excluded and (a.get("sub_category") or _infer_sub_category(a)) == cur_sub
    ]
    same_cat = [
        a for a in all_published
        if a.get("id") not in excluded and a not in same_sub and a.get("category") == cur_cat
    ]
    others = [
        a for a in all_published
        if a.get("id") not in excluded and a not in same_sub and a not in same_cat
    ]
    return (same_sub + same_cat + others)[:limit]


def _related_dispatches_html(
    item: Dict[str, Any],
    all_published: List[Dict[str, Any]],
    exclude_ids: List[str] | None = None,
) -> str:
    rel = _pick_related_articles(item, all_published, limit=3, exclude_ids=exclude_ids)
    if not rel:
        return ""
    cards = []
    for r in rel:
        sub_cat = r.get("sub_category") or _infer_sub_category(r)
        topic_label = _topic_meta_for(sub_cat)["label"]
        cards.append(
            f"""<article class="related-card">
  <a href="{html.escape(r['rel_url'])}">
    {_picture_img_html(r['image_local'], r.get('image_alt', r['title']), eager=False)}
  </a>
  <div class="related-card-body">
    <span class="category-pill">{html.escape(topic_label)}</span>
    <h3 class="related-card-title"><a href="{html.escape(r['rel_url'])}">{html.escape(r['title'])}</a></h3>
  </div>
</article>"""
        )
    return f"""<section class="related-dispatches" aria-label="Related Dispatches">
  <h2 class="related-heading">Related Stories</h2>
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
    safe_brand = html.escape(BRAND_NAME)
    safe_email = html.escape(CONTACT_EMAIL)
    meovant_url = "https://meovant.com/?utm_source=cozyhomedispatch&amp;utm_medium=editorial_pick&amp;utm_campaign=footer_picks"
    return f"""<footer class="site-footer" aria-label="Site Footer">
  <div class="container">
    <div class="footer-top">
      <div class="footer-brand-block">
        <a class="footer-brand" href="/">{safe_brand}</a>
        <p class="footer-tagline">Independent U.S. Pet Safety &amp; Home Care Journalism</p>
      </div>
      <div class="footer-top-actions">
        <div class="footer-socials" aria-label="Follow Cozy Home Dispatch">
          <a href="https://www.facebook.com/sharer/sharer.php?u={quote_plus(SITE_URL + '/')}" target="_blank" rel="noopener noreferrer" aria-label="Facebook">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M13.5 22v-8h2.7l.4-3h-3.1V9.1c0-.9.3-1.5 1.6-1.5h1.6V5c-.3 0-1.3-.1-2.4-.1-2.4 0-4 1.4-4 4.1V11H7.7v3h2.6v8h3.2z"/></svg>
          </a>
          <a href="https://pinterest.com/pin/create/button/?url={quote_plus(SITE_URL + '/')}" target="_blank" rel="noopener noreferrer" aria-label="Pinterest">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M12 2C6.5 2 2 6.5 2 12c0 4.2 2.6 7.8 6.4 9.3-.1-.8-.2-2 0-2.9l1.2-5s-.3-.6-.3-1.5c0-1.4.8-2.5 1.9-2.5.9 0 1.3.7 1.3 1.5 0 .9-.6 2.3-.9 3.5-.3 1.1.5 1.9 1.6 1.9 1.9 0 3.3-2 3.3-4.9 0-2.5-1.8-4.3-4.4-4.3-3 0-4.8 2.2-4.8 4.6 0 .9.3 1.9.8 2.4.1.1.1.2.1.3l-.3 1.2c0 .2-.2.2-.4.1-1.3-.6-2.1-2.5-2.1-4.1 0-3.3 2.4-6.4 7-6.4 3.7 0 6.5 2.6 6.5 6.1 0 3.6-2.3 6.6-5.5 6.6-1.1 0-2.1-.6-2.4-1.2l-.7 2.5c-.2.9-.9 2-1.3 2.7 1 .3 2 .5 3.1.5 5.5 0 10-4.5 10-10S17.5 2 12 2z"/></svg>
          </a>
          <a href="https://bsky.app/intent/compose?text={quote_plus(BRAND_NAME + ' ' + SITE_URL)}" target="_blank" rel="noopener noreferrer" aria-label="Bluesky">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M12 10.8c-1.1-2.1-4-6-6.7-7.9C2.7 1.1 1.7 1.4 1.1 2c-.7.7-.6 2.5-.6 3.5 0 2 .9 6.3 1.6 7.9.9 2.1 3 2.8 5.2 2.5-3.3.5-6.2 1.7-2.4 5.9 4.2 4.3 5.8-.9 7.1-3.5 1.3 2.6 2.3 7.6 7 3.5 3.6-3.7 1-5.4-2.3-5.9 2.2.3 4.3-.4 5.2-2.5.7-1.6 1.6-5.9 1.6-7.9 0-1 .1-2.8-.6-3.5-.6-.6-1.6-.9-4.2.9C16 4.8 13.1 8.7 12 10.8z"/></svg>
          </a>
          <a href="/feed.xml" aria-label="RSS Feed">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true"><path d="M6.2 17.8a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM2.2 10.2v3a8.6 8.6 0 0 1 8.6 8.6h3c0-6.4-5.2-11.6-11.6-11.6zm0-5.4v3c7.7 0 14 6.3 14 14h3c0-9.4-7.6-17-17-17z"/></svg>
          </a>
          <a href="mailto:{safe_email}" aria-label="Email Newsroom">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/></svg>
          </a>
        </div>
        <a class="footer-top-btn" href="#top" onclick="window.scrollTo({{top:0,behavior:'smooth'}});return false;" aria-label="Back to top">Back to top &uarr;</a>
      </div>
    </div>

    <nav class="footer-links-grid" aria-label="Footer Navigation">
      <div class="footer-col-group">
        <h2 class="footer-col-title">Pets &amp; Safety</h2>
        <ul class="footer-col">
          <li><a href="/pet-alerts.html">Pet Alerts &amp; Recalls</a></li>
          <li><a href="/dogs.html">Dogs: Care &amp; Paws</a></li>
          <li><a href="/cats.html">Cats: Indoor Living</a></li>
          <li><a href="/wildlife.html">Wildlife &amp; Rescue</a></li>
        </ul>
      </div>
      <div class="footer-col-group">
        <h2 class="footer-col-title">Home &amp; Kitchen</h2>
        <ul class="footer-col">
          <li><a href="/home-cleaning.html">Home &amp; Cleaning</a></li>
          <li><a href="/kitchen.html">Kitchen &amp; Pantry</a></li>
          <li><a href="/eco-living.html">Eco &amp; Green Living</a></li>
          <li><a href="/readiness.html">Home Readiness</a></li>
        </ul>
      </div>
      <div class="footer-col-group">
        <h2 class="footer-col-title">Living &amp; Tools</h2>
        <ul class="footer-col">
          <li><a href="/lifestyle.html">Lifestyle &amp; Budget</a></li>
          <li><a href="/world-news.html">World &amp; U.S. Briefs</a></li>
          <li><a href="/tools.html">Free Safety Tools</a></li>
          <li><a href="/about.html">About Our Team</a></li>
        </ul>
      </div>
      <div class="footer-col-group">
        <h2 class="footer-col-title">Newsroom</h2>
        <ul class="footer-col">
          <li><a href="/#newsletter">Friday Safety Dispatch</a></li>
          <li><a href="{meovant_url}" target="_blank" rel="noopener sponsored">Editor&rsquo;s Tested Picks</a></li>
          <li><a href="/editorial-policy.html">Editorial Standards</a></li>
          <li><a href="mailto:{safe_email}">Contact Newsroom</a></li>
        </ul>
      </div>
    </nav>

    <div class="footer-lower">
      <div class="footer-lower-meta">
        <div class="footer-emblem">
          <span class="footer-emblem-main">COZY HOME</span>
          <span class="footer-emblem-rule" aria-hidden="true"></span>
          <span class="footer-emblem-sub">U.S. PETS &amp; HOME EDITORIAL NETWORK</span>
        </div>
        <div class="footer-disclosures">
          <p>An Independent U.S. Pet Safety &amp; Home Care Publication</p>
          <p>We may earn commission from links on this page, including curated Meovant partner picks, but we only recommend products we back.</p>
          <p>&copy;2026 {safe_brand}. All Rights Reserved.</p>
        </div>
      </div>
      <div class="footer-bottom-cta">
        <a class="footer-choices-btn" href="/privacy.html">Privacy &amp; Cookie Choices</a>
      </div>
    </div>

    <div class="footer-legal-row">
      <a href="/privacy.html">Privacy Notice</a>
      <a href="/editorial-policy.html">Editorial Policy</a>
      <a href="/dmca.html">DMCA &amp; Copyright</a>
      <a href="/about.html">About Us</a>
      <a href="/sitemap.xml">Site Map</a>
      <a href="/feed.xml">RSS</a>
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
    upd_dt = _parse_dt(item.get("updated_at") or item.get("published_at", ""))
    upd_iso = upd_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    upd_human = upd_dt.strftime("%B %d, %Y")
    read_mins = _reading_time_minutes(item.get("body_html", ""))
    source_name = item.get("source_name") or BRAND_NAME
    source_url = item.get("source_url") or f"{SITE_URL}/editorial-policy.html"

    takeaways = _extract_takeaways(item)
    takeaways_li = "".join(f"<li>{html.escape(t)}</li>" for t in takeaways)
    takeaways_html = f"""<section class="takeaways-box" aria-label="The 30-Second Takeaway">
  <h2 class="takeaways-title">THE 30-SECOND TAKEAWAY</h2>
  <ul class="takeaways-list">{takeaways_li}</ul>
</section>"""

    in_article_rel = _pick_in_article_related(item, all_published)
    pillar_guide = _pick_pillar_for_article(item, all_published)
    if pillar_guide and in_article_rel and pillar_guide.get("id") == in_article_rel.get("id"):
        pillar_guide = None
    body_with_inline = _inject_in_article_elements(item["body_html"], in_article_rel)
    pillar_html = _pillar_callout_html(pillar_guide)
    share_top = _share_bar_html(title, canonical_url, img_url)
    share_bottom = _share_bar_html(title, canonical_url, img_url, extra_cls="share-bar--bottom")
    related_html = _related_dispatches_html(
        item,
        all_published,
        exclude_ids=[
            in_article_rel.get("id") if in_article_rel else "",
            pillar_guide.get("id") if pillar_guide else "",
        ],
    )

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

    editorial_standards_html = (
        '<aside class="editorial-standards-box" aria-label="Editorial Standards and About Our Team">'
        "<strong>Editorial Standards &amp; About Our Team:</strong> Every Cozy Home Dispatch guide is "
        "compiled and cross-checked against U.S. FDA recall bulletins, CPSC product safety alerts, and "
        "veterinary guidance, then edited for everyday American households. "
        '<a href="/editorial-policy.html">Editorial Policy &rarr;</a> &middot; '
        '<a href="/about.html">About Our Team &rarr;</a>'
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
            "dateModified": upd_iso,
            "mainEntityOfPage": {"@type": "WebPage", "@id": canonical_url},
            "author": {"@type": "Organization", "name": f"{BRAND_NAME} Editorial Team"},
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

    active_key = sub_cat if sub_cat in TOPIC_MAP else ("pet-alerts" if sub_cat == "wildlife" else "home-cleaning")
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
{_hero_preload_html(item['image_local'])}  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
  <script type="application/ld+json">{news_ld}</script>
  <script type="application/ld+json">{breadcrumb_ld}</script>{faq_ld_tag}
</head>
<body data-category="{html.escape(category)}" data-sub-category="{html.escape(sub_cat)}">
  <div class="reading-progress" aria-hidden="true"><div id="reading-progress-bar"></div></div>
  {_header_html(active_key)}
  {_quick_topic_pills_html(active_key)}

  <main id="main-content" class="article-page-wrap">
    <article class="article-main">
      <header class="article-header">
        <nav class="breadcrumbs" aria-label="Breadcrumb">
          <a href="/">Home</a> &rsaquo; <a href="{topic_meta['path']}">{html.escape(topic_meta['label'])}</a>
        </nav>
        <span class="category-pill">{html.escape(topic_meta['label'])}</span>
        <h1>{html.escape(title)}</h1>
        <p class="article-deck">{html.escape(excerpt)}</p>
        <div class="article-byline">
          By <strong>Cozy Home Dispatch Editorial Team</strong> &bull; Published <time datetime="{pub_iso}">{pub_human}</time> &bull; Last Updated <time datetime="{upd_iso}">{upd_human}</time> &bull; {read_mins} min read
        </div>
        {share_top}
      </header>

      <figure class="hero-figure">
        {_picture_img_html(item['image_local'], item.get('image_alt', title), eager=True)}
        <figcaption class="media-credit">{item.get('media_credit_html', '')}</figcaption>
      </figure>

      {takeaways_html}

      <div class="article-content">
        {body_with_inline}
      </div>

      {pillar_html}

      {faq_section_html}

      {vet_disclaimer_html}

      {editorial_standards_html}

      <aside class="source-box" aria-label="Source citation">
        <strong>Original Source &amp; Reference:</strong>
        <a href="{html.escape(source_url)}" target="_blank" rel="nofollow noopener noreferrer">{html.escape(source_name)}</a>
      </aside>

      {share_bottom}

      {related_html}

      {_newsletter_block("world" if category == "world" else ("pet-alert" if sub_cat in ("pet-alerts", "wildlife") else ("pet" if is_pet_article else "home")))}
    </article>
  </main>

  {_footer_html()}
  <script src="{_asset_url('/assets/js/promo.js')}" defer></script>
  <script src="/assets/js/article-ux.js" defer></script>
  <script src="{_asset_url('/assets/js/search.js')}" defer></script>
  <script src="{_asset_url('/assets/js/newsletter.js')}" defer></script>
  <script src="{_asset_url('/assets/js/support.js')}" defer></script>
  <script src="{_asset_url('/assets/js/analytics.js')}" defer></script>
  <script src="/assets/js/pwa.js" defer></script>
</body>
</html>
"""


def _render_card_html(it: Dict[str, Any], card_cls: str = "mag-card") -> str:
    sub_cat = it.get("sub_category") or _infer_sub_category(it)
    topic_label = _topic_meta_for(sub_cat)["label"]
    dt = _parse_dt(it.get("published_at", ""))
    read_mins = _reading_time_minutes(it.get("body_html", ""))
    return f"""<article class="{card_cls}">
  <a class="mag-card-media" href="{html.escape(it['rel_url'])}">
    {_picture_img_html(it['image_local'], it.get('image_alt', it['title']), eager=False)}
  </a>
  <div class="card-body">
    <span class="category-pill">{html.escape(topic_label)}</span>
    <h3 class="card-title"><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h3>
    <p class="card-excerpt">{html.escape(it.get('excerpt', ''))}</p>
    <div class="card-meta">{dt.strftime('%b %d, %Y')} &middot; {read_mins} min read</div>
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


def _load_editors_picks(limit: int = 3) -> List[Dict[str, Any]]:
    if not PRODUCTS_JSON.exists():
        return []
    try:
        catalog = json.loads(PRODUCTS_JSON.read_text(encoding="utf-8"))
    except Exception:
        return []
    pet_list = catalog.get("pet") if isinstance(catalog.get("pet"), list) else []
    home_list = catalog.get("home") if isinstance(catalog.get("home"), list) else []
    picks: List[Dict[str, Any]] = []
    if pet_list:
        picks.append(pet_list[0])
    if home_list:
        picks.append(home_list[0])
    if len(pet_list) > 1:
        picks.append(pet_list[1])
    for extra in pet_list[2:] + home_list[1:]:
        if len(picks) >= limit:
            break
        if extra not in picks:
            picks.append(extra)
    return picks[:limit]


def _with_utm(url: str, campaign: str) -> str:
    sep = "&" if "?" in url else "?"
    return (
        f"{url}{sep}utm_source=cozyhomedispatch"
        f"&utm_medium=editorial_pick&utm_campaign={quote_plus(campaign)}"
    )


def _render_editors_picks_band() -> str:
    picks = _load_editors_picks(limit=3)
    if not picks:
        return ""
    cards = []
    for p in picks:
        href = _with_utm(str(p.get("url", "https://meovant.com")), "homepage_editors_picks")
        pid = str(p.get("id", "meovant-pick"))
        title = str(p.get("title", "Meovant Pick"))
        desc = str(p.get("description", ""))
        img = _optimize_shopify_img(str(p.get("image", "")), 600)
        price = str(p.get("price", ""))
        cards.append(
            f"""<article class="pick-card">
  <a class="pick-media" href="{html.escape(href)}" target="_blank" rel="noopener sponsored" data-promo-id="{html.escape(pid)}" data-promo-title="{html.escape(title)}" data-promo-placement="homepage_editors_picks">
    <img src="{html.escape(img)}" alt="{html.escape(title)}" width="600" height="600" loading="lazy" decoding="async">
  </a>
  <span class="pick-eyebrow">COZY HOME PICK</span>
  <h3 class="pick-title"><a href="{html.escape(href)}" target="_blank" rel="noopener sponsored" data-promo-id="{html.escape(pid)}" data-promo-title="{html.escape(title)}" data-promo-placement="homepage_editors_picks">{html.escape(title)}</a></h3>
  <p class="pick-desc">{html.escape(desc)}</p>
  <div class="pick-footer">
    <span class="pick-price">{html.escape(price)}</span>
    <a class="pick-cta" href="{html.escape(href)}" target="_blank" rel="noopener sponsored" data-promo-id="{html.escape(pid)}" data-promo-title="{html.escape(title)}" data-promo-placement="homepage_editors_picks">View on Meovant &rarr;</a>
  </div>
</article>"""
        )
    return f"""<section class="editors-picks-band" aria-label="Editor's Tested Picks">
  <div class="container">
    <div class="mag-section-head">
      <h2>Editor&rsquo;s Tested Picks</h2>
      <span class="mag-rule" aria-hidden="true"></span>
      <a class="mag-view-all" href="https://meovant.com/?utm_source=cozyhomedispatch&amp;utm_medium=editorial_pick&amp;utm_campaign=homepage_editors_picks" target="_blank" rel="noopener sponsored" data-promo-id="homepage-shop-meovant" data-promo-title="Shop Meovant" data-promo-placement="homepage_editors_picks">Shop Meovant &rarr;</a>
    </div>
    <div class="mag-grid-3">{"".join(cards)}</div>
  </div>
</section>"""


def _render_newsroom_card(it: Dict[str, Any], card_cls: str = "mag-card") -> str:
    sub_cat = it.get("sub_category") or _infer_sub_category(it)
    topic_label = _topic_meta_for(sub_cat)["label"]
    dt = _parse_dt(it.get("published_at", ""))
    read_mins = _reading_time_minutes(it.get("body_html", ""))
    return f"""<article class="{card_cls}">
  <a class="mag-card-media" href="{html.escape(it['rel_url'])}">
    {_picture_img_html(it['image_local'], it.get('image_alt', it['title']), eager=False)}
  </a>
  <div class="card-body">
    <span class="fp-badge">{html.escape(topic_label)}</span>
    <h3 class="card-title"><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h3>
    <p class="card-excerpt">{html.escape(it.get('excerpt', ''))}</p>
    <div class="card-meta">{dt.strftime('%b %d, %Y')} &middot; {read_mins} min read</div>
  </div>
</article>"""


def _render_homepage(published: List[Dict[str, Any]]) -> str:
    canonical_url = f"{SITE_URL}/"
    page_title = f"{BRAND_NAME} — U.S. Pet Care, Home Living & Breaking Briefings"
    subtitle = "Daily U.S. pet recall alerts, dog & cat care, clean home checklists, wildlife, eco living, readiness, and world briefings."

    used_ids: set = set()
    first_img = f"{SITE_URL}/assets/images/default.jpg"
    hero_preload = ""
    frontpage_html = ""

    if published:
        lead = _pick_hero_article(published)
        used_ids.add(lead.get("id"))
        first_img = f"{SITE_URL}{lead['image_local']}"
        hero_preload = _hero_preload_html(lead["image_local"])
        lead_sub = lead.get("sub_category") or _infer_sub_category(lead)
        lead_topic = _topic_meta_for(lead_sub)["label"]
        lead_dt = _parse_dt(lead.get("published_at", ""))
        lead_mins = _reading_time_minutes(lead.get("body_html", ""))

        # Keep Tier 1 Front Page anchored on core U.S. Pet, Home, Eco, Wildlife, Lifestyle & Readiness
        niche_remaining = [
            a for a in published
            if a.get("id") not in used_ids and (a.get("sub_category") or _infer_sub_category(a)) != "world-news"
        ]
        world_remaining = [
            a for a in published
            if a.get("id") not in used_ids and (a.get("sub_category") or _infer_sub_category(a)) == "world-news"
        ]
        remaining = niche_remaining + world_remaining
        left_items = remaining[:2]
        for it in left_items:
            used_ids.add(it.get("id"))

        wire_items = [a for a in remaining if a.get("id") not in used_ids][:4]
        for it in wire_items:
            used_ids.add(it.get("id"))

        bullet_items = [a for a in remaining if a.get("id") not in used_ids][:3]
        lead_bullets_html = ""
        if bullet_items:
            lis = "".join(
                f'<li><a href="{html.escape(b["rel_url"])}">{html.escape(b["title"])}</a></li>'
                for b in bullet_items
            )
            lead_bullets_html = f'<ul class="fp-lead-bullets">{lis}</ul>'

        left_html = "".join(
            _render_newsroom_card(it, card_cls="fp-side-card") for it in left_items
        )
        wire_html = "".join(
            f"""<article class="fp-wire-item">
  <span class="fp-wire-cat">{html.escape(_topic_meta_for(it.get('sub_category') or _infer_sub_category(it))['label'])}</span>
  <h3 class="fp-wire-title"><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h3>
  <p class="fp-wire-excerpt">{html.escape(it.get('excerpt', ''))}</p>
  <div class="card-meta">{_parse_dt(it.get('published_at', '')).strftime('%b %d, %Y')}</div>
</article>"""
            for it in wire_items
        )

        frontpage_html = f"""<section class="frontpage-section" aria-label="Front Page Top Stories">
  <div class="container">
    <div class="frontpage-grid">
      <div class="fp-col-left">
        {left_html}
      </div>
      <article class="fp-col-center">
        <a class="fp-lead-media" href="{html.escape(lead['rel_url'])}">
          {_picture_img_html(lead['image_local'], lead.get('image_alt', lead['title']), eager=True)}
        </a>
        <span class="fp-badge">{html.escape(lead_topic)}</span>
        <h1 class="fp-lead-title"><a href="{html.escape(lead['rel_url'])}">{html.escape(lead['title'])}</a></h1>
        <p class="fp-lead-excerpt">{html.escape(lead.get('excerpt', ''))}</p>
        <div class="card-meta">{lead_dt.strftime('%B %d, %Y')} &middot; {lead_mins} min read</div>
        {lead_bullets_html}
      </article>
      <div class="fp-col-right" aria-label="Latest Wire Briefs">
        {wire_html}
      </div>
    </div>
  </div>
</section>"""

    # Tier 2: MORE TOP STORIES (4-col grid)
    more_top_items = [a for a in published if a.get("id") not in used_ids][:4]
    for it in more_top_items:
        used_ids.add(it.get("id"))
    more_top_html = ""
    if more_top_items:
        more_cards = "".join(_render_newsroom_card(it) for it in more_top_items)
        more_top_html = f"""<section class="mwn-band" aria-label="More Top Stories">
  <div class="container">
    <div class="mwn-section-head">
      <h2>MORE TOP STORIES</h2>
    </div>
    <div class="mag-grid-4">{more_cards}</div>
  </div>
</section>"""

    # Tier 3: FEATURED & IN-DEPTH (Full-bleed Dark #1E2A38 Band)
    featured_pool = [a for a in published if a.get("id") not in used_ids and a.get("is_evergreen")]
    if len(featured_pool) < 4:
        extras = sorted(
            [a for a in published if a.get("id") not in used_ids and a not in featured_pool],
            key=lambda x: int(x.get("word_count") or 0),
            reverse=True,
        )
        featured_pool.extend(extras)
    featured_items = featured_pool[:4]
    for it in featured_items:
        used_ids.add(it.get("id"))
    featured_dark_html = ""
    if featured_items:
        feat_cards = "".join(_render_newsroom_card(it, card_cls="mag-card mag-card--dark") for it in featured_items)
        featured_dark_html = f"""<section class="featured-dark-band" aria-label="Featured and In-Depth">
  <div class="container">
    <div class="mwn-section-head mwn-section-head--dark">
      <h2>FEATURED &amp; IN-DEPTH</h2>
    </div>
    <div class="mag-grid-4">{feat_cards}</div>
  </div>
</section>"""

    # Tier 4: Strict 4-Column Category Sections (10 channels, zero cross-category fallback)
    section_defs = [
        ("pet-alerts", "URGENT PET ALERTS &amp; RECALLS", "/pet-alerts.html", True),
        ("dogs", "DOGS: CARE, PAWS &amp; GEAR", "/dogs.html", False),
        ("cats", "CATS: INDOOR LIVING", "/cats.html", False),
        ("home-cleaning", "HOME &amp; CLEANING", "/home-cleaning.html", False),
        ("kitchen", "KITCHEN &amp; PANTRY", "/kitchen.html", False),
        ("wildlife", "WILDLIFE &amp; RESCUE", "/wildlife.html", False),
        ("eco", "ECO &amp; GREEN LIVING", "/eco-living.html", False),
        ("lifestyle", "LIFESTYLE &amp; BUDGET", "/lifestyle.html", False),
        ("readiness", "HOME READINESS", "/readiness.html", False),
        ("world-news", "WORLD &amp; U.S. BRIEFINGS", "/world-news.html", False),
    ]
    sections_html: List[str] = []
    for slug, heading, href, is_alert_band in section_defs:
        cat_items = [a for a in published if a.get("sub_category") == slug][:4]
        if not cat_items:
            continue
        cards = "".join(_render_newsroom_card(it) for it in cat_items)
        band_cls = "alerts-band" if is_alert_band else "mwn-band"
        sections_html.append(
            f"""<section class="{band_cls}" aria-label="{html.escape(re.sub(r'&amp;', '&', heading))}">
  <div class="container">
    <div class="mwn-section-head">
      <h2>{heading}</h2>
      <a class="mag-view-all" href="{href}">See all &rarr;</a>
    </div>
    <div class="mag-grid-4">{cards}</div>
  </div>
</section>"""
        )

    # Tier 5: MOST READ (1..10 Numbered 2x5 Grid)
    most_read_items = published[:10]
    most_read_html = ""
    if most_read_items:
        mr_cards = "".join(
            f"""<article class="most-read-item">
  <span class="most-read-num">{idx}</span>
  <h3 class="most-read-title"><a href="{html.escape(it['rel_url'])}">{html.escape(it['title'])}</a></h3>
</article>"""
            for idx, it in enumerate(most_read_items, start=1)
        )
        most_read_html = f"""<section class="most-read-section" aria-label="Most Read">
  <div class="container">
    <div class="mwn-section-head">
      <h2>MOST READ</h2>
    </div>
    <div class="most-read-grid">{mr_cards}</div>
  </div>
</section>"""

    # Tier 6: Editor's Tested Picks (meovant.com)
    picks_band_html = _render_editors_picks_band()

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
    website_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": BRAND_NAME,
            "url": f"{SITE_URL}/",
            "potentialAction": {
                "@type": "SearchAction",
                "target": f"{SITE_URL}/?q={{search_term_string}}",
                "query-input": "required name=search_term_string",
            },
        },
        ensure_ascii=False,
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
{hero_preload}  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
  <script type="application/ld+json">{org_ld}</script>
  <script type="application/ld+json">{website_ld}</script>
</head>
<body data-category="pet">
  {_header_html("latest")}
  {_quick_topic_pills_html("")}

  <main id="main-content">
    {frontpage_html}
    {more_top_html}
    {featured_dark_html}
    {"".join(sections_html)}
    {most_read_html}
    {picks_band_html}
    <div class="container">
      {_newsletter_block("homepage_compact")}
    </div>
  </main>

  {_footer_html()}
  <script src="{_asset_url('/assets/js/search.js')}" defer></script>
  <script src="{_asset_url('/assets/js/newsletter.js')}" defer></script>
  <script src="{_asset_url('/assets/js/support.js')}" defer></script>
  <script src="{_asset_url('/assets/js/analytics.js')}" defer></script>
  <script src="/assets/js/pwa.js" defer></script>
</body>
</html>
"""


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
        hero_html = f"""<article class="hero-feature" style="margin:28px 0 36px;">
  <a class="hero-media" href="{html.escape(lead['rel_url'])}">
    {_picture_img_html(lead['image_local'], lead.get('image_alt', lead['title']), eager=True)}
  </a>
  <div class="hero-body">
    <span class="hero-kicker">{html.escape(lead_topic)}</span>
    <h1><a href="{html.escape(lead['rel_url'])}">{html.escape(lead['title'])}</a></h1>
    <p class="hero-excerpt">{html.escape(lead.get('excerpt', ''))}</p>
    <div class="hero-meta">{lead_dt.strftime('%B %d, %Y')} &middot; {lead_mins} min read</div>
    <a class="btn-primary" href="{html.escape(lead['rel_url'])}">Read Full Dispatch &rarr;</a>
  </div>
</article>"""

    cards = (
        "".join(_render_card_html(it, card_cls="article-card") for it in grid_items)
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
    listing_preload = _hero_preload_html(lead["image_local"]) if (show_hero and items) else ""
    listing_breadcrumb_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_URL}/"},
                {"@type": "ListItem", "position": 2, "name": heading, "item": canonical_url},
            ],
        },
        ensure_ascii=False,
    )
    body_cat = "home" if active_nav in ("home", "home-cleaning", "kitchen", "eco", "lifestyle", "readiness", "world-news") else "pet"
    nl_ctx = (
        "world"
        if active_nav == "world-news"
        else (
            "home"
            if body_cat == "home"
            else ("pet-alert" if active_nav == "pet-alerts" else ("pet" if active_nav in ("dogs", "cats") else "default"))
        )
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
{listing_preload}  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
  <script type="application/ld+json">{org_ld}</script>
  <script type="application/ld+json">{listing_breadcrumb_ld}</script>
</head>
<body data-category="{body_cat}">
  {_header_html(active_nav)}
  {_quick_topic_pills_html(active_topic_slug)}

  <main id="main-content" class="container">
    {hero_html}

    <div class="listing-header">
      <{section_heading_tag}>{html.escape(heading)}</{section_heading_tag}>
      <p class="section-sub">{html.escape(subtitle)}</p>
    </div>

    <section class="articles-grid" aria-label="Published dispatches">
      {cards}
    </section>

    {_newsletter_block(nl_ctx)}
  </main>

  {_footer_html()}
  <script src="{_asset_url('/assets/js/search.js')}" defer></script>
  <script src="{_asset_url('/assets/js/newsletter.js')}" defer></script>
  <script src="{_asset_url('/assets/js/support.js')}" defer></script>
  <script src="{_asset_url('/assets/js/analytics.js')}" defer></script>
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
  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
  <script type="application/ld+json">{app_ld}</script>
  <script type="application/ld+json">{faq_ld}</script>
</head>
<body data-category="pet">
  {_header_html("tools")}
  {_quick_topic_pills_html("tools")}

  <main id="main-content" class="container">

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
  <script src="{_asset_url('/assets/js/search.js')}" defer></script>
  <script src="{_asset_url('/assets/js/newsletter.js')}" defer></script>
  <script src="{_asset_url('/assets/js/support.js')}" defer></script>
  <script src="{_asset_url('/assets/js/analytics.js')}" defer></script>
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
        ("/wildlife.html", "hourly", "0.85"),
        ("/eco-living.html", "hourly", "0.85"),
        ("/lifestyle.html", "hourly", "0.85"),
        ("/readiness.html", "hourly", "0.85"),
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


def _sync_static_pages() -> None:
    """Keep standalone static pages aligned with the current minified CSS version and footer."""
    css_href = _css_href()
    footer_markup = _footer_html()
    for fname in ("about.html", "dmca.html", "editorial-policy.html", "privacy.html"):
        fpath = BASE_DIR / fname
        if not fpath.exists():
            continue
        text = fpath.read_text(encoding="utf-8")
        updated = re.sub(
            r'href="/assets/css/style(?:\.min)?\.css(?:\?v=[^"]*)?"',
            lambda _m: f'href="{css_href}"',
            text,
        )
        updated = re.sub(
            r'<footer class="site-footer"[^>]*>.*?</footer>',
            lambda _m: footer_markup,
            updated,
            flags=re.DOTALL,
        )
        if updated != text:
            fpath.write_text(updated, encoding="utf-8")


def build_all() -> int:
    _build_minified_css()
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

    # Homepage (4-tier ELLE magazine layout: Hero + Urgent Pet Alerts + 4 Strict Clusters + Editor's Picks)
    (BASE_DIR / "index.html").write_text(
        _render_homepage(published),
        encoding="utf-8",
    )

    # Interactive Tools Hub (/tools.html)
    (BASE_DIR / "tools.html").write_text(_render_tools_page(published), encoding="utf-8")

    # 10 Strict Topic Pages (never mix articles across topics)
    for tp in TOPIC_PAGES:
        sub_items = [a for a in published if a.get("sub_category") == tp["slug"]]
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

    _sync_static_pages()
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
    print(f"[build_seo] Built {len(published)} articles, homepage, /tools.html, {len(TOPIC_PAGES)} topic pages + pet/home, sitemaps, feed.xml, and data/news.json.")
    return len(published)


if __name__ == "__main__":
    build_all()
