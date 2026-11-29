from html.parser import HTMLParser
from html import escape
from datetime import datetime
from urllib.parse import quote, urlsplit

SOURCES = {"디시인사이드":"dcinside", "더쿠":"theqoo", "루리웹":"ruliweb", "클리앙":"clien", "인벤":"inven", "뽐뿌":"ppomppu"}

def e(v):
    return escape(str(v if v is not None else ""), quote=True)

def link(v):
    try:
        return e(v) if urlsplit(str(v)).scheme in ("http", "https") and urlsplit(str(v)).hostname else "#"
    except ValueError:
        return "#"

def num(v):
    try:
        return int(v or 0)
    except (ValueError, TypeError):
        return 0

def fmt(v):
    return f"{num(v):,}"

def move(v, cls="rank-change"):
    if v == "NEW":
        return f'<span class="{cls} new">NEW</span>'
    n = num(v)
    suffix, label = (" up", f"▲ {n}") if n > 0 else (" down", f"▼ {-n}") if n < 0 else ("", "―")
    return f'<span class="{cls}{suffix}">{label}</span>'

class Slot(HTMLParser):
    def __init__(self, text, ident):
        super().__init__(convert_charrefs=False)
        self.ident, self.tag, self.depth = ident, None, 0
        self.start = self.end = None
        self.offsets = [0]
        for line in text.splitlines(keepends=True):
            self.offsets.append(self.offsets[-1] + len(line))
        self.feed(text)

    def position(self):
        line, col = self.getpos()
        return self.offsets[line-1] + col

    def handle_starttag(self, tag, attrs):
        if self.end is not None:
            return
        if self.tag is None and dict(attrs).get("id") == self.ident:
            self.tag, self.depth = tag, 1
            self.start = self.position() + len(self.get_starttag_text())
        elif self.depth and tag == self.tag:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.depth and tag == self.tag:
            self.depth -= 1
            if self.depth == 0:
                self.end = self.position()

    def handle_startendtag(self, tag, attrs):
        pass

def replace_slot(text, ident, content):
    slot = Slot(text, ident)
    if slot.start is None or slot.end is None:
        raise ValueError(f"Missing or unclosed static slot: {ident}")
    return text[:slot.start] + content + text[slot.end:]

def ranking(posts, home=False):
    rows = []
    for i, p in enumerate(posts, 1):
        url, source = link(p.get("url")), p.get("source", "")
        slug = SOURCES.get(source)
        source_html = f'<a class="source source-link" href="/community/{slug}/">{e(source)}</a>' if home and slug else (f'<span class="source">{e(source)}</span>' if home else "")
        analysis = f'<a class="analysis-link" href="/post/?url={quote(str(p.get("url") or ""), safe="")}">분석 보기</a>' if home and url != "#" else ""
        rows.append(f'<article class="rank-item"><div class="rank-num{" top" if i <= 3 else ""}">{i}</div><div><a class="post-title" href="{url}" target="_blank" rel="noopener noreferrer">{e(p.get("title"))}</a><div class="meta">{source_html}<span class="category">{e(p.get("category") or "이슈")}</span><span>조회 {fmt(p.get("views"))}</span><span>추천 {fmt(p.get("likes"))}</span><span>댓글 {fmt(p.get("comments"))}</span>{analysis}</div></div>{move(p.get("change"))}</article>')
    return "\n".join(rows)

