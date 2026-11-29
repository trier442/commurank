"""Build useful, bounded crawlable navigation from existing published pages."""
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import re

from build_live_html import SOURCES, e
from build_topic_pages import read_index, href as topic_href

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://commurank.kr"
BEGIN = "<!-- commurank-related:start -->"
END = "<!-- commurank-related:end -->"
BLOCK = re.compile(re.escape(BEGIN) + r"[\s\S]*?" + re.escape(END))
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
WEEK = re.compile(r"\d{4}-W\d{2}")
MONTH = re.compile(r"\d{4}-\d{2}")
CORE = {
    "/":"실시간 통합 인기글 TOP100", "/issues/":"실시간 커뮤니티 이슈 순위",
    "/topics/":"이슈별 게시글 비교 모음", "/briefing/":"오늘의 인터넷 브리핑",
    "/briefing/archive/":"날짜별 브리핑 모음", "/ranking/":"인기글 랭킹 아카이브",
    "/ranking/daily/":"일간 인기글 순위", "/ranking/weekly/":"주간 인기글 순위",
    "/ranking/monthly/":"월간 인기글 순위", "/reports/weekly/":"주간 트렌드 리포트",
    "/reports/monthly/":"월간 트렌드 리포트", "/site-map/":"전체 사이트 안내",
    **{f"/community/{slug}/": name+" 인기글" for name,slug in SOURCES.items()},
}
def local_file(root, path):
    if not re.fullmatch(r"/(?:[a-zA-Z0-9-]+/)*", path):
        raise ValueError(f"Unsafe page path: {path}")
    return root / path.strip("/") / "index.html"

def inventory(root):
    xml = ET.parse(root / "sitemap.xml")
    out = set()
    for loc in xml.findall(".//{*}loc"):
        u = urlsplit(loc.text or "")
        if u.scheme != "https" or u.netloc != "commurank.kr" or u.query or u.fragment:
            continue
        try:
            p = local_file(root, u.path)
        except ValueError:
            continue
        if p.is_file():
            out.add(u.path)
    return out

def period_key(day, period):
    d = date.fromisoformat(day)
    if period == "weekly":
        y,w,_ = d.isocalendar()
        return f"{y}-W{w:02d}"
    return day[:7]

def topic_label(item):
    return str(item["label"]) + " 관련 게시글 비교 (" + item["date"] + ")"

