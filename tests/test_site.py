"""aifs site scan: platform, pixels and key pages from homepage HTML (no network)."""
from aifs.site import analyze, normalize_url

SHOPER_HOME = """<!doctype html><html lang="pl"><head>
<title>Torebki skórzane - Przykład</title>
<meta name="description" content="Szyjemy od 30 lat w Polsce">
<link rel="stylesheet" href="/environment/cache/css/style.css">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-ABC1234567"></script>
<script>!function(f){}(window,'https://connect.facebook.net/en_US/fbevents.js');fbq('init','123');</script>
</head><body>
<a href="/pl/c/BESTSELLER/447/1/default/1/f_delivery_2/1">Darmowa dostawa</a>
<a href="/pl/i/Dostawa/12">Dostawa i płatności</a>
<a href="/pl/i/Zwroty/22">Zwroty</a>
<a href="/pl/i/Regulaminy/99">Regulamin</a>
<a href="/pl/i/O-nas/47">O nas</a>
<a href="/kontakt">Kontakt</a>
<a href="https://www.instagram.com/przyklad_sklep/">Instagram</a>
<a href="https://www.facebook.com/sharer.php?u=x">Udostępnij</a>
<a href="https://other-domain.pl/regulamin">Regulamin partnera</a>
</body></html>"""

SHOPIFY_HOME = """<html><head><title>Shop</title>
<script src="https://cdn.shopify.com/s/files/theme.js"></script>
<script>gtag('config','AW-123456789');</script></head>
<body><a href="/collections/returns-sale">Returns sale</a><a href="/pages/returns">Returns</a></body></html>"""


def test_detects_shoper_and_pixels():
    r = analyze("https://przyklad-sklep.pl", SHOPER_HOME)
    assert r["platform"] == "shoper"
    assert r["pixels"] == ["ga4", "meta_pixel"]
    assert r["tracking_ids"]["ga4"] == ["G-ABC1234567"]
    assert r["lang"] == "pl"
    assert r["title"] == "Torebki skórzane - Przykład"


def test_key_pages_skip_category_filters_and_other_domains():
    pages = analyze("https://przyklad-sklep.pl", SHOPER_HOME)["key_pages"]
    assert pages["dostawa"] == "https://przyklad-sklep.pl/pl/i/Dostawa/12"
    assert pages["zwroty"] == "https://przyklad-sklep.pl/pl/i/Zwroty/22"
    assert pages["regulamin"] == "https://przyklad-sklep.pl/pl/i/Regulaminy/99"
    assert pages["o_nas"] == "https://przyklad-sklep.pl/pl/i/O-nas/47"


def test_social_ignores_share_links():
    social = analyze("https://przyklad-sklep.pl", SHOPER_HOME)["social"]
    assert social == {"instagram": "https://www.instagram.com/przyklad_sklep"}


def test_detects_shopify_and_google_ads():
    r = analyze("https://shop.example", SHOPIFY_HOME)
    assert r["platform"] == "shopify"
    assert "google_ads" in r["pixels"]
    assert r["key_pages"]["zwroty"] == "https://shop.example/pages/returns"


def test_unknown_platform_is_explicit():
    assert analyze("https://x.pl", "<html><title>x</title></html>")["platform"] == "nieznana"


def test_normalize_url_adds_scheme_and_strips_slash():
    assert normalize_url(" twojsklep.pl/ ") == "https://twojsklep.pl"
    assert normalize_url("http://a.pl") == "http://a.pl"