def home_slots(data, stamp):
    ranks, communities = data["rankings"], data.get("community_rankings", {})
    realtime = ranks.get("realtime", [])
    today = [f'<a class="portal-feature-item portal-feature-card" href="{link(p.get("url"))}" target="_blank" rel="noopener noreferrer"><span class="portal-feature-rank">{i}</span><div><span class="portal-source">{e(p.get("source"))}</span><span class="portal-feature-title">{e(p.get("title"))}</span><div class="portal-metrics"><span>조회 {fmt(p.get("views"))}</span><span>댓글 {fmt(p.get("comments"))}</span></div></div></a>' for i,p in enumerate(ranks.get("daily", [])[:3],1)]
    rising = [f'<article class="portal-mini-item"><span class="portal-mini-rank">{i}</span><div class="portal-mini-body"><a href="{link(p.get("url"))}">{e(p.get("title"))}</a><span>{e(p.get("source"))} · {num(data.get("rising_window_minutes"))}분 · +댓글 {fmt(p.get("delta_comments"))} · +조회 {fmt(p.get("delta_views"))}</span></div><strong>{num(p.get("rising_score"))}</strong></article>' for i,p in enumerate(ranks.get("rising", [])[:5],1)]
    champions = [(name, c["realtime"][0], len(c["realtime"])) for name,c in communities.items() if name in SOURCES and c.get("realtime")]
    champions.sort(key=lambda row: float(row[1].get("score") or 0), reverse=True)
    champ = [f'<li class="community-row portal-community-row"><span class="community-rank">{i}</span><div class="community-champion"><a class="community-name community-link" href="/community/{SOURCES[name]}/">{e(name)}</a><a class="community-top-title" href="{link(p.get("url"))}">{e(p.get("title"))}</a></div><span class="community-score">#1 · {n}건</span></li>' for i,(name,p,n) in enumerate(champions,1)]
    keywords = data.get("keywords", [])
    kw = [f'<button class="keyword-row" type="button" data-keyword="{e(k.get("keyword"))}"><span class="keyword-rank">{num(k.get("rank")) or i}</span><span class="keyword-name">#{e(k.get("keyword"))}</span><span class="keyword-meta">{num(k.get("source_count"))}곳 · {num(k.get("post_count"))}글</span>{move(k.get("change"), "kw-change")}</button>' for i,k in enumerate(keywords,1)]
    topics = data.get("topics", [])
    topic_rows = []
    for t in topics[:6]:
        tags = "".join(f'<a href="{link(p.get("url"))}">{e(p.get("source"))} {num(p.get("rank"))}위</a>' for p in t.get("posts",[])[:4])
        topic_rows.append(f'<article class="topic-card"><span class="topic-count">{num(t.get("source_count"))}개 커뮤니티 · 관련글 {num(t.get("post_count"))}건</span><h4><a class="topic-title-link" href="/issue/?id={quote(str(t.get("id") or ""),safe="")}">{e(t.get("title"))}</a></h4><p class="topic-keywords">{" ".join("#"+e(k) for k in t.get("keywords",[]))}</p><div class="topic-tags">{tags}</div></article>')
    empty = '<div class="empty">표시할 인기글이 없습니다.</div>'
    return {"rankingList":ranking(realtime,True), "heroCount":str(len(realtime)), "sourceStatus":f'{sum(num(s.get("count")) > 0 for s in data.get("sources", []))}개 커뮤니티 집계', "updatedAt":stamp, "portalToday":"\n".join(today) or empty, "portalRising":"\n".join(rising) or empty, "communityList":"\n".join(champ) or '<li class="empty">표시할 인기글이 없습니다.</li>', "keywordList":"\n".join(kw) or '<div class="empty">인기 키워드가 없습니다.</div>', "keywordCount":f"TOP {len(keywords)}", "topicList":"\n".join(topic_rows) or '<div class="empty">관련 화제가 없습니다.</div>', "topicCount":f"{len(topics)}건"}

def community_slots(data, name, stamp):
    c = data.get("community_rankings", {}).get(name, {})
    posts = c.get("realtime", [])
    status = next((s for s in data.get("sources", []) if s.get("source") == name), {})
    kw = [f'<button class="source-keyword" data-keyword="{e(k.get("keyword"))}" type="button"><span>{i}</span><strong>#{e(k.get("keyword"))}</strong><small>{num(k.get("post_count"))}글</small></button>' for i,k in enumerate(c.get("keywords", []),1)]
    return {"sourceRankingList":ranking(posts), "statusCount":str(num(status.get("count"))), "rankingCount":str(len(posts)), "risingCount":str(len(c.get("rising", []))), "collectorState":"인기글 반영", "updatedAt":stamp, "sourceKeywordList":"\n".join(kw) or '<div class="empty">인기 키워드가 없습니다.</div>'}

def write_live_pages(root, data):
    if not data.get("rankings", {}).get("realtime"):
        raise ValueError("Cannot build live HTML without realtime rankings")
    stamp = datetime.fromisoformat(data["collected_at"]).strftime("%Y-%m-%d %H:%M KST")
    pages = [(root / "index.html", home_slots(data, stamp))]
    for name, slug in SOURCES.items():
        slots = community_slots(data, name, stamp)
        if not slots["sourceRankingList"]:
            slots["sourceRankingList"] = '<div class="empty">현재 표시할 인기글이 없습니다.</div>'
            slots["collectorState"] = "인기글"
        pages.append((root / "community" / slug / "index.html", slots))
    rendered = []
    for path, slots in pages:
        text = path.read_text(encoding="utf-8")
        for ident, content in slots.items():
            text = replace_slot(text, ident, content)
        rendered.append((path, text))
    for path, text in rendered:
        path.write_text(text, encoding="utf-8")
    print(f"Static live HTML updated: {len(rendered)} pages")
