"""`aifs site scan URL`: what a shop's public homepage says about it, without any login.

Detects the e-commerce platform, tracking pixels, social profiles and the pages worth reading
next (terms, about, contact, shipping, returns). Deterministic, stdlib only; /founder:start
uses it before reading the pages themselves.
"""

import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .core import die, out

TIMEOUT = 20
USER_AGENT = "Mozilla/5.0 (compatible; AIFounderSystem/0.1; +shop-scan)"

PLATFORMS = [  # (name, patterns) — first match wins, most specific first
    ("shoper", [r"shoper\.pl", r"shoparena\.pl", r"/environment/cache/", r"ShoperFrontend", r"shoper-"]),
    ("shopify", [r"cdn\.shopify\.com", r"Shopify\.theme", r"myshopify\.com"]),
    ("woocommerce", [r"woocommerce", r"wp-content/plugins/woocommerce"]),
    ("prestashop", [r"prestashop", r"/modules/ps_"]),
    ("idosell", [r"idosell", r"iai-shop", r"/gfx/pol/"]),
    ("sky-shop", [r"sky-shop\.pl"]),
    ("magento", [r"Magento_", r"mage/cookies"]),
]

PIXELS = {
    "meta_pixel": [r"connect\.facebook\.net/[^\"']*fbevents\.js", r"fbq\(\s*['\"]init"],
    "ga4": [r"gtag/js\?id=G-", r"['\"]G-[A-Z0-9]{6,}['\"]"],
    "google_ads": [r"['\"]AW-\d{6,}['\"]", r"googleadservices\.com"],
    "gtm": [r"googletagmanager\.com/gtm\.js", r"GTM-[A-Z0-9]{4,}"],
    "tiktok_pixel": [r"analytics\.tiktok\.com"],
    "klaviyo": [r"klaviyo\.com"],
    "edrone": [r"edrone\.me"],
    "pinterest_tag": [r"pintrk\("],
}

SOCIAL = {
    "facebook": r"facebook\.com/(?!sharer|share|tr\b|plugins|dialog)[A-Za-z0-9_.\-]+",
    "instagram": r"instagram\.com/[A-Za-z0-9_.\-]+",
    "tiktok": r"tiktok\.com/@[A-Za-z0-9_.\-]+",
    "youtube": r"youtube\.com/(?:@|c/|channel/|user/)[A-Za-z0-9_.\-]+",
    "linkedin": r"linkedin\.com/company/[A-Za-z0-9_.\-]+",
    "pinterest": r"pinterest\.[a-z.]+/[A-Za-z0-9_.\-]+",
}

KEY_PAGES = {  # Polish shop vocabulary, matched against link text and href
    "regulamin": r"regulamin|terms",
    "o_nas": r"o-nas|o nas|about|nasza historia|kim jeste",
    "kontakt": r"kontakt|contact",
    "dostawa": r"dostaw|wysy[lł]k|shipping|delivery",
    "zwroty": r"zwrot|reklamac|return",
    "polityka_prywatnosci": r"prywatno|privacy|rodo|cookies",
    "blog": r"\bblog\b|poradnik|artyku",
}


# Shoper /pl/c/..., WooCommerce /product-category/, Shopify /collections/, filter segments
LISTING_PATH = re.compile(r"/c/|/collections/|/product-category/|/kategori|/f_[a-z]", re.I)


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self._href, self._text = [], None, []
        self.title, self._in_title = "", False
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self._href, self._text = a["href"], []
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key in ("description", "og:site_name", "og:title", "og:description", "og:locale"):
                self.meta[key] = (a.get("content") or "").strip()
        elif tag == "html" and a.get("lang"):
            self.meta["lang"] = a["lang"]

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)
        if self._in_title:
            self.title += data


def normalize_url(url):
    url = (url or "").strip()
    if not url:
        die("bad_url", "Podaj adres sklepu, np. https://twojsklep.pl")
    if not re.match(r"^https?://", url):
        url = "https://" + url
    return url.rstrip("/")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "pl,en;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            raw = r.read(3_000_000)
            charset = r.headers.get_content_charset() or "utf-8"
            return r.geturl(), raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as e:
        die("http_error", f"Strona zwróciła HTTP {e.code}. Sprawdź adres sklepu.")
    except Exception as e:  # DNS, TLS, timeout
        die("unreachable", f"Nie udało się otworzyć strony ({type(e).__name__}). Sprawdź adres sklepu.")


def detect(patterns, html):
    return any(re.search(p, html, re.I) for p in patterns)


def analyze(final_url, html):
    """Pure function over the homepage HTML (tested without network)."""
    parser = _Links()
    try:
        parser.feed(html)
    except Exception:
        pass
    host = urllib.parse.urlparse(final_url).netloc.lower()
    platform = next((name for name, pats in PLATFORMS if detect(pats, html)), None)
    pixels = sorted(k for k, pats in PIXELS.items() if detect(pats, html))
    ids = {
        "ga4": sorted(set(re.findall(r"\bG-[A-Z0-9]{6,12}\b", html)))[:3],
        "google_ads": sorted(set(re.findall(r"\bAW-\d{6,12}\b", html)))[:3],
        "gtm": sorted(set(re.findall(r"\bGTM-[A-Z0-9]{4,8}\b", html)))[:3],
    }
    social = {}
    for name, pat in SOCIAL.items():
        m = re.search(r"https?://(?:www\.)?" + pat, html, re.I)
        if m:
            social[name] = m.group(0).rstrip("/\"'")
    pages = {}
    candidates = []
    for href, text in parser.links:
        absolute = urllib.parse.urljoin(final_url + "/", href)
        parsed = urllib.parse.urlparse(absolute)
        if parsed.netloc.lower() != host or parsed.query or LISTING_PATH.search(parsed.path):
            continue  # category listings and filters are not info pages
        candidates.append((absolute, text.lower(), parsed.path.lower()))
    for source in (1, 2):  # link text is a stronger signal than the URL path
        for absolute, text, path in candidates:
            hay = text if source == 1 else path
            for key, pat in KEY_PAGES.items():
                if key not in pages and hay and re.search(pat, hay):
                    pages[key] = absolute
    return {
        "url": final_url,
        "title": " ".join(parser.title.split())[:200],
        "description": parser.meta.get("description") or parser.meta.get("og:description", ""),
        "site_name": parser.meta.get("og:site_name", ""),
        "lang": parser.meta.get("lang", ""),
        "platform": platform or "nieznana",
        "pixels": pixels,
        "tracking_ids": {k: v for k, v in ids.items() if v},
        "social": social,
        "key_pages": pages,
        "internal_links": len({h for h, _ in parser.links}),
    }


def cmd_scan(url):
    final_url, html = fetch(normalize_url(url))
    result = analyze(final_url.rstrip("/"), html)
    result["next"] = ("Przeczytaj stronę główną i strony z key_pages (WebFetch), żeby opisać ofertę, "
                      "ceny, USP i ton marki. Platformę i piksele weź z tego wyniku.")
    out(result)


def main(argv):
    import argparse
    p = argparse.ArgumentParser(prog="aifs site", description="Publiczna analiza strony sklepu.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan", help="platforma, piksele, social media, ważne podstrony").add_argument("url")
    a = p.parse_args(argv)
    if a.cmd == "scan":
        cmd_scan(a.url)
