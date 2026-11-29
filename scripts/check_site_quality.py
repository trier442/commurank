#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
# Quality gate version: 11

errors: list[str] = []
warnings: list[str] = []


def text(path: str) -> str:
    p = ROOT / path
    if not p.exists():
        errors.append(f"Missing required file: {path}")
        return ""
    return p.read_text(encoding="utf-8", errors="replace")


def require(path: str, *needles: str) -> None:
    body = text(path)
    for needle in needles:
        if needle not in body:
            errors.append(f"{path}: missing {needle!r}")


def check_indexable(path: str, min_chars: int = 900) -> None:
    body = text(path)
    if not body:
        return
    if 'name="robots" content="index,follow"' not in body:
        errors.append(f"{path}: expected index,follow")
    if '<link rel="canonical"' not in body:
        errors.append(f"{path}: canonical missing")
    if '<meta name="description"' not in body:
        errors.append(f"{path}: meta description missing")
    visible = re.sub(r"<[^>]+>", " ", body)
    visible = re.sub(r"\s+", " ", visible).strip()
    if len(visible) < min_chars:
        warnings.append(f"{path}: content is relatively thin ({len(visible)} chars)")


def check_noindex(path: str) -> None:
    body = text(path)
    if body and 'content="noindex' not in body:
        errors.append(f"{path}: utility page should be noindex")


for page in [
    "index.html",
    "about/index.html",
    "methodology/index.html",
    "editorial/index.html",
    "policy/index.html",
    "privacy/index.html",
    "site-map/index.html",
    "briefing/index.html",
    "briefing/archive/index.html",
    "ranking/index.html",
    "reports/weekly/index.html",
    "reports/monthly/index.html",
]:
    check_indexable(page)

for page in [
    "search/index.html",
    "post/index.html",
    "issue/index.html",
    "my/index.html",
    "admin/index.html",
]:
    check_noindex(page)

require("policy/index.html", "저작권", "원문")
require("privacy/index.html", "개인정보", "방문자 분석")
require("editorial/index.html", "자동화", "사실 판정", "원문")

unfinished_markers = ["Lorem ipsum", "TODO:", "FIXME:", "별도 온라인 접수 폼은 준비 중"]
for page in ["about/index.html", "policy/index.html", "privacy/index.html", "editorial/index.html"]:
    body = text(page)
    for marker in unfinished_markers:
        if marker in body:
            errors.append(f"{page}: unfinished marker found: {marker}")

brief_index = json.loads(text("data/briefing-index.json") or '{"items":[]}')
if brief_index.get("items"):
    key = brief_index["items"][0].get("key")
    if key and not (ROOT / "briefing" / key / "index.html").exists():
        errors.append(f"Latest briefing page missing: /briefing/{key}/")

archive_index = json.loads(text("data/archive-index.json") or '{"periods":{}}')
for period in ("weekly", "monthly"):
    items = archive_index.get("periods", {}).get(period, [])
    if not items:
        continue
    key = items[0].get("key")
    report = ROOT / "reports" / period / str(key) / "index.html"
    if key and not report.exists():
        errors.append(f"Latest {period} report missing: {report.relative_to(ROOT)}")

sitemap = text("sitemap.xml")
for path in [
    "/about/", "/methodology/", "/editorial/", "/policy/", "/privacy/",
    "/site-map/", "/briefing/archive/", "/reports/weekly/", "/reports/monthly/",
]:
    loc = f"https://commurank.kr{path}"
    if loc not in sitemap:
        errors.append(f"sitemap.xml: missing {loc}")

robots = text("robots.txt")
for path in ["/admin/", "/my/", "/search/", "/post/", "/issue/"]:
    if f"Disallow: {path}" not in robots:
        warnings.append(f"robots.txt: utility path not disallowed: {path}")

analytics_public_pages = [
    "index.html",
    "briefing/index.html",
    "issues/index.html",
    "search/index.html",
    "post/index.html",
    "issue/index.html",
    "my/index.html",
    "status/index.html",
    "community/dcinside/index.html",
    "community/theqoo/index.html",
    "community/ruliweb/index.html",
    "community/clien/index.html",
    "community/inven/index.html",
    "community/ppomppu/index.html",
]
for page in analytics_public_pages:
    body = text(page)
    if "analytics.js" not in body:
        errors.append(f"{page}: analytics.js loader missing")

# SEO internal-link checks
home = text("index.html")
for needle in [
    "커뮤니티 인기글 모아보기·실시간 커뮤 순위 TOP100",
    "/ranking/daily/",
    "/reports/weekly/",
    "/reports/monthly/",
    "/briefing/archive/",
]:
    if needle not in home:
        errors.append(f"index.html: SEO element missing: {needle}")

for page in ["ranking/index.html", "briefing/archive/index.html", "reports/weekly/index.html", "reports/monthly/index.html"]:
    body = text(page)
    if len(re.sub(r"<[^>]+>", " ", body)) < 700:
        warnings.append(f"{page}: archive/report landing page may be too thin")

