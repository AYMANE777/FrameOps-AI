"""Read-only public discovery. Supplied pages never become production assets."""
import http.client, ipaddress, re, socket, ssl
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode
from urllib.robotparser import RobotFileParser
from functools import lru_cache

AGENT = "FrameOpsVisualResearch/1.0"


def destination(url):
    if "://" not in url:
        url = "https://" + url
    u = urlsplit(url)
    if (u.scheme != "https" or not re.fullmatch(r"[A-Za-z0-9.-]{1,200}",u.netloc)
            or "." not in u.netloc or u.query or u.fragment or len(url)>500
            or not re.fullmatch(r"/?[a-zA-Z0-9_./():~-]*",u.path) or ".." in url
            or any(ord(c)<33 for c in url)):
        raise ValueError("Expected public HTTPS page without credentials or query")
    return u


class PublicConnection(http.client.HTTPSConnection):
    def connect(self):
        # Pin the checked IP, retaining the original host for TLS verification.
        addresses = [ipaddress.ip_address(x[4][0]) for x in
                     socket.getaddrinfo(self.host,443,type=socket.SOCK_STREAM)]
        if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                                or getattr(ip,"ipv4_mapped",None) for ip in addresses):
            raise ValueError("Nonpublic network")
        ip = min(addresses,key=lambda i:i.version)
        raw = socket.create_connection((str(ip),443),timeout=7)
        self.sock = ssl.create_default_context().wrap_socket(raw,server_hostname=self.host)


def read(host,path,mime):
    conn = PublicConnection(host,timeout=7)
    try:
        conn.request("GET",path,headers={"User-Agent":AGENT,"Accept":mime})
        r = conn.getresponse()
        if path=="/robots.txt" and r.status==404:
            return ""
        if r.status!=200 or r.headers.get_content_type()!=mime:
            raise ValueError("Blocked, redirected or invalid page")
        return r.read(192000).decode("utf8","replace")
    finally:
        conn.close()


@lru_cache(maxsize=8)
def rules(host):
    policy = RobotFileParser()
    policy.parse(read(host,"/robots.txt","text/plain").splitlines())
    return policy


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}
        self.in_title = False

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag=="title":
            self.in_title=True
        if tag=="meta":
            name = a.get("property") or a.get("name")
            if name in ("og:title","og:description","author","description","og:image:alt","copyright"):
                self.values[name]=(a.get("content") or "")[:200]

    def handle_endtag(self,tag):
        if tag=="title":
            self.in_title=False

    def handle_data(self,data):
        if self.in_title:
            self.values["title"]=data.strip()[:120]


def page(url,queries):
    u=destination(url)
    if not rules(u.hostname).can_fetch(AGENT,u.geturl()):
        raise ValueError("Disallowed by robots")
    parser=Metadata()
    parser.feed(read(u.hostname,u.path or "/","text/html"))
    v=parser.values
    words=set(" ".join(queries).split())
    score=len(words.intersection(re.findall("[a-z]+"," ".join(v.values()).lower())))
    title=v.get("og:title") or v.get("title")
    if not score or not title:
        raise ValueError("No relevant public metadata")
    return dict(page=u.geturl(),title=title,author=v.get("author","unknown"),
                license=v.get("copyright") or "unknown",score=score,use="reference_only",
                alt=v.get("og:image:alt",""),description=v.get("og:description") or v.get("description",""))


def select(urls,queries):
    if len(urls)>5:
        raise ValueError("Up to five source pages")
    matches,failed=[],[]
    for i,url in enumerate(dict.fromkeys(urls)):
        try:
            matches.append(page(url,queries))
        except (ValueError,OSError,http.client.HTTPException) as e:
            failed.append([i,type(e).__name__])
    return sorted(matches,key=lambda r:-r["score"])[:3],failed
