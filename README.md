# Cozy Home Dispatch (`doanhongsonpy-stack.github.io`)

Automated 0-server US Pets & Home/Household digital publication powered by GitHub Pages, GitHub Actions, and cron-job.org.

- **Website:** https://cozyhomedispatch.com
- **Contact:** contact@cozyhomedispatch.com
- **Categories:** `pet` (Dogs & Cats) & `home` (Cleaning, Kitchen & Household Organization)

## Architecture
- `scripts/fetch_feeds.py`: Polls trusted US Pet & Home RSS feeds, filters short stubs, classifies `pet` vs `home`, and stores entries in `data/articles.json`.
- `scripts/write_articles.py`: Rewrites original English articles using 5 editorial personas + Gemini JSON Guard + `editorial_guard.py` + `media_engine.py`.
- `scripts/publish_niche_seo.py`: Publishes 1 daily Evergreen SEO checklist guide (800–1,050 words).
- `scripts/media_engine.py`: DMCA-free landscape media pipeline (Unsplash with `download_location` & <50/h cap, Openverse CC0/PDM/BY/BY-SA only, Pixabay, Pexels) + 2-round Gemini Vision audit + local `1200x675` JPEG (<200KB) compression.
- `scripts/build_seo.py`: Builds static HTML (`index.html`, `pet.html`, `home.html`, `articles/<slug>-<6hash>.html`), `sitemap.xml`, `news-sitemap.xml`, `feed.xml` (RSS 2.0 + `media:content`), and `data/news.json`.
- `assets/js/promo.js`, `assets/js/newsletter.js`, `assets/js/analytics.js`: Category-aware product conversion widgets, FormSubmit AJAX newsletter, and GA4/GoatCounter tracking.

## Local Test
```bash
py -m pip install -r requirements.txt
py scripts/build_seo.py
```
