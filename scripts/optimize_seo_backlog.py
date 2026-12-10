"""SEO Self-Learning: pull GSC striking-distance (pos 8-25) & GA4 top pages -> prioritize seo_backlog.json."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from config import DATA_DIR, DOMAIN, SEO_BACKLOG_JSON
from gemini_client import GeminiClient

SEO_INSIGHTS_JSON = DATA_DIR / "seo_insights.json"


def _fetch_gsc_striking_distance(sa_raw: str) -> List[Dict[str, Any]]:
    if not sa_raw:
        return []
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_info(
            json.loads(sa_raw),
            scopes=["https://www.googleapis.com/auth/webmasters.readonly"],
        )
        service = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
        end_date = datetime.now(timezone.utc).date()
        start_date = end_date - timedelta(days=28)
        site_candidates = [
            os.environ.get("GSC_SITE_URL", "").strip(),
            f"sc-domain:{DOMAIN}",
            f"https://{DOMAIN}/",
        ]
        for site_url in [s for s in site_candidates if s]:
            try:
                resp = (
                    service.searchanalytics()
                    .query(
                        siteUrl=site_url,
                        body={
                            "startDate": start_date.isoformat(),
                            "endDate": end_date.isoformat(),
                            "dimensions": ["query"],
                            "rowLimit": 150,
                        },
                    )
                    .execute()
                )
                rows = resp.get("rows", [])
                striking = [
                    {
                        "query": r["keys"][0],
                        "impressions": int(r.get("impressions", 0)),
                        "clicks": int(r.get("clicks", 0)),
                        "position": round(float(r.get("position", 0.0)), 2),
                    }
                    for r in rows
                    if 8.0 <= float(r.get("position", 0.0)) <= 25.0
                ]
                striking.sort(key=lambda x: x["impressions"], reverse=True)
                return striking[:40]
            except Exception:
                continue
    except Exception as exc:
        print(f"[optimize_seo_backlog] GSC fetch skipped: {exc}")
    return []


def _fetch_ga4_top_pages(property_id: str, sa_raw: str) -> List[Dict[str, Any]]:
    if not property_id or not sa_raw:
        return []
    try:
        from google.analytics.data_v1beta import BetaAnalyticsDataClient
        from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, RunReportRequest
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_info(json.loads(sa_raw))
        client = BetaAnalyticsDataClient(credentials=creds)
        req = RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date="14daysAgo", end_date="today")],
            dimensions=[Dimension(name="pagePath")],
            metrics=[Metric(name="screenPageViews"), Metric(name="sessions")],
            limit=25,
        )
        res = client.run_report(req)
        return [
            {
                "path": row.dimension_values[0].value,
                "views": int(row.metric_values[0].value or 0),
                "sessions": int(row.metric_values[1].value or 0),
            }
            for row in res.rows
        ]
    except Exception as exc:
        print(f"[optimize_seo_backlog] GA4 fetch skipped: {exc}")
        return []


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def run_seo_self_learning() -> bool:
    sa_raw = (
        os.environ.get("GSC_SERVICE_ACCOUNT_JSON", "").strip()
        or os.environ.get("GA4_SERVICE_ACCOUNT_JSON", "").strip()
    )
    property_id = os.environ.get("GA4_PROPERTY_ID", "").strip()

    gsc_queries = _fetch_gsc_striking_distance(sa_raw)
    ga4_pages = _fetch_ga4_top_pages(property_id, sa_raw)

    if not SEO_BACKLOG_JSON.exists():
        print("[optimize_seo_backlog] No seo_backlog.json found.")
        return False

    backlog: List[Dict[str, Any]] = json.loads(SEO_BACKLOG_JSON.read_text(encoding="utf-8"))
    published = [b for b in backlog if isinstance(b, dict) and b.get("status") == "published"]
    pending = [b for b in backlog if isinstance(b, dict) and b.get("status", "pending") == "pending"]

    ga4_tokens: set[str] = set()
    for p in ga4_pages:
        ga4_tokens.update(_tokenize(p.get("path", "")))

    for entry in pending:
        entry_tokens = _tokenize(
            f"{entry.get('topic', '')} {entry.get('target_keyword', '')} {entry.get('sub_category', '')}"
        )
        score = 0.0
        matched_kws: List[str] = []
        for q in gsc_queries:
            q_tokens = _tokenize(q["query"])
            overlap = len(entry_tokens & q_tokens)
            if overlap >= 1:
                score += overlap * max(1.0, q["impressions"] / 10.0)
                matched_kws.append(q["query"])
        ga4_overlap = len(entry_tokens & ga4_tokens)
        score += ga4_overlap * 2.5

        entry["priority_score"] = round(score, 2)
        if matched_kws:
            entry["gsc_secondary_keywords"] = matched_kws[:5]

    pending.sort(key=lambda x: float(x.get("priority_score", 0.0)), reverse=True)

    # Optionally propose 2 new cluster articles from GSC/GA4 signals when available
    gemini = GeminiClient()
    if gemini.has_keys() and (gsc_queries or ga4_pages):
        existing_kws = {str(b.get("target_keyword", "")).lower() for b in backlog}
        try:
            rec = gemini.generate_json(
                f"Based on U.S. Pet & Home GSC striking-distance queries (pos 8-25): {gsc_queries[:15]}\n"
                f"And top GA4 pages: {ga4_pages[:10]}\n"
                f"Propose 2 new high-intent evergreen checklist topics NOT duplicating existing keywords.\n"
                f'Return JSON: {{"topics": [{{"category": "pet"|"home", "sub_category": "dogs"|"cats"|"home-cleaning"|"kitchen", '
                f'"topic": "...", "target_keyword": "...", "query": "3-5 word photo query"}}]}}',
                max_output_tokens=1024,
                temperature=0.3,
            )
            for idx, item in enumerate(rec.get("topics") or []):
                kw = str(item.get("target_keyword", "")).strip().lower()
                if not kw or kw in existing_kws or not item.get("topic"):
                    continue
                pending.insert(
                    0,
                    {
                        "id": f"seo-learned-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{idx + 1}",
                        "category": item.get("category", "pet") if item.get("category") in ("pet", "home") else "pet",
                        "sub_category": item.get("sub_category", "dogs"),
                        "topic": str(item["topic"]).strip(),
                        "target_keyword": kw,
                        "query": str(item.get("query") or "happy dog cozy living room").strip(),
                        "status": "pending",
                        "priority_score": 100.0 - idx,
                        "published_at": None,
                        "faqs": [],
                    },
                )
                existing_kws.add(kw)
        except Exception as exc:
            print(f"[optimize_seo_backlog] Gemini topic expansion skipped: {exc}")

    SEO_BACKLOG_JSON.write_text(
        json.dumps(published + pending, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    insights = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gsc_striking_distance_count": len(gsc_queries),
        "ga4_top_pages_count": len(ga4_pages),
        "gsc_queries_top15": gsc_queries[:15],
        "ga4_top_pages": ga4_pages[:10],
    }
    SEO_INSIGHTS_JSON.write_text(json.dumps(insights, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[optimize_seo_backlog] Prioritized {len(pending)} pending SEO topics "
        f"(GSC={len(gsc_queries)}, GA4={len(ga4_pages)})."
    )
    return True


if __name__ == "__main__":
    run_seo_self_learning()
