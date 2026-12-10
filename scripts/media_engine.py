"""DMCA-Free Media Engine V2.0: Route planner, 4-source stock + batch 4-image Vision audit, FLUX.1-schnell AI fallback, 1200x675 <200KB."""

from __future__ import annotations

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
    FONTS_DIR,
    IMAGES_DIR,
    MAX_IMAGE_BYTES,
    TARGET_IMAGE_SIZE,
    UNSPLASH_RATE_JSON,
    USED_MEDIA_JSON,
)
from gemini_client import GeminiClient

ALLOWED_OPENVERSE_LICENSES = {"cc0", "pdm", "by", "by-sa"}
UNSPLASH_HOURLY_CAP = 45  # Strictly below 50 req/h limit

# Brand palette: Navy #1E2A38, Terracotta #C85A32, Cream #FAF6F0
NAVY = (30, 42, 56)
TERRACOTTA = (200, 90, 50)
CREAM = (250, 246, 240)

HF_FLUX_MODEL = "black-forest-labs/FLUX.1-schnell"
HF_ENDPOINTS = (
    f"https://router.huggingface.co/hf-inference/models/{HF_FLUX_MODEL}",
    f"https://api-inference.huggingface.co/models/{HF_FLUX_MODEL}",
)

FONT_CANDIDATES: Dict[str, List[str]] = {
    "serif": [
        str(FONTS_DIR / "Merriweather-Bold.ttf"),
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "C:/Windows/Fonts/georgiab.ttf",
        "C:/Windows/Fonts/timesbd.ttf",
    ],
    "sans": [
        str(FONTS_DIR / "Inter-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
    ],
}


def _load_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES.get(style, FONT_CANDIDATES["sans"]):
        p = Path(path)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    raise RuntimeError(f"No valid TrueType font found for style '{style}'. Check assets/fonts/.")


def _wrap_text_px(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    max_lines: int = 4,
) -> List[str]:
    words = (text or "").strip().split()
    if not words:
        return []
    lines: List[str] = []
    cur = ""
    for word in words:
        candidate = f"{cur} {word}".strip() if cur else word
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    return lines
            cur = word
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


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


def _make_vision_preview(raw_bytes: bytes, max_width: int = 768) -> bytes:
    """Downscale candidate image into a compact JPEG for fast Gemini Vision batch auditing."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80, optimize=True)
        return buf.getvalue()


def _plan_media_route(
    gemini: GeminiClient, title: str, category: str, fallback_query: str
) -> Dict[str, Any]:
    """Step 1: Classify stock_photo vs ai_illustration and build 2-3 English search queries."""
    default_plan: Dict[str, Any] = {
        "route": "stock_photo",
        "queries": [q for q in (fallback_query, title) if q][:3],
        "ai_prompt": (
            f"Candid editorial photograph for a U.S. {category} lifestyle magazine article about {title}, "
            "natural window daylight, realistic textures, 35mm documentary photography, no text, no logos."
        ),
    }
    if not gemini.has_keys():
        return default_plan

    prompt = (
        f'You are Photo Editor for U.S. magazine "{BRAND_NAME}".\n'
        f'Article Title: "{title}"\nCategory: {category}\nSuggested Query: "{fallback_query}"\n\n'
        "Decide the best visual route:\n"
        '- "stock_photo": standard real-life pet, dog, cat, kitchen, cleaning, or home scene easy to find on stock sites.\n'
        '- "ai_illustration": niche specific concepts (recall lot-code checks, multi-item comparisons, toxin hazards, specific step-by-step scenes) where generic stock photos look off-topic.\n'
        "Also generate 2-3 concise English landscape stock-photo search queries (3-5 words each, no brand names) "
        "AND a natural-light documentary photo prompt (no text, no watermarks, no plastic CGI gloss).\n\n"
        'Return strictly JSON: {"route": "stock_photo" | "ai_illustration", "queries": ["..."], "ai_prompt": "..."}'
    )
    try:
        res = gemini.generate_json(prompt, max_output_tokens=1024, temperature=0.25)
        route = str(res.get("route", "stock_photo")).strip().lower()
        if route not in ("stock_photo", "ai_illustration"):
            route = "stock_photo"
        queries = [str(q).strip() for q in (res.get("queries") or []) if str(q).strip()]
        if fallback_query and fallback_query not in queries:
            queries.append(fallback_query)
        ai_prompt = str(res.get("ai_prompt") or default_plan["ai_prompt"]).strip()
        return {"route": route, "queries": queries[:3] or [fallback_query], "ai_prompt": ai_prompt}
    except Exception:
        return default_plan


def _vision_batch_two_round_audit(
    gemini: GeminiClient,
    candidates: List[Dict[str, Any]],
    title: str,
    category: str,
) -> Optional[int]:
    """Step 2: Send up to 4 candidates at once for Round 1 selection, then Round 2 final fit check.

    Returns winning index in `candidates`, or None if all candidates fail (-1).
    """
    if not candidates:
        return None
    if not gemini.has_keys():
        return 0  # Graceful pass when running locally without Gemini keys

    batch = candidates[:4]
    images_payload: List[Tuple[bytes, str]] = []
    for cand in batch:
        images_payload.append((cand["preview_bytes"], "image/jpeg"))

    round1_prompt = (
        f'You are reviewing {len(batch)} candidate landscape photos (indexed 0 to {len(batch) - 1} in order) '
        f'for U.S. lifestyle article: "{title}" (category: {category}).\n'
        "Reject ANY photo with watermarks, text overlays, logos, blurry/low-res artifacts, distorted hands/animals, "
        "or distressing/shocking imagery, OR photos unrelated to the headline.\n"
        f'Pick the single cleanest, sharpest photo index (0..{len(batch) - 1}), or return -1 if ALL fail.\n'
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
        f'Second editorial review for U.S. lifestyle magazine "{BRAND_NAME}".\n'
        f'Does this selected photo genuinely match "{title}" ({category}) and look clean, warm, natural, '
        "and safe for U.S. pet owners and families?\n"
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


def _generate_hf_flux_image(
    title: str, category: str, ai_prompt: str, slug_hash: str
) -> Optional[Tuple[str, str]]:
    """Step 3: Generate natural-light editorial photo via Hugging Face FLUX.1-schnell."""
    hf_token = os.environ.get("HF_TOKEN", "").strip()
    if not hf_token:
        return None

    anti_plastic_prompt = (
        f"{ai_prompt}. Authentic editorial lifestyle photography for a trusted U.S. home & pet magazine, "
        "soft natural window light, candid real-home setting, subtle film grain, 35mm lens depth of field, "
        "sharp focus, strictly NO text, NO letters, NO labels, NO watermarks, NO logos, NO glossy CGI or plastic skin."
    )
    headers = {
        "Authorization": f"Bearer {hf_token}",
        "Accept": "image/jpeg",
    }
    payload = {
        "inputs": anti_plastic_prompt[:900],
        "parameters": {"width": 1200, "height": 672, "num_inference_steps": 4},
    }

    raw_bytes: Optional[bytes] = None
    for endpoint in HF_ENDPOINTS:
        try:
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
            if resp.status_code in (404, 410):
                continue
            if resp.status_code == 503:
                time.sleep(3)
                resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            if "image" not in ctype and len(resp.content) < 5000:
                continue
            raw_bytes = resp.content
            break
        except Exception as exc:
            print(f"[media_engine] HF FLUX endpoint error ({endpoint}): {exc}")
            continue

    if not raw_bytes:
        return None

    try:
        dest_name = f"{slug_hash}.jpg"
        dest_path = IMAGES_DIR / dest_name
        compress_to_editorial_jpeg(raw_bytes, dest_path)
        return f"/assets/images/{dest_name}", f"AI Editorial Photo — {BRAND_NAME}"
    except Exception as exc:
        print(f"[media_engine] HF FLUX image save failed: {exc}")
        return None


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
    """Create a clean local 1200x675 editorial cover JPEG (<200KB) using TrueType brand fonts."""
    dest_name = f"{slug_hash}.jpg"
    dest_path = IMAGES_DIR / dest_name

    img = Image.new("RGB", TARGET_IMAGE_SIZE, NAVY)
    draw = ImageDraw.Draw(img)

    # Editorial card framing in Navy #1E2A38, Terracotta #C85A32, Cream #FAF6F0
    draw.rectangle([(36, 36), (1164, 639)], outline=TERRACOTTA, width=4)
    draw.rectangle([(56, 56), (1144, 619)], fill=CREAM)
    draw.rectangle([(56, 56), (76, 619)], fill=TERRACOTTA)

    badge_font = _load_font("sans", 26)
    badge = "PETS & VET ALERTS" if category == "pet" else "HOME & LIVING"
    badge_text = f"{BRAND_NAME.upper()}  •  {badge}"
    b_box = draw.textbbox((0, 0), badge_text, font=badge_font)
    pill_w = (b_box[2] - b_box[0]) + 40
    draw.rounded_rectangle([(118, 108), (118 + pill_w, 158)], radius=10, fill=NAVY)
    draw.text((138, 120), badge_text, fill=CREAM, font=badge_font)

    title_font = _load_font("serif", 54)
    max_text_w = 960
    lines = _wrap_text_px(draw, title or BRAND_NAME, title_font, max_text_w, max_lines=4)
    line_box = draw.textbbox((0, 0), "Ag", font=title_font)
    line_step = (line_box[3] - line_box[1]) + 16

    y = 206
    for line in lines:
        draw.text((118, y), line, fill=NAVY, font=title_font)
        y += line_step

    footer_font = _load_font("sans", 24)
    draw.line([(118, 534), (1096, 534)], fill=TERRACOTTA, width=2)
    draw.text((118, 554), "COZYHOMEDISPATCH.COM  |  TRUSTED U.S. PET & HOME GUIDANCE", fill=TERRACOTTA, font=footer_font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86, optimize=True)
    dest_path.write_bytes(buf.getvalue())
    return f"/assets/images/{dest_name}"


def fetch_and_prepare_image(
    query: str,
    title: str,
    category: str,
    slug_hash: str,
    gemini: Optional[GeminiClient] = None,
) -> Tuple[str, str]:
    """V2.0 3-step media pipeline: route planner -> 4-source stock + batch Vision -> FLUX AI -> TTF fallback.

    Returns (local_web_path, media_credit_html).
    """
    used_list: List[str] = _load_json(USED_MEDIA_JSON, [])
    used_urls = set(used_list)
    gemini = gemini or GeminiClient()

    # Step 1: Route & query planner
    plan = _plan_media_route(gemini, title, category, query)
    route = plan["route"]
    queries = plan["queries"]
    ai_prompt = plan["ai_prompt"]

    # Step 2: Stock search across 4 DMCA-safe sources + batch 4-candidate Vision audit
    if route == "stock_photo":
        raw_candidates: List[Dict[str, str]] = []
        seen_urls = set(used_urls)
        for q in queries:
            for cand in (
                _search_unsplash(q, seen_urls)
                + _search_pexels(q, seen_urls)
                + _search_pixabay(q, seen_urls)
                + _search_openverse(q, seen_urls)
            ):
                u = cand["image_url"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    raw_candidates.append(cand)

        valid_candidates: List[Dict[str, Any]] = []
        for cand in raw_candidates:
            if len(valid_candidates) >= 4:
                break
            try:
                r = requests.get(cand["image_url"], timeout=20)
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
            winner = valid_candidates[winner_idx]
            if winner["source"] == "unsplash" and winner.get("download_location"):
                _trigger_unsplash_download(winner["download_location"])

            dest_name = f"{slug_hash}.jpg"
            dest_path = IMAGES_DIR / dest_name
            compress_to_editorial_jpeg(winner["raw_bytes"], dest_path)

            used_list.append(winner["image_url"])
            _save_json(USED_MEDIA_JSON, used_list[-5000:])
            return f"/assets/images/{dest_name}", winner["credit_html"]

    # Step 3: Hugging Face FLUX.1-schnell AI editorial illustration fallback
    ai_result = _generate_hf_flux_image(title, category, ai_prompt, slug_hash)
    if ai_result is not None:
        return ai_result

    # Last-resort local graphic fallback (TrueType fonts + brand colors)
    fallback_path = create_fallback_editorial_image(title, category, slug_hash)
    return fallback_path, f"Editorial Graphic — {BRAND_NAME}"
