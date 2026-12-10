"""DMCA-Free Real Photo Engine: 4 clean stock sources (Unsplash, Pixabay, Openverse, Wikimedia Commons) + 2-round Vision QC + Pending Queue (NO Editorial Graphic fallback)."""

from __future__ import annotations

import io
import json
import os
import re
import time
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image

from config import (
    BRAND_NAME,
    DRAFT_ARTICLES_JSON,
    IMAGE_REQUESTS_JSON,
    IMAGES_DIR,
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_SIZE,
    UNSPLASH_RATE_JSON,
    USED_MEDIA_JSON,
)
from gemini_client import GeminiClient

ALLOWED_OPENVERSE_LICENSES = {"cc0", "pdm", "by", "by-sa"}
UNSPLASH_HOURLY_CAP = 45  # Strictly below 50 req/h limit
WIKIMEDIA_USER_AGENT = "CozyHomeDispatch/2.0 (https://cozyhomedispatch.com; contact@cozyhomedispatch.com)"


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


def _can_call_unsplash() -> bool:
    state = _load_json(UNSPLASH_RATE_JSON, {"window_start": 0, "count": 0})
    now = time.time()
    if now - state.get("window_start", 0) >= 3600:
        state = {"window_start": now, "count": 0}
        _save_json(UNSPLASH_RATE_JSON, state)
    return int(state.get("count", 0)) < UNSPLASH_HOURLY_CAP


def _record_unsplash_call() -> None:
    state = _load_json(UNSPLASH_RATE_JSON, {"window_start": 0, "count": 0})
    now = time.time()
    if now - state.get("window_start", 0) >= 3600:
        state = {"window_start": now, "count": 1}
    else:
        state["count"] = int(state.get("count", 0)) + 1
    _save_json(UNSPLASH_RATE_JSON, state)


def _search_unsplash(query: str, used_urls: set) -> List[Dict[str, str]]:
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key or not _can_call_unsplash():
        return []
    try:
        _record_unsplash_call()
        resp = requests.get(
            "https://api.unsplash.com/search/photos",
            params={
                "query": query,
                "orientation": "landscape",
                "per_page": 6,
                "content_filter": "high",
            },
            headers={"Authorization": f"Client-ID {access_key}"},
            timeout=15,
        )
        resp.raise_for_status()
        results = []
        for item in resp.json().get("results", []):
            raw_url = item.get("urls", {}).get("regular", "")
            if not raw_url or raw_url in used_urls:
                continue
            user = item.get("user", {})
            author_name = user.get("name") or "Unsplash Contributor"
            author_link = user.get("links", {}).get("html") or "https://unsplash.com"
            utm = "?utm_source=cozy_home_dispatch&utm_medium=referral"
            credit_html = (
                f'Photo by <a href="{author_link}{utm}" target="_blank" rel="noopener noreferrer">'
                f"{author_name}</a> on "
                f'<a href="https://unsplash.com/{utm}" target="_blank" rel="noopener noreferrer">Unsplash</a>'
            )
            results.append(
                {
                    "source": "unsplash",
                    "image_url": raw_url,
                    "download_location": item.get("links", {}).get("download_location", ""),
                    "credit_html": credit_html,
                }
            )
        return results
    except Exception:
        return []


def _trigger_unsplash_download(download_location: str) -> None:
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key or not download_location or not _can_call_unsplash():
        return
    try:
        _record_unsplash_call()
        requests.get(
            download_location,
            headers={"Authorization": f"Client-ID {access_key}"},
            timeout=10,
        )
    except Exception:
        pass


def _search_pixabay(query: str, used_urls: set) -> List[Dict[str, str]]:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": api_key,
                "q": query,
                "image_type": "photo",
                "orientation": "horizontal",
                "safesearch": "true",
                "per_page": 6,
            },
            timeout=15,
        )
        resp.raise_for_status()
        results = []
        for item in resp.json().get("hits", []):
            img_url = item.get("largeImageURL") or item.get("webformatURL") or ""
            if not img_url or img_url in used_urls:
                continue
            user = item.get("user") or "Pixabay Contributor"
            page_url = item.get("pageURL") or "https://pixabay.com"
            credit_html = (
                f'Photo by <a href="{page_url}" target="_blank" rel="noopener noreferrer">'
                f"{user}</a> via Pixabay"
            )
            results.append(
                {
                    "source": "pixabay",
                    "image_url": img_url,
                    "credit_html": credit_html,
                }
            )
        return results
    except Exception:
        return []