# Community long-tail SEO checks
community_expectations = {
    "community/theqoo/index.html": "더쿠 핫게 모아보기·실시간 인기글 순위",
    "community/dcinside/index.html": "디시인사이드 실시간 베스트·인기글 모아보기",
    "community/ruliweb/index.html": "루리웹 베스트·실시간 인기글 모아보기",
    "community/clien/index.html": "클리앙 인기글 모아보기·실시간 순위",
    "community/inven/index.html": "인벤 인기글 모아보기·실시간 순위",
    "community/ppomppu/index.html": "뽐뿌 인기글 모아보기·실시간 순위"
}
for page, phrase in community_expectations.items():
    body = text(page)
    if phrase not in body:
        errors.append(f"{page}: long-tail SEO title missing")
    if '"@type":"BreadcrumbList"' not in body:
        errors.append(f"{page}: BreadcrumbList structured data missing")
    if "인기글 순위를 보는 방법" not in body:
        warnings.append(f"{page}: explanatory SEO content missing")

# Latest date-page SEO checks
daily_items = archive_index.get("periods", {}).get("daily", [])
if daily_items:
    daily_key = str(daily_items[0].get("key") or "")
    daily_page = f"ranking/daily/{daily_key}/index.html"
    daily_body = text(daily_page)
    try:
        daily_dt = __import__("datetime").datetime.strptime(daily_key, "%Y-%m-%d")
        natural_label = f"{daily_dt.year}년 {daily_dt.month}월 {daily_dt.day}일"
    except Exception:
        natural_label = daily_key
    for needle in [
        natural_label,
        f"/briefing/{daily_key}/",
        '"@type":"BreadcrumbList"',
        "커뮤니티 인기글 순위 TOP100",
    ]:
        if needle not in daily_body:
            errors.append(f"{daily_page}: date SEO element missing: {needle}")

if brief_index.get("items"):
    brief_key = str(brief_index["items"][0].get("key") or "")
    brief_page = f"briefing/{brief_key}/index.html"
    brief_body = text(brief_page)
    try:
        brief_dt = __import__("datetime").datetime.strptime(brief_key, "%Y-%m-%d")
        brief_label = f"{brief_dt.year}년 {brief_dt.month}월 {brief_dt.day}일"
    except Exception:
        brief_label = brief_key
    for needle in [
        brief_label,
        f"/ranking/daily/{brief_key}/",
        '"@type":"BreadcrumbList"',
        "인터넷 이슈·커뮤니티 인기글",
    ]:
        if needle not in brief_body:
            errors.append(f"{brief_page}: date SEO element missing: {needle}")

# SEO status snapshot checks
seo_status = json.loads(text("data/seo-status.json") or "{}")
sitemap_status = seo_status.get("sitemap", {})
if sitemap_status.get("url_count", 0) <= 0:
    errors.append("data/seo-status.json: sitemap URL count is zero")
if sitemap_status.get("duplicate_count", 0) != 0:
    errors.append("data/seo-status.json: duplicate sitemap URLs detected")
if not seo_status.get("verification", {}).get("google_meta"):
    errors.append("data/seo-status.json: Google verification meta missing")
if not seo_status.get("verification", {}).get("naver_meta"):
    errors.append("data/seo-status.json: Naver verification meta missing")
if not seo_status.get("verification", {}).get("robots_sitemap"):
    errors.append("data/seo-status.json: robots.txt sitemap declaration missing")

ads_script = text("ads.js")
if "pagead2.googlesyndication.com/pagead/js/adsbygoogle.js" not in ads_script:
    errors.append("ads.js: Google AdSense loader URL missing")

ads = json.loads(text("ads-config.json") or "{}")
if ads.get("enabled"):
    client = str(ads.get("client_id") or "")
    if not re.fullmatch(r"ca-pub-\d+", client):
        errors.append("ads-config.json: enabled but client_id is not a valid ca-pub- ID")
    ads_txt = text("ads.txt")
    publisher = client.replace("ca-", "", 1)
    if publisher and publisher not in ads_txt:
        errors.append("ads.txt: enabled AdSense publisher ID missing")
else:
    print("AdSense config: disabled (expected before approval)")

analytics = json.loads(text("analytics-config.json") or "{}")
if analytics.get("enabled"):
    ga4 = str(analytics.get("ga4_id") or "")
    if not re.fullmatch(r"G-[A-Z0-9]+", ga4, re.I):
        errors.append("analytics-config.json: enabled but GA4 ID is invalid")

# Verify the initial HTML contains the current ranking, not empty client-side placeholders.
from build_live_html import Slot, SOURCES
latest_live = json.loads(text("data/latest.json") or "{}")
live_checks = [("index.html", "rankingList", latest_live.get("rankings", {}).get("realtime", []))]
for name, slug in SOURCES.items():
    live_checks.append((f"community/{slug}/index.html", "sourceRankingList",
                        latest_live.get("community_rankings", {}).get(name, {}).get("realtime", [])))
