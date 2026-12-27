"""Read-only Google APIs. Publish a shortlist, never raw queries or financial metrics."""
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urlsplit

from demand_engine import POOL, terms

SITE = "https://wallpaper.starrudder.cc/"


def search_rows(session, start, end):
    prop = quote(os.getenv("GSC_SITE") or SITE, safe="")
    url = f"https://www.googleapis.com/webmasters/v3/sites/{prop}/searchAnalytics/query"
    for kind in ("web", "image"):
        offset = 0
        while True:
            response = session.post(url, json={
                "type": kind, "startDate": str(start), "endDate": str(end),
                "dimensions": ["query", "page", "date"], "rowLimit": 25000, "startRow": offset
            }, timeout=60)
            response.raise_for_status()
            rows = response.json().get("rows", [])
            for row in rows:
                query, page, day = row["keys"]
                yield {"query":query, "page":page, "date":day, "type":kind,
                       "clicks":row["clicks"], "impressions":row["impressions"], "position":row["position"]}
            if len(rows) < 25000:
                break
            offset += len(rows)


def shortlist(rows):
    scores = Counter()
    days = defaultdict(set)
    for row in rows:
        words = terms(row["query"])
        if not words or urlsplit(row["page"]).hostname != urlsplit(SITE).hostname:
            continue
        topic = " ".join(words)
        scores[topic] += row["impressions"] + 5 * row["clicks"]
        days[topic].add(row["date"])
    return [topic for topic, score in scores.most_common() if score >= 10 and len(days[topic]) >= 2][:80]


def events(session, prop, start, end):
    if not re.fullmatch("[0-9]+", prop):
        raise ValueError("Invalid GA4 property ID")
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}:runReport"
    fields = ["customEvent:pack_id", "customEvent:sample_group", "sessionSource", "eventName"]
    response = session.post(url, json={
        "dateRanges":[{"startDate":str(start),"endDate":str(end)}],
        "dimensions":[{"name":field} for field in fields],
        "metrics":[{"name":"eventCount"},{"name":"purchaseRevenue"}],
        "currencyCode":"USD", "limit":100000,
    }, timeout=60)
    response.raise_for_status()
    data = response.json()
    if data.get("rowCount",0) > len(data.get("rows",[])):
        raise ValueError("Incomplete GA4 report")
    for row in data.get("rows",[]):
        pack, group, source, event = [v["value"] for v in row["dimensionValues"]]
        count, usd = [v["value"] for v in row["metricValues"]]
        if re.fullmatch("pack-[0-9]{8}-[0-9]{6}",pack):
            yield pack, group, source, event, int(count), float(usd)


def summarize(rows, catalog):
    packs = {item["id"]:item for item in catalog}
    report = {key:defaultdict(Counter) for key in ("pack","source","category","experiment")}
    for pack, group, source, event, count, usd in rows:
        category = (packs.get(pack,{}).get("seo") or {}).get("category") or "other"
        for dimension, key in (("pack",pack),("source",source),("category",category),("experiment",group)):
            stats = report[dimension][key]
            stats[event] += count
            if event == "purchase":
                stats["revenue_usd"] += usd
    for table in report.values():
        for stats in table.values():
            views = stats["view_item"]
            if views:
                for key in ("purchase","download_sample_click","revenue_usd"):
                    stats[key+"_per_100_views"] = round(stats[key]*100/views, 3)
    ranked = sorted(report["pack"], key=lambda key:report["pack"][key]["revenue_usd_per_100_views"], reverse=True)
    series = [pack for pack in ranked if report["pack"][pack]["view_item"] >= 100
              and report["pack"][pack]["purchase"] >= 3 and pack in packs][:10]
    return report, series


def collect(session, today):
    end = today - timedelta(days=3)
    start = end - timedelta(days=27)
    search = list(search_rows(session,start,end))
    if not search:
        raise ValueError("No search data, preserving last snapshot")
    weekly = {"start":str(start), "end":str(end), "search":search}
    series = []
    if prop := os.getenv("GA4_PROPERTY_ID"):
        try:
            catalog = session_catalog()
            weekly["analytics"], series = summarize(events(session,prop,start,end),catalog)
        except Exception as error:
            print("::warning::GA4 report unavailable:", type(error).__name__)
    return weekly, {"created":str(today), "expires":str(today+timedelta(days=14)),
                    "source":"Search Console", "topics":shortlist(search), "series":series}


def session_catalog():
    import requests
    response = requests.get("https://raw.githubusercontent.com/zerokkcoder/wallpaper-assets/main/catalog.json",timeout=30)
    response.raise_for_status()
    return response.json()


if __name__ == "__main__":
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import AuthorizedSession
    scopes = ["https://www.googleapis.com/auth/webmasters.readonly","https://www.googleapis.com/auth/analytics.readonly"]
    creds = Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]), scopes=scopes)
    report, snapshot = collect(AuthorizedSession(creds),date.today())
    out = Path("output")
    out.mkdir(exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, indent=2).encode()
    if key := os.getenv("GROWTH_REPORT_KEY"):
        from cryptography.fernet import Fernet
        (out/"growth.enc").write_bytes(Fernet(key.encode()).encrypt(payload))
    elif not os.getenv("GITHUB_ACTIONS"):
        (out/"growth.json").write_bytes(payload)
    POOL.write_text(json.dumps(snapshot,indent=2)+"\n",encoding="utf8")
