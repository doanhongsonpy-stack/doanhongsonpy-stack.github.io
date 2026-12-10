"""Central configuration for Cozy Home Dispatch (Repo 1)."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
FONTS_DIR = ASSETS_DIR / "fonts"
ARTICLES_DIR = BASE_DIR / "articles"

BRAND_NAME = os.environ.get("BRAND_NAME", "Cozy Home Dispatch")
DOMAIN = os.environ.get("DOMAIN", "cozyhomedispatch.com")
SITE_URL = os.environ.get("SITE_URL", f"https://{DOMAIN}").rstrip("/")
STORE_URL = os.environ.get("STORE_URL", "https://meovant.com").rstrip("/")
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "contact@cozyhomedispatch.com")
GITHUB_USERNAME = os.environ.get("GITHUB_USERNAME", "doanhongsonpy-stack")

ARTICLES_JSON = DATA_DIR / "articles.json"
DRAFT_ARTICLES_JSON = DATA_DIR / "draft_articles.json"
IMAGE_REQUESTS_JSON = DATA_DIR / "image_requests.json"
NEWS_JSON = DATA_DIR / "news.json"
USED_MEDIA_JSON = DATA_DIR / "used_media_urls.json"
USED_MEDIA_HISTORY_JSON = DATA_DIR / "used_media_history.json"
UNSPLASH_RATE_JSON = DATA_DIR / "unsplash_rate.json"
PRODUCTS_JSON = DATA_DIR / "products.json"
SEO_BACKLOG_JSON = DATA_DIR / "seo_backlog.json"

DEFAULT_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-flash-preview")
SUPPORTED_GEMINI_MODELS = ("gemini-3-flash-preview", "gemini-3.1-flash-lite-preview")

GA4_MEASUREMENT_ID = os.environ.get("GA4_MEASUREMENT_ID", "")
GOATCOUNTER_SITE = os.environ.get("GOATCOUNTER_SITE", "").strip() or "son"

TARGET_IMAGE_SIZE = (1200, 675)
MAX_IMAGE_BYTES = 200 * 1024  # 200 KB

# Ensure directories exist
for _d in (DATA_DIR, IMAGES_DIR, FONTS_DIR, ARTICLES_DIR):
    _d.mkdir(parents=True, exist_ok=True)
