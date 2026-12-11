"""DMCA-Free Real Photo Engine: 4 clean stock sources (Unsplash, Pixabay, Openverse, Wikimedia Commons) + 2-round Vision QC + Pending Queue (NO Editorial Graphic fallback)."""

from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image

from config import (
    BRAND_NAME,
    CONTACT_EMAIL,
    DRAFT_ARTICLES_JSON,
    IMAGE_REQUESTS_JSON,
    IMAGES_DIR,
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_SIZE,
    UNSPLASH_RATE_JSON,
    USED_MEDIA_HISTORY_JSON,
    USED_MEDIA_JSON,
)
from gemini_client import GeminiClient

ALLOWED_OPENVERSE_LICENSES = {"cc0", "pdm", "by", "by-sa"}
UNSPLASH_HOURLY_CAP = 45  # Strictly below 50 req/h limit
DEDUP_WINDOW_DAYS = 21
DHASH_MAX_HAMMING = 6
WIKIMEDIA_USER_AGENT = f"CozyHomeDispatch/2.0 (https://cozyhomedispatch.com; {CONTACT_EMAIL})"

HF_FLUX_MODEL = "black-forest-labs/FLUX.1-schnell"
HF_ENDPOINTS = (
    f"https://router.huggingface.co/hf-inference/models/{HF_FLUX_MODEL}",
    f"https://api-inference.huggingface.co/models/{HF_FLUX_MODEL}",
)

ABSTRACT_AI_ALLOWED_KEYWORDS = (
    "pet insurance",
    "insurance",
    "rental law",
    "tenant law",
    "renter rights",
    "landlord",
    "lease",
    "hoa",
    "renovation budget",
    "remodel budget",
    "home budget",
    "budgeting",
    "cost breakdown",
    "vet bill",
    "financing",
    "legal",
    "liability",
    "warranty",
    "tax deduction",
    "policy comparison",
)

CONCRETE_REAL_PHOTO_KEYWORDS = (
    "dog",
    "dogs",
    "puppy",
    "canine",
    "cat",
    "cats",
    "kitten",
    "feline",
    "paw",
    "fur",
    "litter",
    "sofa",
    "couch",
    "rug",
    "carpet",
    "floor",
    "hardwood",
    "furniture",
    "kitchen",
    "pantry",
    "fridge",
    "refrigerator",
    "counter",
    "sink",
    "dishwasher",
    "washer",
    "dryer",
    "vacuum",
    "appliance",
    "plant",
    "plants",
    "houseplant",
    "garden",
    "lawn",
    "backyard",
    "cleaning",
    "towel",
    "blanket",
)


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