def _search_openverse(query: str, used_urls: set) -> List[Dict[str, str]]:
    headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
    token = os.environ.get("OPENVERSE_API_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        resp = requests.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": query,
                "license": "cc0,pdm,by,by-sa",
                "aspect_ratio": "wide",
                "page_size": 8,
                "mature": "false",
            },
            headers=headers,
            timeout=15,
        )
        resp.raise_for_status()
        results = []
        for item in resp.json().get("results", []):
            lic = (item.get("license") or "").lower().strip()
            if lic not in ALLOWED_OPENVERSE_LICENSES:
                continue
            img_url = item.get("url") or ""
            if not img_url or img_url in used_urls:
                continue
            creator = item.get("creator") or "Openverse Creator"
            source_url = item.get("foreign_landing_url") or img_url
            lic_label = lic.upper()
            credit_html = (
                f'Photo by <a href="{source_url}" target="_blank" rel="noopener noreferrer">'
                f"{creator}</a> ({lic_label}) via Openverse"
            )
            results.append(
                {
                    "source": "openverse",
                    "image_url": img_url,
                    "credit_html": credit_html,
                }
            )
        return results
    except Exception:
        return []


def _strip_tags(raw: str) -> str:
    return re.sub(r"<[^>]+>", "", unescape(raw or "")).strip()


def _search_wikimedia(query: str, used_urls: set) -> List[Dict[str, str]]:
    """Search Wikimedia Commons for clean, commercial-safe landscape photographs."""
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrlimit": "8",
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "format": "json",
            },
            headers={"User-Agent": WIKIMEDIA_USER_AGENT},
            timeout=15,
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        results: List[Dict[str, str]] = []
        for page in pages.values():
            info_list = page.get("imageinfo") or []
            if not info_list:
                continue
            info = info_list[0]
            mime = (info.get("mime") or "").lower()
            w = int(info.get("width") or 0)
            h = int(info.get("height") or 0)
            if mime not in ("image/jpeg", "image/png") or w < 800 or w < h:
                continue
            img_url = info.get("url") or ""
            if not img_url or img_url in used_urls:
                continue

            meta = info.get("extmetadata") or {}
            lic_short = _strip_tags((meta.get("LicenseShortName") or {}).get("value", "")).lower()
            if any(bad in lic_short for bad in ("nc", "nd", "fair use", "copyright", "non-free")):
                continue
            if not any(ok in lic_short for ok in ("cc", "public domain", "pd", "gfdl", "mit", "bsd")):
                continue

            artist = _strip_tags((meta.get("Artist") or {}).get("value", "")) or "Wikimedia Contributor"
            artist = artist[:60]
            desc_url = info.get("descriptionurl") or "https://commons.wikimedia.org"
            lic_label = _strip_tags((meta.get("LicenseShortName") or {}).get("value", "")) or "CC"
            credit_html = (
                f'Photo by <a href="{desc_url}" target="_blank" rel="noopener noreferrer">'
                f"{artist}</a> ({lic_label}) via Wikimedia Commons"
            )
            results.append(
                {
                    "source": "wikimedia",
                    "image_url": img_url,
                    "credit_html": credit_html,
                }
            )
        return results
    except Exception:
        return []


def _make_vision_preview(raw_bytes: bytes, max_width: int = 768) -> bytes:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80, optimize=True)
        return buf.getvalue()


