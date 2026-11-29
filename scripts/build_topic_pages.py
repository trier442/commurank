"""Conservative, dated comparisons of observed public post titles."""
from collections import Counter
from datetime import datetime, timedelta
from difflib import SequenceMatcher
import hashlib
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from build_live_html import SOURCES, e, link, num, fmt, replace_slot

BASE = "https://commurank.kr"
KST = ZoneInfo("Asia/Seoul")
DAILY_LIMIT = 4
GENERIC = {"오늘", "오늘자", "뉴스", "뉴스에", "오피셜", "속보", "관련", "화제", "커뮤니티", "사진", "영상", "근황", "논란", "충격", "충격적인", "문제", "사람", "진짜", "그냥", "되고", "있다는", "하는", "통보하는", "안되는", "할거면", "트위터", "유튜브", "인스타", "ㅋㅋ", "ㄷㄷ", "jpg", "gif", "png"}
# Avoid turning potentially sensitive allegations or personal matters into indexable pages.
SENSITIVE = re.compile(r"성매매|성폭행|성추행|불륜|자살|살인|테러|신상|불법촬영|몰카|마약|사기|폭행|학폭|성범죄|혐의|고소|고발|의혹|득녀|득남|임신|이혼|사망|실명|주소|전화번호", re.I)
HOSTS = {"더쿠":"theqoo.net","디시인사이드":"gall.dcinside.com","루리웹":"bbs.ruliweb.com","클리앙":"www.clien.net","인벤":"www.inven.co.kr","뽐뿌":"www.ppomppu.co.kr"}

def normalize(s):
    return re.sub(r"[^0-9a-z가-힣]", "", str(s).lower())

def safe_post(p):
    name = p.get("source")
    title = str(p.get("title") or "").strip()
    try:
        u = urlsplit(str(p.get("url") or ""))
    except ValueError:
        return False
    return (name in HOSTS and u.scheme == "https" and u.hostname == HOSTS[name]
            and 6 <= len(title) <= 180 and "\ufffd" not in title and not SENSITIVE.search(title))

def candidate(row):
    posts = []
    seen = set()
    for p in row.get("posts", []):
        if safe_post(p) and p["source"] not in seen:
            posts.append(p)
            seen.add(p["source"])
    if len(posts) < 2:
        return None
    # Require at least two distinct, non-generic shared terms across every displayed title.
    keys = []
    for raw in row.get("keywords", []):
        k = normalize(raw)
        if len(k) >= 2 and not k.isdigit() and k not in GENERIC and k not in keys:
            keys.append(k)
    shared = [k for k in keys if all(k in normalize(p["title"]) for p in posts)]
    if len(shared) < 2:
        return None
    # Reject weak keyword collisions and avoid asserting that a cluster is a verified event.
    titles = [normalize(p["title"]) for p in posts]
    similarity = min(SequenceMatcher(None, a, b).ratio() for i, a in enumerate(titles) for b in titles[i+1:])
    if len(shared) < 3 and similarity < 0.52:
        return None
    if not any(len(k) >= 3 for k in shared):
        return None
    shared = shared[:4]
    label = " · ".join(shared)
    if SENSITIVE.search(label):
        return None
    return label, shared, posts