def _compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def _compute_dhash64(raw_bytes: bytes) -> str:
    """Compute a 64-bit difference hash (dHash) returned as a 16-char hex string."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(gray.getdata())
    bits = 0
    for row in range(8):
        row_start = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if pixels[row_start + col] > pixels[row_start + col + 1] else 0)
    return f"{bits:016x}"


def _dhash_hamming(h1: str, h2: str) -> int:
    if not h1 or not h2:
        return 64
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except Exception:
        return 64


def _parse_utc_iso(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load_recent_media_history(
    window_days: int = DEDUP_WINDOW_DAYS,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    raw = _load_json(USED_MEDIA_HISTORY_JSON, [])
    entries: List[Dict[str, Any]] = [e for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    active: List[Dict[str, Any]] = []
    for entry in entries:
        dt = _parse_utc_iso(entry.get("used_at", ""))
        if dt is None or dt >= cutoff:
            active.append(entry)
    return entries, active


def _is_duplicate_media(
    url: str,
    sha256_hex: Optional[str],
    dhash_hex: Optional[str],
    active_entries: List[Dict[str, Any]],
    legacy_urls: Optional[set] = None,
) -> Optional[str]:
    if url and legacy_urls and url in legacy_urls:
        return "legacy_url"
    for entry in active_entries:
        if url and entry.get("url") == url:
            return "url"
        if sha256_hex and entry.get("sha256") == sha256_hex:
            return "sha256"
        existing_dhash = entry.get("dhash")
        if dhash_hex and existing_dhash:
            dist = _dhash_hamming(dhash_hex, existing_dhash)
            if dist <= DHASH_MAX_HAMMING:
                return f"dhash(dist={dist})"
    return None


def _record_media_history(
    all_entries: List[Dict[str, Any]],
    url: str,
    sha256_hex: str,
    dhash_hex: str,
    source: str,
    slug_hash: str,
) -> None:
    all_entries.append(
        {
            "url": url,
            "sha256": sha256_hex,
            "dhash": dhash_hex,
            "source": source,
            "slug_hash": slug_hash,
            "used_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    _save_json(USED_MEDIA_HISTORY_JSON, all_entries[-5000:])
    if url and not url.startswith("ai://"):
        used_list: List[str] = _load_json(USED_MEDIA_JSON, [])
        if url not in used_list:
            used_list.append(url)
            _save_json(USED_MEDIA_JSON, used_list[-5000:])


def _format_tasl_credit(
    title: str,
    author: str,
    source_name: str,
    source_url: str,
    license_name: str,
    license_url: str = "",
) -> str:
    safe_title = html.escape((title or "Untitled Photo").strip()[:90])
    safe_author = html.escape((author or "Unknown Creator").strip()[:70])
    safe_source = html.escape(source_name)
    safe_source_url = html.escape(source_url or "#")
    safe_lic = html.escape(license_name)
    if license_url:
        lic_part = (
            f'<a href="{html.escape(license_url)}" target="_blank" '
            f'rel="noopener noreferrer">{safe_lic}</a>'
        )
    else:
        lic_part = safe_lic
    return (
        f'"{safe_title}" by {safe_author} &middot; '
        f'<a href="{safe_source_url}" target="_blank" rel="noopener noreferrer">{safe_source}</a> '
        f"({lic_part})"
    )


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
            timeout=8,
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
            photo_title = item.get("title") or query
            source_url = item.get("foreign_landing_url") or img_url
            lic_url = item.get("license_url") or f"https://creativecommons.org/licenses/{lic}/4.0/"
            credit_html = _format_tasl_credit(
                title=photo_title,
                author=creator,
                source_name="Openverse",
                source_url=source_url,
                license_name=lic.upper(),
                license_url=lic_url,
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
            lic_short = _strip_tags((meta.get("LicenseShortName") or {}).get("value", ""))
            lic_lower = lic_short.lower()
            if not lic_lower:
                continue
            if any(bad in lic_lower for bad in ("nc", "nd", "non-commercial", "noncommercial", "noderiv", "fair use", "copyright", "non-free")):
                continue
            if not any(ok in lic_lower for ok in ("cc0", "cc-by", "cc by", "public domain", "pd")):
                continue

            raw_title = _strip_tags((meta.get("ObjectName") or {}).get("value", "")) or _strip_tags(
                page.get("title", "").replace("File:", "")
            )
            raw_title = re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", raw_title).strip() or query
            artist = _strip_tags((meta.get("Artist") or {}).get("value", "")) or "Wikimedia Contributor"
            desc_url = info.get("descriptionurl") or "https://commons.wikimedia.org"
            lic_url = _strip_tags((meta.get("LicenseUrl") or {}).get("value", ""))
            credit_html = _format_tasl_credit(
                title=raw_title,
                author=artist,
                source_name="Wikimedia Commons",
                source_url=desc_url,
                license_name=lic_short or "CC",
                license_url=lic_url,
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
        else (
            "city skyline international diplomacy landmark"
            if category == "world"
            else "clean bright modern home kitchen living room"
        )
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
                try:
                    webp_buf = io.BytesIO()
                    img.save(webp_buf, format="WEBP", quality=80, method=6)
                    dest_path.with_suffix(".webp").write_bytes(webp_buf.getvalue())
                except Exception:
                    pass
                return target_w, target_h
    return TARGET_IMAGE_SIZE


def _is_abstract_ai_eligible(title: str, category: str, query: str = "") -> bool:
    """Allow AI illustration ONLY for abstract non-physical topics (insurance, rental law, budget)."""
    text = f"{title} {query}".lower()
    if not any(kw in text for kw in ABSTRACT_AI_ALLOWED_KEYWORDS):
        return False
    strict_abstract = any(
        kw in text
        for kw in (
            "insurance",
            "rental law",
            "tenant law",
            "renter rights",
            "landlord",
            "lease",
            "hoa",
            "budget",
            "cost breakdown",
            "financing",
            "tax deduction",
            "liability",
            "policy comparison",
        )
    )
    if strict_abstract:
        return True
    return not any(kw in text for kw in CONCRETE_REAL_PHOTO_KEYWORDS)


def _generate_hf_flux_image(
    title: str, category: str, ai_prompt: str, slug_hash: str
) -> Optional[Tuple[str, str]]:
    hf_token = os.environ.get("HF_TOKEN", "").strip()
    if not hf_token:
        return None
    anti_plastic_prompt = (
        f"{ai_prompt}. Clean flat-editorial magazine illustration for U.S. home & pet publication, "
        "warm cream and navy palette, NO text, NO letters, NO labels, NO watermarks, NO logos."
    )
    headers = {"Authorization": f"Bearer {hf_token}", "Accept": "image/jpeg"}
    payload = {"inputs": anti_plastic_prompt[:900], "parameters": {"width": 1200, "height": 672, "num_inference_steps": 4}}
    for endpoint in HF_ENDPOINTS:
        try:
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
            if resp.status_code in (404, 410):
                continue
            if resp.status_code == 503:
                time.sleep(3)
                resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
            resp.raise_for_status()
            if "image" not in resp.headers.get("content-type", "").lower() and len(resp.content) < 5000:
                continue
            dest_name = f"{slug_hash}.jpg"
            dest_path = IMAGES_DIR / dest_name
            compress_to_editorial_jpeg(resp.content, dest_path)
            return f"/assets/images/{dest_name}", f"Editorial Illustration — {BRAND_NAME}"
        except Exception:
            continue
    return None


def _collect_and_audit_round(
    queries: List[str],
    active_entries: List[Dict[str, Any]],
    legacy_urls: set,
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
            + _search_pexels(q, seen_urls)
            + _search_openverse(q, seen_urls)
            + _search_wikimedia(q, seen_urls)
        ):
            u = cand["image_url"]
            if u not in seen_urls and _is_duplicate_media(u, None, None, active_entries, legacy_urls) is None:
                seen_urls.add(u)
                raw_candidates.append(cand)

    valid_candidates: List[Dict[str, Any]] = []
    for cand in raw_candidates:
        if len(valid_candidates) >= 4:
            break
        u = cand["image_url"]
        try:
            headers = {"User-Agent": WIKIMEDIA_USER_AGENT} if cand["source"] == "wikimedia" else {}
            r = requests.get(u, headers=headers, timeout=15)
            r.raise_for_status()
            raw_bytes = r.content
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                w, h = probe.size
                if w < 800 or w < h:
                    continue
            sha256_hex = _compute_sha256(raw_bytes)
            dhash_hex = _compute_dhash64(raw_bytes)
            dup_reason = _is_duplicate_media(u, sha256_hex, dhash_hex, active_entries, legacy_urls)
            if dup_reason is not None:
                print(f"[media_engine] Blocked duplicate ({dup_reason}): {u}")
                continue
            if any(
                c["sha256"] == sha256_hex or _dhash_hamming(dhash_hex, c["dhash"]) <= DHASH_MAX_HAMMING
                for c in valid_candidates
            ):
                continue
            valid_candidates.append(
                {
                    **cand,
                    "raw_bytes": raw_bytes,
                    "sha256": sha256_hex,
                    "dhash": dhash_hex,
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
    """Run 2-round real photo search (specific -> broad) across clean stock sources + 3-layer 21-day dedup + Vision QC.

    Hard rule: 100% real photos for dogs, cats, furniture, appliances, plants.
    AI illustration (HF_TOKEN) is allowed ONLY for abstract topics when both real-photo rounds fail.
    Otherwise returns (None, None) so caller queues pending_image without generating Editorial Graphic cards.
    """
    gemini = gemini or GeminiClient()
    if not gemini.has_keys():
        return None, None

    all_entries, active_entries = _load_recent_media_history(DEDUP_WINDOW_DAYS)
    legacy_urls = set(_load_json(USED_MEDIA_JSON, []))
    seen_urls = legacy_urls | {e.get("url", "") for e in active_entries if e.get("url")}

    plan = _plan_search_queries(gemini, title, category, query)

    winner = _collect_and_audit_round(
        plan["specific_queries"], active_entries, legacy_urls, seen_urls, title, category, gemini
    )
    if winner is None:
        winner = _collect_and_audit_round(
            plan["broad_queries"], active_entries, legacy_urls, seen_urls, title, category, gemini
        )

    if winner is not None:
        if winner["source"] == "unsplash" and winner.get("download_location"):
            _trigger_unsplash_download(winner["download_location"])

        dest_name = f"{slug_hash}.jpg"
        dest_path = IMAGES_DIR / dest_name
        compress_to_editorial_jpeg(winner["raw_bytes"], dest_path)

        _record_media_history(
            all_entries=all_entries,
            url=winner["image_url"],
            sha256_hex=winner["sha256"],
            dhash_hex=winner["dhash"],
            source=winner["source"],
            slug_hash=slug_hash,
        )
        return f"/assets/images/{dest_name}", winner["credit_html"]

    if _is_abstract_ai_eligible(title, category, query):
        ai_res = _generate_hf_flux_image(
            title, category, f"Editorial concept illustration for {title}", slug_hash
        )
        if ai_res is not None:
            local_web_path, credit_html = ai_res
            dest_bytes = (IMAGES_DIR / f"{slug_hash}.jpg").read_bytes()
            _record_media_history(
                all_entries=all_entries,
                url=f"ai://hf-flux/{slug_hash}",
                sha256_hex=_compute_sha256(dest_bytes),
                dhash_hex=_compute_dhash64(dest_bytes),
                source="hf_flux_abstract",
                slug_hash=slug_hash,
            )
            return local_web_path, credit_html

    return None, None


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