def _plan_search_queries(
    gemini: GeminiClient, title: str, category: str, fallback_query: str
) -> Dict[str, List[str]]:
    """Build 2-round stock search queries: specific_queries -> broad_queries."""
    clean_fallback = (fallback_query or "").strip() or title
    broad_default = (
        "happy dog cat home kitchen natural light"
        if category == "pet"
        else "clean bright modern home kitchen living room"
    )
    default_plan = {
        "specific_queries": [clean_fallback],
        "broad_queries": [broad_default],
    }
    if not gemini.has_keys():
        return default_plan

    prompt = (
        f'You are Photo Editor for U.S. magazine "{BRAND_NAME}".\n'
        f'Article Title: "{title}"\nCategory: {category}\nSuggested Query: "{clean_fallback}"\n\n'
        "Provide clean English landscape stock-photo queries (3-5 words each, no brand names):\n"
        "- specific_queries: 2-3 queries closely matching the exact subject of the headline.\n"
        "- broad_queries: 2 broader warm U.S. household/pet context queries in case specific searches fail.\n\n"
        'Return strictly JSON: {"specific_queries": ["..."], "broad_queries": ["..."]}'
    )
    try:
        res = gemini.generate_json(prompt, max_output_tokens=1024, temperature=0.25)
        spec = [str(q).strip() for q in (res.get("specific_queries") or []) if str(q).strip()]
        broad = [str(q).strip() for q in (res.get("broad_queries") or []) if str(q).strip()]
        if clean_fallback not in spec:
            spec.insert(0, clean_fallback)
        return {
            "specific_queries": spec[:3] or [clean_fallback],
            "broad_queries": broad[:2] or [broad_default],
        }
    except Exception:
        return default_plan


def _vision_batch_two_round_audit(
    gemini: GeminiClient,
    candidates: List[Dict[str, Any]],
    title: str,
    category: str,
) -> Optional[int]:
    """Send up to 4 candidates to Gemini Vision for 2-round QC (no watermarks, no clipped faces/ears, right species)."""
    if not candidates or not gemini.has_keys():
        return None

    batch = candidates[:4]
    images_payload: List[Tuple[bytes, str]] = [(c["preview_bytes"], "image/jpeg") for c in batch]

    round1_prompt = (
        f'You are inspecting {len(batch)} candidate landscape photos (indexed 0 to {len(batch) - 1}) '
        f'for U.S. article: "{title}" (category: {category}).\n'
        "Strictly REJECT any photo that has:\n"
        "- watermarks, logos, text overlays, or borders\n"
        "- clipped/cut-off pet ears, eyes, or faces\n"
        "- wrong animal species or unrelated setting\n"
        "- blurry, dark, distorted, or distressing imagery\n\n"
        f'Pick the cleanest photo index (0..{len(batch) - 1}), or return -1 if ALL fail.\n'
        'Return strictly JSON: {"best_index": -1, "reason": "..."}'
    )
    try:
        r1 = gemini.generate_json(
            round1_prompt,
            max_output_tokens=1024,
            temperature=0.1,
            images=images_payload,
        )
        best_idx = int(r1.get("best_index", -1))
    except Exception:
        return None

    if best_idx < 0 or best_idx >= len(batch):
        return None

    chosen = batch[best_idx]
    round2_prompt = (
        f'Final editorial QC for "{BRAND_NAME}".\n'
        f'Confirm this photo genuinely fits "{title}" ({category}), has zero watermarks or text, '
        "and frames any animal or room naturally without awkward cropping.\n"
        'Return strictly JSON: {"approved": true/false, "editorial_fit_score": 1-10, "reason": "..."}'
    )
    try:
        r2 = gemini.generate_json(
            round2_prompt,
            max_output_tokens=1024,
            temperature=0.1,
            image_bytes=chosen["preview_bytes"],
            image_mime="image/jpeg",
        )
        if bool(r2.get("approved")) and int(r2.get("editorial_fit_score", 0)) >= 6:
            return best_idx
    except Exception:
        return None
    return None