def read_index(root):
    p = root / "data" / "topic-pages.json"
    if not p.exists():
        return {"version": 1, "items": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("version") != 1 or not isinstance(data.get("items"), list):
        raise ValueError("Invalid topic pages index")
    return data

def href(item):
    return f"/topics/{item['date']}/{item['slug']}/"

def stamp(s):
    return datetime.fromisoformat(s).astimezone(KST).strftime("%Y-%m-%d %H:%M KST")

def card(item):
    return (f'<article class="rank-item"><div><a class="post-title" href="{href(item)}">'
            f'{e(item["label"])} 관련 게시글 비교</a><div class="meta">'
            f'<span>{e(item["date"])}</span><span>{len(item["posts"])}개 커뮤니티</span>'
            f'<span>관련 원문 {len(item["posts"])}건</span></div></div></article>')

def article(item, page_shell):
    path = href(item)
    label = item["label"]
    heading = label + " 관련 커뮤니티 게시글 비교"
    title = f'{heading} ({item["date"]}) | 커뮤랭크'
    desc = f'{item["date"]}에 수집된 {label} 관련 공개 게시글 {len(item["posts"])}건의 출처, 통합 인기글 순위 및 공개 반응 지표를 비교합니다.'
    rows = []
    for p in item["posts"]:
        metrics = " · ".join(f'{name} {fmt(p[k])}' for k, name in (("views","조회"),("likes","추천"),("comments","댓글")) if k in p and p[k] is not None)
        rows.append(f'<article class="rank-item"><div><span class="source">{e(p["source"])}</span> '
                    f'<a class="post-title" href="{link(p["url"])}" target="_blank" rel="noopener noreferrer">{e(p["title"])}</a>'
                    f'<div class="meta"><span>수집 당시 통합 순위 {num(p["rank"])}위</span>'
                    f'<span>게시글 점수 {e(p["score"])}</span>{f"<span>{e(metrics)}</span>" if metrics else ""}</div>'
                    f'<a href="/community/{SOURCES[p["source"]]}/">{e(p["source"])} 인기글 더 보기</a></div></article>')
    names = ", ".join(p["source"] for p in item["posts"])
    best = min(item["posts"], key=lambda p: num(p["rank"]))
    body = f'''<section class="shell info-card">
      <p class="eyebrow">커뮤니티 이슈 비교 · {e(item["date"])}</p>
      <h1>{e(heading)}</h1>
      <p>수집 시각: {e(stamp(item["collected_at"]))} · {len(item["posts"])}개 커뮤니티 · 관련 원문 {len(item["posts"])}건</p>
      <p>{e(names)}의 인기글 제목에서 공통으로 확인된 표현은 {e(label)}입니다. 아래에는 해당 시각의 공개 인기글 가운데 이 표현들이 함께 등장한 게시글을 커뮤니티별로 한 건씩 정리했습니다.</p>
      <h2>수집 당시 관심도 비교</h2>
      <p>표시한 게시글 중 통합 순위가 가장 높았던 글은 {e(best["source"])}의 {num(best["rank"])}위 게시글입니다. 순위와 점수는 커뮤랭크의 당시 수집 결과이며, 조회·추천·댓글 수는 확인 가능한 공개 지표만 표시합니다.</p>
      <p>이 비교는 제목과 공개 반응 지표에 기반한 자동 집계입니다. 게시글 본문·댓글의 내용이나 사실관계를 검증한 것이 아니며, 특정 사건의 사실 여부, 찬반 또는 전체 여론을 뜻하지 않습니다.</p>
      <h2>커뮤니티별 관련 인기글과 원문</h2>
      <div class="ranking-list">{"".join(rows)}</div>
      <h2>다른 인터넷 화제 살펴보기</h2>
      <p><a href="/topics/">이슈별 게시글 비교 모음</a> · <a href="/issues/">실시간 이슈 순위</a> · <a href="/ranking/daily/{e(item["date"])}/">해당 날짜 인기글 TOP100</a> · <a href="/briefing/{e(item["date"])}/">해당 날짜 브리핑</a> · <a href="/methodology/">집계 기준</a></p>
    </section>'''
    structured = {"@context":"https://schema.org","@type":"WebPage","name":heading,
                  "description":desc,"url":BASE+path,"datePublished":item["collected_at"],
                  "isPartOf":{"@type":"WebSite","name":"커뮤랭크","url":BASE+"/"}}
    return page_shell(title, desc, BASE+path, body, structured)

def write_topic_pages(root, latest, issue_data, page_shell):
    index = read_index(root)
    items = index["items"]
    at = latest.get("collected_at", "")
    if not at or at != issue_data.get("collected_at"):
        raise ValueError("Topic comparison inputs must share the collection timestamp")
    day = datetime.fromisoformat(at).astimezone(KST).date()
    today = day.isoformat()
    recent_cutoff = (day - timedelta(days=7)).isoformat()
    remaining = max(0, DAILY_LIMIT - sum(x["date"] == today for x in items))
    current = {p.get("url"): p for c in latest.get("community_rankings", {}).values() for p in c.get("realtime", [])}
    for row in issue_data.get("rankings", {}).get("realtime", []):
        if not remaining:
            break
        result = candidate(row)
        if not result:
            continue
        label, keys, posts = result
        urls = {p["url"] for p in posts}
        fingerprint = hashlib.sha256("|".join(sorted(keys)).encode()).hexdigest()[:16]
        if any(x["date"] >= recent_cutoff and (x["slug"] == fingerprint or x.get("issue_id") == row.get("id") or urls & {p["url"] for p in x["posts"]}) for x in items):
            continue
        if any(not p.get("rank") or p["url"] not in current for p in posts):
            continue
        evidence = []
        for p in posts:
            evidence.append({**{k:p[k] for k in ("source","title","url","rank","score")},
                             **{k:current[p["url"]][k] for k in ("views","likes","comments") if k in current[p["url"]]}})
        item = {"date":today,"slug":fingerprint,"issue_id":row.get("id"),"label":label,"keywords":keys,"collected_at":at,"posts":evidence}
        out = root / href(item).strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(article(item, page_shell), encoding="utf-8")
        items.append(item)
        remaining -= 1
    items.sort(key=lambda x:(x["collected_at"],x["slug"]), reverse=True)
    for item in items:
        out = root / href(item).strip("/") / "index.html"
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(article(item, page_shell), encoding="utf-8")
    listing = "".join(card(item) for item in items)
    desc = "여러 커뮤니티의 인기글에서 공통 핵심어가 확인된 주제를 날짜별로 정리한 게시글 비교 모음입니다."
    body = f'<section class="shell info-card"><h1>커뮤니티 이슈별 게시글 비교</h1><p>{desc}</p><p>공개 게시글 제목과 당시 인기 순위 및 반응 지표를 비교합니다. 자동 집계이며 사실 확인 기사나 여론 조사가 아닙니다.</p><p><a href="/issues/">실시간 이슈 순위</a> · <a href="/briefing/">오늘의 브리핑</a></p><div class="ranking-list">{listing or "<p>현재 표시할 비교 글이 없습니다.</p>"}</div></section>'
    out = root / "topics" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    html = page_shell("커뮤니티 이슈별 게시글 비교 모음 | 커뮤랭크",desc,BASE+"/topics/",body)
    if not items:
        html = html.replace('content="index,follow"', 'content="noindex,follow"')
    out.write_text(html, encoding="utf-8")
    issue_path = root / "issues" / "index.html"
    issue_html = issue_path.read_text(encoding="utf-8")
    block = "".join(card(item) for item in items[:6]) or "<p>현재 표시할 비교 글이 없습니다.</p>"
    issue_path.write_text(replace_slot(issue_html, "topicComparisons", block), encoding="utf-8")
    (root/"data"/"topic-pages.json").write_text(json.dumps(index,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
    print(f"Topic comparison pages: {len(items)} total; {sum(x['date']==today for x in items)} today")
    return items
