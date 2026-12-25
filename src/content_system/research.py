"""Bounded retrieval from public, allowlisted editorial and primary-source feeds."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = {
    "NPR": "https://feeds.npr.org/1001/rss.xml",
    "PBS": "https://www.pbs.org/newshour/feeds/rss/headlines",
    "NASA": "https://www.nasa.gov/rss/dyn/breaking_news.rss",
    "Smithsonian": "https://www.smithsonianmag.com/rss/latest_articles/",
    "ScienceDaily": "https://www.sciencedaily.com/rss/top/science.xml",
}
HOSTS = ("npr.org", "pbs.org", "nasa.gov", "smithsonianmag.com", "sciencedaily.com",
         "espn.com", "espnpressroom.com", "si.com", "yahoo.com", "wvlt.tv",
         "aljazeera.com", "foxnews.com", "kcrg.com", "usgs.gov", "noaa.gov",
         "inquirer.com", "atozsports.com", "utsports.com", "si.com")
STOP = set("the a an of in on at to for and is are was were with from by new news how why what as".split())


def allowed(url):
    try:
        u = urllib.parse.urlsplit(url)
        return (u.scheme == "https" and not u.username and not u.password and
                u.port in (None, 443) and bool(u.hostname) and
                any(u.hostname == h or u.hostname.endswith("." + h) for h in HOSTS))
    except ValueError:
        return False


def publisher(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    return next((h for h in HOSTS if host == h or host.endswith("." + h)), host)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Redirect outside research allowlist")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit=2_000_000):
    if not allowed(url):
        raise ValueError("Research URL outside allowlist")
    req = urllib.request.Request(url, headers={"User-Agent": "LocalContentResearch/0.2"})
    with urllib.request.build_opener(SafeRedirect).open(req, timeout=20) as res:
        body = res.read(limit + 1)
        if len(body) > limit:
            raise ValueError("Research response too large")
        return body, res.geturl()


def tokens(text):
    return set(re.findall(r"[a-z0-9]{3,}", text.lower())) - STOP


def timestamp(value):
    try:
        dt = parsedate_to_datetime(value)
    except (ValueError, TypeError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return 0
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc).timestamp()


def feed(name, url):
    body, _ = fetch(url)
    root = ET.fromstring(body)
    rows = []
    for item in root.findall(".//item")[:35]:
        link = item.findtext("link") or ""
        title = item.findtext("title") or ""
        date = item.findtext("pubDate") or ""
        if title and allowed(link):
            rows.append({"title": title, "url": link, "date": date, "source": publisher(link),
                         "timestamp": timestamp(date)})
    return rows


def snapshot(store):
    store.db.execute("CREATE TABLE IF NOT EXISTS research_cache (key TEXT PRIMARY KEY, at REAL, data TEXT)")
    row = store.db.execute("SELECT at,data FROM research_cache WHERE key='feeds-v2'").fetchone()
    if row and time.time() - row[0] < 900:
        return json.loads(row[1])
    rows = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(feed, name, url) for name, url in FEEDS.items()]
        for future in as_completed(futures):
            try:
                rows.extend(future.result())
            except (OSError, ValueError, ET.ParseError, HTTPException):
                continue
    try:
        rows.extend(trend_articles())
    except (OSError, ValueError, ET.ParseError):
        pass
    if not rows:
        raise RuntimeError("All research feeds unavailable")
    with store.db:
        store.db.execute("INSERT OR REPLACE INTO research_cache VALUES('feeds-v2',?,?)",
                         (time.time(), json.dumps(rows)))
    return rows


def trend_articles():
    """Use the original publisher links embedded in the US Trends feed."""
    from .providers import request
    root = ET.fromstring(request("https://trends.google.com/trending/rss?geo=US"))
    rows = []
    for item in root.findall(".//item")[:30]:
        topic = item.findtext("title") or ""
        date = item.findtext("pubDate") or ""
        for news in item.iter():
            if news.tag.split("}")[-1] != "news_item":
                continue
            fields = {x.tag.split("}")[-1]: x.text or "" for x in news}
            url = fields.get("news_item_url", "")
            title = fields.get("news_item_title", "")
            if allowed(url) and title:
                rows.append({"title": title, "url": url, "date": date,
                             "source": publisher(url),
                             "timestamp": timestamp(date), "trend": topic})
    return rows


def ranked_trends(store):
    from .providers import trends
    rows = snapshot(store)
    result = []
    for topic in trends():
        matches = rank(topic["title"], rows)
        sources = len({x["source"] for x in matches})
        title = topic["title"].lower()
        risk = any(w in title for w in ("death", "shooting", "election", "suicide", "war"))
        score = min(sources, 4) * 2 + (matches[0]["score"] if matches else 0) - 5 * risk
        result.append(dict(topic, score=round(score, 3), source_count=sources))
    return sorted(result, key=lambda x: (-x["score"], x["title"]))


def search_articles(topic):
    """Search public Bing News RSS and use its direct publisher URLs."""
    search_topic = re.sub(r"\b(posiciones|contra|de|del)\b", " ", topic, flags=re.I)
    search_topic = " ".join(search_topic.split())
    query = urllib.parse.urlencode({"q": search_topic[:150], "format": "rss", "setlang": "en-US"})
    req = urllib.request.Request("https://www.bing.com/news/search?" + query,
                                 headers={"User-Agent": "LocalContentResearch/0.2"})
    with urllib.request.urlopen(req, timeout=20) as res:
        body = res.read(1_000_001)
    if len(body) > 1_000_000:
        raise ValueError("Search response too large")
    root = ET.fromstring(body)
    rows = []
    for item in root.findall(".//item")[:25]:
        link = item.findtext("link") or ""
        parts = urllib.parse.urlsplit(link)
        target = urllib.parse.parse_qs(parts.query).get("url", [link])[0] if parts.hostname == "www.bing.com" else link
        date = item.findtext("pubDate") or ""
        if allowed(target):
            rows.append({"title": item.findtext("title") or "", "url": target, "date": date,
                         "source": publisher(target), "timestamp": timestamp(date)})
    return rows


def rank(topic, rows, now=None):
    now = time.time() if now is None else now
    query = tokens(topic)
    scored = []
    for row in rows:
        age = max(0, now - row["timestamp"])
        overlap = len(query & tokens(row["title"])) / max(1, len(query))
        if not query or overlap < 0.34 or not row["timestamp"] or age > 7 * 86400:
            continue
        score = 3 * overlap + max(0, 1 - age / (7 * 86400))
        scored.append(dict(row, score=round(score, 3)))
    return sorted(scored, key=lambda x: (-x["score"], x["url"]))


class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.article = 0
        self.paragraph = 0
        self.hidden = 0
        self.parts = []
        self.fallback = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "footer", "header", "aside"):
            self.hidden += 1
        if tag in ("article", "main"):
            self.article += 1
        if tag == "p":
            self.paragraph += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer", "header", "aside"):
            self.hidden = max(0, self.hidden - 1)
        if tag in ("article", "main"):
            self.article = max(0, self.article - 1)
        if tag == "p":
            self.paragraph = max(0, self.paragraph - 1)

    def handle_data(self, data):
        text = " ".join(data.split())
        if not self.hidden and self.paragraph and text:
            (self.parts if self.article else self.fallback).append(text)


def extract(row):
    body, final_url = fetch(row["url"])
    parser = ArticleParser()
    parser.feed(body.decode("utf-8", errors="replace"))
    paragraphs = parser.parts or parser.fallback
    text = " ".join(paragraphs)
    if len(text) < 250:
        raise ValueError("Article text unavailable")
    return dict(row, url=final_url, excerpt=text[:12000], evidence_type="article")


def evidence(topic, store):
    store.db.execute("CREATE TABLE IF NOT EXISTS research_cache (key TEXT PRIMARY KEY, at REAL, data TEXT)")
    diagnostics = {}
    try:
        search = search_articles(topic)
    except (OSError, ValueError, ET.ParseError, HTTPException) as error:
        search = []
        diagnostics["search_error"] = type(error).__name__
    rows = rank(topic, search + snapshot(store))
    store.db.execute("CREATE TABLE IF NOT EXISTS article_cache_v2 (url TEXT PRIMARY KEY, at REAL, data TEXT)")
    candidates, counts = [], {}
    for row in rows[:15]:
        if counts.get(row["source"], 0) >= 2:
            continue
        candidates.append(row)
        counts[row["source"]] = counts.get(row["source"], 0) + 1
        if len(candidates) == 12:
            break
    def safe_extract(row):
        try:
            return row["url"], extract(row), None
        except (OSError, ValueError, HTTPException) as error:
            code = getattr(error, "code", None)
            return row["url"], None, type(error).__name__ + (f":{code}" if code else "")
    cached, pending = {}, []
    for row in candidates:
        hit = store.db.execute("SELECT at,data FROM article_cache_v2 WHERE url=?", (row["url"],)).fetchone()
        if hit and time.time()-hit[0] < 3600:
            cached[row["url"]] = json.loads(hit[1])
        else:
            pending.append(row)
    with ThreadPoolExecutor(max_workers=5) as pool:
        extracted = list(pool.map(safe_extract, pending))
    fresh = [(url, row) for url, row, error in extracted if row]
    for _, _, error in extracted:
        if error:
            diagnostics[error] = diagnostics.get(error, 0) + 1
    with store.db:
        for original, row in fresh:
            cached[original] = row
            store.db.execute("INSERT OR REPLACE INTO article_cache_v2 VALUES(?,?,?)",
                             (original, time.time(), json.dumps(row)))
    result, seen = [], set()
    for candidate in candidates:
        row = cached.get(candidate["url"])
        if row and row["source"] not in seen:
            result.append(row)
            seen.add(row["source"])
        if len(result) == 4:
            break
    diagnostics.update(candidates=len(candidates), sources=len(result), cached=len(cached))
    with store.db:
        store.db.execute("INSERT OR REPLACE INTO research_cache VALUES('last-extraction-summary',?,?)",
                         (time.time(), json.dumps(diagnostics)))
    return result