def compress_to_editorial_jpeg(raw_bytes: bytes, dest_path: Path) -> Tuple[int, int]:
    """Crop/resize to exact 1200x675 and compress under 200KB."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = img.convert("RGB")
        target_w, target_h = TARGET_IMAGE_SIZE
        target_ratio = target_w / target_h
        src_w, src_h = img.size
        src_ratio = src_w / max(src_h, 1)

        if src_ratio > target_ratio:
            new_w = int(src_h * target_ratio)
            left = (src_w - new_w) // 2
            img = img.crop((left, 0, left + new_w, src_h))
        else:
            new_h = int(src_w / target_ratio)
            top = (src_h - new_h) // 2
            img = img.crop((0, top, src_w, top + new_h))

        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)

        for quality in (85, 78, 70, 62, 54, 45):
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) <= MAX_IMAGE_BYTES or quality == 45:
                dest_path.write_bytes(data)
                return target_w, target_h
    return TARGET_IMAGE_SIZE


def _collect_and_audit_round(
    queries: List[str],
    used_urls: set,
    seen_urls: set,
    title: str,
    category: str,
    gemini: GeminiClient,
) -> Optional[Dict[str, Any]]:
    raw_candidates: List[Dict[str, str]] = []
    for q in queries:
        for cand in (
            _search_unsplash(q, seen_urls)
            + _search_pixabay(q, seen_urls)
            + _search_openverse(q, seen_urls)
            + _search_wikimedia(q, seen_urls)
        ):
            u = cand["image_url"]
            if u not in seen_urls and u not in used_urls:
                seen_urls.add(u)
                raw_candidates.append(cand)

    valid_candidates: List[Dict[str, Any]] = []
    for cand in raw_candidates:
        if len(valid_candidates) >= 4:
            break
        try:
            headers = {"User-Agent": WIKIMEDIA_USER_AGENT} if cand["source"] == "wikimedia" else {}
            r = requests.get(cand["image_url"], headers=headers, timeout=20)
            r.raise_for_status()
            raw_bytes = r.content
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                w, h = probe.size
                if w < 800 or w < h:
                    continue
            valid_candidates.append(
                {
                    **cand,
                    "raw_bytes": raw_bytes,
                    "preview_bytes": _make_vision_preview(raw_bytes),
                }
            )
        except Exception:
            continue

    winner_idx = _vision_batch_two_round_audit(gemini, valid_candidates, title, category)
    if winner_idx is not None:
        return valid_candidates[winner_idx]
    return None


def fetch_and_prepare_image(
    query: str,
    title: str,
    category: str,
    slug_hash: str,
    gemini: Optional[GeminiClient] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Run 2-round real photo search (specific -> broad) across 4 clean stock sources + Vision QC.

    Returns (local_web_path, media_credit_html) on approval, or (None, None) when rejected.
    Never generates Editorial Graphic text cards.
    """
    gemini = gemini or GeminiClient()
    if not gemini.has_keys():
        return None, None

    used_list: List[str] = _load_json(USED_MEDIA_JSON, [])
    used_urls = set(used_list)
    seen_urls = set(used_urls)

    plan = _plan_search_queries(gemini, title, category, query)

    winner = _collect_and_audit_round(
        plan["specific_queries"], used_urls, seen_urls, title, category, gemini
    )
    if winner is None:
        winner = _collect_and_audit_round(
            plan["broad_queries"], used_urls, seen_urls, title, category, gemini
        )

    if winner is None:
        return None, None

    if winner["source"] == "unsplash" and winner.get("download_location"):
        _trigger_unsplash_download(winner["download_location"])

    dest_name = f"{slug_hash}.jpg"
    dest_path = IMAGES_DIR / dest_name
    compress_to_editorial_jpeg(winner["raw_bytes"], dest_path)

    used_list.append(winner["image_url"])
    _save_json(USED_MEDIA_JSON, used_list[-5000:])
    return f"/assets/images/{dest_name}", winner["credit_html"]


def queue_pending_image_request(
    article_draft: Dict[str, Any],
    suggested_queries: List[str],
    reason: str = "no_stock_passed_vision_qc",
) -> None:
    """Persist unpublished article into draft_articles.json and queue pending request in image_requests.json."""
    article_id = str(article_draft.get("id") or "")
    if not article_id:
        return

    drafts: List[Dict[str, Any]] = _load_json(DRAFT_ARTICLES_JSON, [])
    article_draft["status"] = "pending_image"
    drafts = [d for d in drafts if d.get("id") != article_id]
    drafts.insert(0, article_draft)
    _save_json(DRAFT_ARTICLES_JSON, drafts)

    requests_list: List[Dict[str, Any]] = _load_json(IMAGE_REQUESTS_JSON, [])
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean_queries = [str(q).strip() for q in suggested_queries if str(q).strip()]
    req_entry = {
        "article_id": article_id,
        "slug": article_draft.get("slug", ""),
        "hash6": article_draft.get("hash6", ""),
        "title": article_draft.get("title", ""),
        "category": article_draft.get("category", "pet"),
        "suggested_queries": clean_queries[:4],
        "status": "pending",
        "reason": reason,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    requests_list = [r for r in requests_list if r.get("article_id") != article_id]
    requests_list.insert(0, req_entry)
    _save_json(IMAGE_REQUESTS_JSON, requests_list)