def build_plan(root):
    available = inventory(root)
    topics = [x for x in read_index(root)["items"] if topic_href(x) in available]
    topic_by_path = {topic_href(x):x for x in topics}
    result = {}
    latest_daily = sorted((p for p in available if re.fullmatch(r"/ranking/daily/\d{4}-\d{2}-\d{2}/",p)),reverse=True)
    latest_day = latest_daily[0].split("/")[-2] if latest_daily else ""
    def period_links(day):
        w,m = period_key(day,"weekly"),period_key(day,"monthly")
        return [(f"/ranking/daily/{day}/",day+" 인기글 TOP100"),
                (f"/briefing/{day}/",day+" 인터넷 브리핑"),
                (f"/reports/weekly/{w}/",w+" 주간 트렌드 리포트"),
                (f"/reports/monthly/{m}/",m+" 월간 트렌드 리포트")]
    def topic_links(items,limit=4):
        return [(topic_href(x),topic_label(x)) for x in items[:limit]]
    def core(*paths):
        return [(p,CORE[p]) for p in paths]
    for path in sorted(available):
        if path not in CORE and path not in topic_by_path and not re.fullmatch(r"/(?:ranking/(?:daily|weekly|monthly)|briefing|reports/(?:weekly|monthly))/[\dW-]+/",path):
            continue
        links = []
        if path in topic_by_path:
            item = topic_by_path[path]
            related = [x for x in topics if x != item and set(x["keywords"]) & set(item["keywords"])]
            links = topic_links(related,3)+period_links(item["date"])+core("/topics/","/issues/")
        elif path.startswith("/community/"):
            name = next((n for n,s in SOURCES.items() if path == f"/community/{s}/"),"")
            relevant = [x for x in topics if any(p["source"]==name for p in x["posts"])]
            links = topic_links(relevant)+core("/","/issues/","/topics/","/briefing/","/ranking/daily/")
        elif path in ("/","/issues/","/briefing/","/site-map/","/topics/"):
            links = topic_links(topics)+ (period_links(latest_day) if latest_day else [])+core("/","/issues/","/topics/","/briefing/","/ranking/")
        elif path in CORE:
            links = core("/ranking/daily/","/ranking/weekly/","/ranking/monthly/","/briefing/archive/","/reports/weekly/","/reports/monthly/","/topics/")
            if path == "/briefing/archive/":
                links = topic_links(topics)+links
        else:
            key = path.rstrip("/").split("/")[-1]
            if DAY.fullmatch(key):
                links = topic_links([x for x in topics if x["date"]==key])+period_links(key)+core("/topics/","/ranking/daily/","/briefing/archive/")
            elif WEEK.fullmatch(key) or MONTH.fullmatch(key):
                period = "weekly" if WEEK.fullmatch(key) else "monthly"
                links = topic_links([x for x in topics if period_key(x["date"],period)==key])
                links += [(f"/ranking/{period}/{key}/",key+" 인기글 TOP100"),(f"/reports/{period}/{key}/",key+" 트렌드 리포트")]
                links += core(f"/ranking/{period}/",f"/reports/{period}/","/topics/","/briefing/archive/")
        seen = {path}
        selected = []
        for dest,label in links:
            if dest in available and dest not in seen:
                selected.append((dest,label))
                seen.add(dest)
        if selected:
            result[path] = selected[:9]
    return result

def render(links):
    anchors = "".join(f'<a href="{e(path)}">{e(label)}</a>' for path,label in links)
    return BEGIN + '\n<section class="shell info-card related-content" aria-label="함께 볼 콘텐츠"><h2>함께 볼 콘텐츠</h2><nav class="site-map-links" aria-label="관련 페이지">' + anchors + '</nav></section>\n' + END

def write_links(root):
    plan = build_plan(root)
    count = 0
    for path,links in plan.items():
        file = local_file(root,path)
        original = file.read_text(encoding="utf-8")
        if original.count(BEGIN) != original.count(END) or original.count(BEGIN)>1:
            raise ValueError(f"Malformed related section: {path}")
        clean = BLOCK.sub("",original)
        # Insert into the outer page body even when older templates nest main elements.
        pos = clean.rfind("</main>")
        if pos < 0 or clean.rfind("<main", 0, pos) < 0:
            raise ValueError(f"Missing main content: {path}")
        new = clean[:pos] + render(links) + clean[pos:]
        if new != original:
            file.write_text(new,encoding="utf-8")
        count += len(links)
    print(f"Internal navigation: {len(plan)} pages, {count} verified links")
    return plan

def validate_links(root):
    plan = build_plan(root)
    errors = []
    for path, links in plan.items():
        body = local_file(root,path).read_text(encoding="utf-8")
        blocks = BLOCK.findall(body)
        if len(blocks)!=1 or blocks[0]!=render(links):
            errors.append(f"{path}: missing or incorrect related navigation")
    for item in read_index(root)["items"]:
        dest = topic_href(item)
        if dest not in plan:
            errors.append(f"{dest}: topic page missing related navigation")
        if not any(dest in {p for p,_ in links} for path,links in plan.items() if path != dest):
            # The topic index has its own full article listing.
            listing = local_file(root,"/topics/")
            if not listing.is_file() or f'href="{dest}"' not in listing.read_text(encoding="utf-8"):
                errors.append(f"{dest}: no incoming topic link")
    return errors

if __name__ == "__main__":
    write_links(ROOT)
