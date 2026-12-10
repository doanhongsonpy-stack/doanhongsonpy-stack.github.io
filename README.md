# Cozy Home Dispatch (`doanhongsonpy-stack.github.io`)

Automated 0-server US Pets & Home/Household digital publication powered by GitHub Pages, GitHub Actions, and cron-job.org.

- **Website:** https://cozyhomedispatch.com
- **Contact:** contact@cozyhomedispatch.com
- **Categories:** `pet` (Dogs & Cats) & `home` (Cleaning, Kitchen & Household Organization)

## Architecture
- `scripts/fetch_feeds.py`: Polls trusted US Pet & Home RSS feeds, filters short stubs, classifies `pet` vs `home`, and stores entries in `data/articles.json`.
- `scripts/write_articles.py`: Rewrites original English articles using 5 editorial personas + Gemini JSON Guard + `editorial_guard.py` + `media_engine.py`.
- `scripts/publish_niche_seo.py`: Publishes 1 daily Evergreen SEO checklist guide (800–1,050 words).
- `scripts/media_engine.py`: V2.0 3-step media pipeline — Gemini route planner (`stock_photo` / `ai_illustration`), 4-source DMCA-free search (Unsplash, Pexels, Pixabay, Openverse) + batch 4-candidate 2-round Gemini Vision audit, `FLUX.1-schnell` AI fallback via `HF_TOKEN`, local `1200x675` JPEG (<200KB) compression, and TrueType font editorial fallback.
- `scripts/backfill_clean_images.py`: Batch replacement tool for refreshing old fallback/missing article images (paired with `.github/workflows/backfill-clean-images.yml`).
- `scripts/build_seo.py`: Builds static HTML (`index.html`, `pet.html`, `home.html`, `articles/<slug>-<6hash>.html`), `sitemap.xml`, `news-sitemap.xml`, `feed.xml` (RSS 2.0 + `media:content`), and `data/news.json`.
- `assets/js/promo.js`, `assets/js/newsletter.js`, `assets/js/analytics.js`: Category-aware product conversion widgets, FormSubmit AJAX newsletter, and GA4/GoatCounter tracking.

## GitHub Secrets & Variables (`update-news.yml` / `backfill-clean-images.yml`)

| Name | Kind | Required | Purpose |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEYS` / `GEMINI_API_KEY` | Secret | Yes | Article writing, route planning & 2-round Vision QC |
| `UNSPLASH_ACCESS_KEY` | Secret | Recommended | Stock photo source #1 (<50 req/h guarded) |
| `PEXELS_API_KEY` | Secret | Recommended | Stock photo source #2 |
| `PIXABAY_API_KEY` | Secret | Recommended | Stock photo source #3 |
| `OPENVERSE_API_TOKEN` | Secret | Optional | Higher rate limit for Openverse CC0/PDM/BY/BY-SA |
| `HF_TOKEN` | Secret | Optional (Recommended) | Hugging Face `black-forest-labs/FLUX.1-schnell` AI editorial photo fallback |
| `GA4_MEASUREMENT_ID` / `GOATCOUNTER_SITE` | Secret | Optional | Web analytics injection |
| `GEMINI_MODEL` | Variable | Optional | Defaults to `gemini-3-flash-preview` |
| `STORE_URL` | Variable | Optional | Defaults to `https://shop.cozyhomedispatch.com` |

## Schedule (`cron-job.org` 2-hour trigger)
`update-news.yml` exposes `workflow_dispatch` only (no duplicate GitHub Actions `schedule:`) and is triggered every 2 hours (`15 */2 * * *` UTC) via `cron-job.org`.

## Local Test
```bash
py -m pip install -r requirements.txt
py scripts/build_seo.py
```