for page, ident, posts in live_checks:
    body = text(page)
    slot = Slot(body, ident)
    if slot.start is None or slot.end is None:
        errors.append(f"{page}: missing static ranking container")
        continue
    count = body[slot.start:slot.end].count('class="post-title"')
    if count != len(posts) or (page == "index.html" and not count):
        errors.append(f"{page}: static ranking count {count} differs from dataset {len(posts)}")
    if body.count('src="/analytics.js"') != 1:
        errors.append(f"{page}: expected one GA4 loader")

# Verify optimized landing metadata remains consistent after every generation.
landing_titles = {
    "index.html": "커뮤니티 인기글 모아보기·실시간 커뮤 순위 TOP100 | 커뮤랭크",
    "community/theqoo/index.html": "더쿠 핫게 모아보기·실시간 인기글 순위 | 커뮤랭크",
    "community/dcinside/index.html": "디시인사이드 실시간 베스트·인기글 모아보기 | 커뮤랭크",
    "community/ruliweb/index.html": "루리웹 베스트·실시간 인기글 모아보기 | 커뮤랭크",
    "community/clien/index.html": "클리앙 인기글 모아보기·실시간 순위 | 커뮤랭크",
    "community/inven/index.html": "인벤 인기글 모아보기·실시간 순위 | 커뮤랭크",
    "community/ppomppu/index.html": "뽐뿌 인기글 모아보기·실시간 순위 | 커뮤랭크",
    "issues/index.html": "오늘의 커뮤니티 이슈·실시간 인터넷 화제 | 커뮤랭크",
    "briefing/index.html": "오늘 인터넷 화제·커뮤니티 인기글 브리핑 | 커뮤랭크"
}
for page, expected in landing_titles.items():
    body = text(page)
    check_indexable(page)
    title_tags = re.findall(r"<title>(.*?)</title>", body, re.S)
    desc = re.findall(r'<meta name="description" content="([^"]+)"', body)
    og_desc = re.findall(r'<meta property="og:description" content="([^"]+)"', body)
    og_title = re.findall(r'<meta property="og:title" content="([^"]+)"', body)
    if title_tags != [expected] or og_title != [expected]:
        errors.append(f"{page}: optimized title or Open Graph title mismatch")
    if len(desc) != 1 or desc != og_desc:
        errors.append(f"{page}: description and Open Graph description mismatch")
    if len(re.findall(r"<h1(?:\s[^>]*)?>", body)) != 1:
        errors.append(f"{page}: expected exactly one H1")
    if body.count('src="/analytics.js"') != 1:
        errors.append(f"{page}: expected one analytics loader")

require("issues/index.html", "issue-guide-heading", 'href="/methodology/"', 'href="/briefing/"', 'href="/ranking/daily/"')

# Topic comparison pages: no empty, duplicate or unsupported indexable entries.
from build_topic_pages import read_index, href as topic_href, safe_post, normalize, DAILY_LIMIT
topic_items = read_index(ROOT)["items"]
topic_urls = set()
topic_days = {}
for item in topic_items:
    url = topic_href(item)
    page = url.strip("/") + "/index.html"
    topic_days[item["date"]] = topic_days.get(item["date"], 0) + 1
    if url in topic_urls or not re.fullmatch(r"/topics/\d{4}-\d{2}-\d{2}/[a-f0-9]{16}/", url):
        errors.append(f"Invalid or duplicate topic URL: {url}")
    topic_urls.add(url)
    body = text(page)
    posts = item.get("posts", [])
    if len({p["source"] for p in posts}) < 2 or not all(safe_post(p) for p in posts):
        errors.append(f"{page}: insufficient eligible cross-community evidence")
    if len(item.get("keywords", [])) < 2 or not all(all(k in normalize(p["title"]) for k in item["keywords"]) for p in posts):
        errors.append(f"{page}: unsupported shared keywords")
    if len(posts) != body.count('class="post-title"') or body.count('src="/analytics.js"') != 1:
        errors.append(f"{page}: evidence or analytics count mismatch")
    if f'<link rel="canonical" href="https://commurank.kr{url}"' not in body or f"<loc>https://commurank.kr{url}</loc>" not in sitemap:
        errors.append(f"{page}: canonical or sitemap entry missing")
    require(page, 'content="index,follow"', "사실관계를 검증한 것이 아니며")
if any(n > DAILY_LIMIT for n in topic_days.values()):
    errors.append("Topic publishing limit exceeded")
if topic_items:
    require("topics/index.html", 'content="index,follow"', 'href="' + topic_href(topic_items[0]) + '"')
    require("issues/index.html", 'href="' + topic_href(topic_items[0]) + '"')
    require("sitemap.xml", "<loc>https://commurank.kr/topics/</loc>")
require("index.html", 'href="/topics/"')

from build_internal_links import validate_links
errors.extend(validate_links(ROOT))

print(f"Quality check: {len(errors)} error(s), {len(warnings)} warning(s)")
for item in warnings:
    print(f"WARNING: {item}")
for item in errors:
    print(f"ERROR: {item}")

if errors:
    raise SystemExit(1)
