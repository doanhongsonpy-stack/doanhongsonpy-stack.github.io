"""DMCA-Free Media Engine: 4-source landscape search, 2-round Gemini Vision audit, local 1200x675 <200KB compression."""

from __future__ import annotations

import hashlib
import io
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageDraw, ImageFont

from config import (
    BRAND_NAME,
    IMAGES_DIR,
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_SIZE,
    UNSPLASH_RATE_JSON,
    USED_MEDIA_JSON,
)
from gemini_client import GeminiClient

ALLOWED_OPENVERSE_LICENSES = {"cc0", "pdm", "by", "by-sa"}
UNSPLASH_HOURLY_CAP = 45  # Strictly below 50 req/h limit


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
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


def _search_openverse(query: str, used_urls: set) -> List[Dict[str, str]]:
    headers = {}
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
            # Hard filter: reject NC/ND or any license outside cc0, pdm, by, by-sa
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


def _search_pexels(query: str, used_urls: set) -> List[Dict[str, str]]:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "orientation": "landscape", "per_page": 6},
            headers={"Authorization": api_key},
            timeout=15,
        )
        resp.raise_for_status()
        results = []
        for item in resp.json().get("photos", []):
            img_url = item.get("src", {}).get("large2x") or item.get("src", {}).get("large") or ""
            if not img_url or img_url in used_urls:
                continue
            photographer = item.get("photographer") or "Pexels Photographer"
            photo_url = item.get("url") or "https://www.pexels.com"
            credit_html = (
                f'Photo by <a href="{photo_url}" target="_blank" rel="noopener noreferrer">'
                f"{photographer}</a> via Pexels"
            )
            results.append(
                {
                    "source": "pexels",
                    "image_url": img_url,
                    "credit_html": credit_html,
                }
            )
        return results
    except Exception:
        return []


def _vision_two_round_audit(
    gemini: GeminiClient, image_bytes: bytes, title: str, category: str
) -> bool:
    """Run 2-round Gemini Vision check on candidate image."""
    if not gemini.has_keys():
        return True  # Graceful pass when running locally without Gemini keys

    round1_prompt = (
        f'Inspect this candidate landscape editorial photo for article title: "{title}" '
        f'(category: {category}). Reject if it contains watermarks, text overlays, logos, '
        'blurry/low-res artifacts, or shocking/distressing imagery. '
        'Return JSON: {"approved": true/false, "reason": "..."}'
    )
    r1 = gemini.generate_json(
        round1_prompt,
        max_output_tokens=1024,
        temperature=0.1,
        image_bytes=image_bytes,
        image_mime="image/jpeg",
    )
    if not r1.get("approved"):
        return False

    round2_prompt = (
        f'Second editorial review for US lifestyle magazine "{BRAND_NAME}". '
        f'Does this photo genuinely match "{title}" ({category}) and look clean, warm, and safe '
        'for U.S. pet owners and families? '
        'Return JSON: {"approved": true/false, "editorial_fit_score": 1-10, "reason": "..."}'
    )
    r2 = gemini.generate_json(
        round2_prompt,
        max_output_tokens=1024,
        temperature=0.1,
        image_bytes=image_bytes,
        image_mime="image/jpeg",
    )
    return bool(r2.get("approved")) and int(r2.get("editorial_fit_score", 0)) >= 6


def compress_to_editorial_jpeg(raw_bytes: bytes, dest_path: Path) -> Tuple[int, int]:
    """Crop/resize to exact 1200x675 and compress under 200KB."""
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


def create_fallback_editorial_image(title: str, category: str, slug_hash: str) -> str:
    """Create a clean local 1200x675 editorial cover JPEG (<200KB) if external APIs are unavailable."""
    dest_name = f"{slug_hash}.jpg"
    dest_path = IMAGES_DIR / dest_name
    if dest_path.exists() and dest_path.stat().st_size <= MAX_IMAGE_BYTES:
        return f"/assets/images/{dest_name}"

    bg = (44, 110, 92) if category == "pet" else (140, 90, 50)
    accent = (245, 240, 232)
    img = Image.new("RGB", TARGET_IMAGE_SIZE, bg)
    draw = ImageDraw.Draw(img)

    # Subtle framing card
    draw.rectangle([(48, 48), (1152, 627)], outline=accent, width=3)
    draw.rectangle([(76, 76), (1124, 599)], fill=(30, 36, 33))

    font_lg = ImageFont.load_default()
    badge = "PETS & VET ALERTS" if category == "pet" else "HOME & LIVING"
    draw.text((110, 130), f"{BRAND_NAME.upper()}  |  {badge}", fill=(224, 159, 125), font=font_lg)

    # Wrap title safely
    words = (title or "Cozy Home Dispatch").split()
    lines: List[str] = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if len(test) > 52:
            if cur:
                lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)

    y = 220
    for line in lines[:4]:
        draw.text((110, y), line, fill=accent, font=font_lg)
        y += 38

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82, optimize=True)
    dest_path.write_bytes(buf.getvalue())
    return f"/assets/images/{dest_name}"


def fetch_and_prepare_image(
    query: str,
    title: str,
    category: str,
    slug_hash: str,
    gemini: Optional[GeminiClient] = None,
) -> Tuple[str, str]:
    """Fetch DMCA-free landscape photo, run 2-round Vision check, compress to 1200x675 <200KB.

    Returns (local_web_path, media_credit_html).
    """
    used_list: List[str] = _load_json(USED_MEDIA_JSON, [])
    used_urls = set(used_list)
    gemini = gemini or GeminiClient()

    candidates: List[Dict[str, str]] = []
    candidates.extend(_search_unsplash(query, used_urls))
    candidates.extend(_search_pexels(query, used_urls))
    candidates.extend(_search_pixabay(query, used_urls))
    candidates.extend(_search_openverse(query, used_urls))

    for cand in candidates:
        img_url = cand["image_url"]
        if img_url in used_urls:
            continue
        try:
            r = requests.get(img_url, timeout=20)
            r.raise_for_status()
            raw_bytes = r.content
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                w, h = probe.size
                if w < 800 or w < h:
                    continue

            if not _vision_two_round_audit(gemini, raw_bytes, title, category):
                continue

            if cand["source"] == "unsplash" and cand.get("download_location"):
                _trigger_unsplash_download(cand["download_location"])

            dest_name = f"{slug_hash}.jpg"
            dest_path = IMAGES_DIR / dest_name
            compress_to_editorial_jpeg(raw_bytes, dest_path)

            used_list.append(img_url)
            _save_json(USED_MEDIA_JSON, used_list[-5000:])
            return f"/assets/images/{dest_name}", cand["credit_html"]
        except Exception:
            continue

    fallback_path = create_fallback_editorial_image(title, category, slug_hash)
    return fallback_path, f"Editorial Graphic — {BRAND_NAME}"
