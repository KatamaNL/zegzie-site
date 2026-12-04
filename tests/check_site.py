#!/usr/bin/env python3
"""Checks for the static zegzie.nl site. Standard library only.

Run: python3 tests/check_site.py   (exit 0 = all checks pass)

Collects every failure (never stops at the first one) and prints them per group.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APP_STORE_URL = "https://apps.apple.com/nl/app/zegzie/id6828060660"
APP_ID_META = "app-id=6828060660"

HOME_TITLE = "ZegZie, ondersteuning"
HOME_DESCRIPTION = (
    "ZegZie zet een gesprek live om in grote letters op de iPhone of iPad. "
    "Hulp, veelgestelde vragen en contact."
)
PRIVACY_TITLE = "Privacyverklaring ZegZie"
PRIVACY_DESCRIPTION = (
    "Wat de app ZegZie met gegevens doet: spraak en tekst blijven op het apparaat "
    "en worden niet bewaard."
)

# Source: KatamaNL/spraak-naar-tekst-opa docs/app-store/support-nl.md @ 4c41b7a
# Intro = line 3; FAQ = lines 6-11 without "- ". One allowed formatting deviation:
# the status message item keeps the site's question-in-bold form with a full stop
# and a capital ("...nodig". De ...) instead of the source's colon ('...nodig": de').
INTRO = (
    "ZegZie zet een gesprek live om in grote letters op de iPhone of iPad. "
    "De spraakherkenning gebeurt op het apparaat zelf."
)
FAQ = [
    "De app hoort niets. Kijk in de Instellingen van het apparaat, onder Apps > ZegZie, "
    "of de microfoon aan staat.",
    "Namen worden verkeerd geschreven. Zet ze bij Eigen woorden in de instellingen van "
    "ZegZie (tandwiel). Dat helpt bij Apple-dicteren, niet bij de Whisper-modellen, en is "
    "geen garantie.",
    "De tekst is te klein of te groot. Gebruik Kleiner en Groter in de knoppenbalk (in een "
    "smal venster onder Meer).",
    "Moet ik het Whisper-model downloaden? Nee, dan gebruikt de app Apple-dicteren. Het "
    "model is ongeveer 0,5 tot 0,65 GB en er moet anderhalf keer zoveel ruimte vrij zijn. "
    "De app haalt het alleen via wifi op, niet via mobiel internet.",
    '"Eén keer internet nodig". De taalbestanden van Apple-dicteren staan nog niet op het '
    "apparaat. Zorg voor internet (wifi of mobiel), sluit de app helemaal af (in het "
    "app-overzicht omhoog vegen) en open hem opnieuw.",
    "Waar blijft de tekst? Nergens. Hij staat alleen in het geheugen en is weg na wissen, "
    "als je na meer dan tien minuten terugkomt, of als de app helemaal wordt afgesloten.",
]
FORBIDDEN_IN_HOME = [
    "op de iPad.",
    "Instellingen van de iPad",
    "Zet wifi aan",
    "wifi nodig",
    "download via wifi",
]

EXPECTED_JSONLD = {
    "@context": "https://schema.org",
    "@type": "MobileApplication",
    "name": "ZegZie",
    "url": "https://zegzie.nl/",
    "installUrl": APP_STORE_URL,
    "operatingSystem": "iOS, iPadOS",
    "applicationCategory": "UtilitiesApplication",
    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
}

ROBOTS_LINES = ["User-agent: *", "Allow: /", "", "Sitemap: https://zegzie.nl/sitemap.xml"]
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"

PAGES = {
    "home": ("index.html", "https://zegzie.nl/"),
    "privacy": ("privacy/index.html", "https://zegzie.nl/privacy/"),
    "404": ("404.html", None),
}


def norm(text):
    return re.sub(r"\s+", " ", text).strip()


class Page(HTMLParser):
    """Collects what the checks need from one HTML file."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.titles = []
        self.metas = []  # attr dicts
        self.links = []  # <link> attr dicts
        self.refs = []  # every href/src value
        self.anchors = []  # dict(attrs, text)
        self.scripts = []  # dict(type, text)
        self.paragraphs = []  # dict(class, text)
        self.h1 = []
        self.h2_lis = {}  # h2 text -> list of li texts
        self._stack = []
        self._in_body = False
        self._skip = 0
        self._title = None
        self._anchor = None
        self._script = None
        self._p = None
        self._h1 = None
        self._h2 = None
        self._current_h2 = None
        self._li = None
        self.body_text = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ("href", "src"):
            if key in a and a[key] is not None:
                self.refs.append(a[key])
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "body":
            self._in_body = True
        elif tag == "title":
            self._title = []
        elif tag == "meta":
            self.metas.append(a)
        elif tag == "link":
            self.links.append(a)
        elif tag == "a":
            self._anchor = {"attrs": a, "text": []}
        elif tag == "script":
            self._script = {"type": a.get("type"), "text": []}
            self._skip += 1
        elif tag == "style":
            self._skip += 1
        elif tag == "p":
            self._p = {"class": a.get("class", ""), "text": []}
        elif tag == "h1":
            self._h1 = []
        elif tag == "h2":
            self._h2 = []
        elif tag == "li":
            self._li = []

    def handle_endtag(self, tag):
        if tag == "body":
            self._in_body = False
        elif tag == "title" and self._title is not None:
            self.titles.append(norm("".join(self._title)))
            self._title = None
        elif tag == "a" and self._anchor is not None:
            self._anchor["text"] = norm("".join(self._anchor["text"]))
            self.anchors.append(self._anchor)
            self._anchor = None
        elif tag == "script" and self._script is not None:
            self._script["text"] = "".join(self._script["text"])
            self.scripts.append(self._script)
            self._script = None
            self._skip -= 1
        elif tag == "style":
            self._skip -= 1
        elif tag == "p" and self._p is not None:
            self._p["text"] = norm("".join(self._p["text"]))
            self.paragraphs.append(self._p)
            self._p = None
        elif tag == "h1" and self._h1 is not None:
            self.h1.append(norm("".join(self._h1)))
            self._h1 = None
        elif tag == "h2" and self._h2 is not None:
            self._current_h2 = norm("".join(self._h2))
            self.h2_lis.setdefault(self._current_h2, [])
            self._h2 = None
        elif tag == "li" and self._li is not None:
            if self._current_h2 is not None:
                self.h2_lis[self._current_h2].append(norm("".join(self._li)))
            self._li = None

    def handle_data(self, data):
        if self._title is not None:
            self._title.append(data)
        if self._script is not None:
            self._script["text"].append(data)
        if self._skip or not self._in_body:
            return
        self.body_text.append(data)
        for buf in (self._anchor and self._anchor["text"], self._p and self._p["text"],
                    self._h1, self._h2, self._li):
            if buf is not None and buf is not False:
                buf.append(data)

    def meta(self, key, value):
        """Values of <meta> tags where attribute `key` equals `value`."""
        return [m.get("content") for m in self.metas if m.get(key) == value]


class Checks:
    def __init__(self):
        self.failures = {}
        self.passed = 0

    def check(self, group, ok, message):
        if ok:
            self.passed += 1
        else:
            self.failures.setdefault(group, []).append(message)

    def one(self, group, values, expected, label):
        self.check(group, len(values) == 1, f"{label}: expected exactly one, found {len(values)}")
        if len(values) == 1 and expected is not None:
            self.check(group, values[0] == expected,
                       f"{label}: expected {expected!r}, found {values[0]!r}")


def load(rel):
    path = ROOT / rel
    if not path.is_file():
        return None, None
    raw = path.read_text(encoding="utf-8")
    page = Page()
    page.feed(raw)
    return page, raw


def local_target(ref):
    path = re.split(r"[?#]", ref, maxsplit=1)[0]
    if path.endswith("/"):
        path += "index.html"
    return ROOT / path.lstrip("/")


def main():
    c = Checks()
    pages = {}
    raws = {}
    for name, (rel, _) in PAGES.items():
        page, raw = load(rel)
        c.check("pages", page is not None, f"{rel} is missing")
        if page is not None:
            pages[name], raws[name] = page, raw

    # pages
    for name, page in pages.items():
        rel = PAGES[name][0]
        c.check("pages", page.lang == "nl", f"{rel}: lang is {page.lang!r}, expected 'nl'")
        c.one("pages", page.titles, None, f"{rel} <title>")
        c.check("pages", all(page.titles), f"{rel}: empty <title>")
        c.one("pages", page.meta("name", "description"), None, f"{rel} meta description")
        c.check("pages", all(page.meta("name", "description")), f"{rel}: empty meta description")
        c.check("pages", len(page.meta("name", "viewport")) == 1, f"{rel}: viewport meta missing")
        sheets = [l.get("href") for l in page.links if l.get("rel") == "stylesheet"]
        c.check("pages", sheets == ["/style.css"], f"{rel}: stylesheets {sheets}, expected ['/style.css']")
        other_scripts = [s for s in page.scripts if s["type"] != "application/ld+json"]
        c.check("pages", not other_scripts, f"{rel}: has {len(other_scripts)} non-JSON-LD <script>")
        if name != "home":
            c.check("pages", not page.scripts, f"{rel}: has a <script>, expected none")
    if "home" in pages:
        c.one("pages", pages["home"].titles, HOME_TITLE, "index.html <title>")
        c.one("pages", pages["home"].meta("name", "description"), HOME_DESCRIPTION,
              "index.html meta description")
    if "privacy" in pages:
        c.one("pages", pages["privacy"].titles, PRIVACY_TITLE, "privacy <title>")
        c.one("pages", pages["privacy"].meta("name", "description"), PRIVACY_DESCRIPTION,
              "privacy meta description")
    if "404" in pages:
        p = pages["404"]
        c.check("pages", len(p.titles) == 1 and p.h1 == p.titles,
                f"404.html: <title> {p.titles} and <h1> {p.h1} must be one equal value")
        texts = [x["text"] for x in p.paragraphs]
        c.check("pages", len(texts) == 1 and p.meta("name", "description") == texts,
                f"404.html: description {p.meta('name', 'description')} must equal its only <p> {texts}")

    # metadata
    canonicals = []
    for name in ("home", "privacy"):
        if name not in pages:
            c.check("metadata", False, f"{name}: page missing")
            continue
        p, url = pages[name], PAGES[name][1]
        canon = [l.get("href") for l in p.links if l.get("rel") == "canonical"]
        c.one("metadata", canon, url, f"{name} canonical")
        canonicals.extend(canon)
        c.one("metadata", p.meta("property", "og:url"), url, f"{name} og:url")
        c.one("metadata", p.meta("property", "og:title"), p.titles[0] if p.titles else None,
              f"{name} og:title")
        desc = p.meta("name", "description")
        c.one("metadata", p.meta("property", "og:description"), desc[0] if desc else None,
              f"{name} og:description")
        c.one("metadata", p.meta("property", "og:type"), "website", f"{name} og:type")
        c.one("metadata", p.meta("property", "og:site_name"), "ZegZie", f"{name} og:site_name")
        c.one("metadata", p.meta("property", "og:locale"), "nl_NL", f"{name} og:locale")
        c.check("metadata", not p.meta("property", "og:image"), f"{name}: has og:image, expected none")
        robots = " ".join(x or "" for x in p.meta("name", "robots"))
        c.check("metadata", "noindex" not in robots, f"{name}: has noindex")
    if "home" in pages:
        c.one("metadata", pages["home"].meta("name", "apple-itunes-app"), APP_ID_META,
              "home apple-itunes-app")
    for name in ("privacy", "404"):
        if name in pages:
            c.check("metadata", not pages[name].meta("name", "apple-itunes-app"),
                    f"{name}: has apple-itunes-app, expected none")
    if "404" in pages:
        p = pages["404"]
        c.check("metadata", "noindex" in " ".join(x or "" for x in p.meta("name", "robots")),
                "404.html: noindex missing")
        c.check("metadata", not [l for l in p.links if l.get("rel") == "canonical"],
                "404.html: has a canonical, expected none")
        c.check("metadata", not [m for m in p.metas if (m.get("property") or "").startswith("og:")],
                "404.html: has OG tags, expected none")

    # links
    for name, p in pages.items():
        rel = PAGES[name][0]
        for ref in p.refs:
            if ref.startswith(("https://", "mailto:", "#")):
                continue
            if ref.startswith("/") and not ref.startswith("//"):
                c.check("links", local_target(ref).is_file(), f"{rel}: {ref} does not resolve to a file")
            else:
                c.check("links", False, f"{rel}: {ref!r} is relative or protocol-relative")
    if "home" in pages:
        knop = [a for a in pages["home"].anchors if "knop" in (a["attrs"].get("class") or "").split()]
        c.check("links", len(knop) == 1, f"home: expected one <a class=knop>, found {len(knop)}")
        if len(knop) == 1:
            c.check("links", knop[0]["attrs"].get("href") == APP_STORE_URL,
                    f"home: knop href {knop[0]['attrs'].get('href')!r}")
            c.check("links", bool(knop[0]["text"]), "home: knop has no text")
        hrefs = [a["attrs"].get("href") for a in pages["home"].anchors]
        c.check("links", "mailto:info@zegzie.nl" in hrefs, "home: mailto:info@zegzie.nl missing")
        c.check("links", "/privacy/" in hrefs, "home: link to /privacy/ missing")
    if "404" in pages:
        hrefs = [a["attrs"].get("href") for a in pages["404"].anchors if a["text"]]
        for target in ("/", "/privacy/"):
            c.check("links", target in hrefs, f"404.html: visible link to {target} missing")

    # support text
    if "home" in pages:
        p, raw = pages["home"], raws["home"]
        intro = [x["text"] for x in p.paragraphs if "inleiding" in x["class"].split()]
        c.one("support", intro, INTRO, "home intro")
        c.check("support", p.h2_lis.get("Veelgestelde vragen") == FAQ,
                "home: FAQ items differ from support-nl.md fixture: "
                + json.dumps(p.h2_lis.get("Veelgestelde vragen"), ensure_ascii=False))
        for frag in FORBIDDEN_IN_HOME:
            c.check("support", frag not in raw, f"index.html still contains {frag!r}")
    else:
        c.check("support", False, "home missing")

    # json-ld
    if "home" in pages:
        blocks = [s for s in pages["home"].scripts if s["type"] == "application/ld+json"]
        c.check("jsonld", len(blocks) == 1, f"home: expected one JSON-LD block, found {len(blocks)}")
        if len(blocks) == 1:
            try:
                data = json.loads(blocks[0]["text"])
                c.check("jsonld", data == EXPECTED_JSONLD, f"home: JSON-LD differs: {data}")
            except json.JSONDecodeError as exc:
                c.check("jsonld", False, f"home: JSON-LD does not parse: {exc}")

    # robots / sitemap
    robots = ROOT / "robots.txt"
    c.check("robots", robots.is_file() and robots.read_text(encoding="utf-8").splitlines() == ROBOTS_LINES,
            f"robots.txt must be exactly {ROBOTS_LINES}")
    sitemap = ROOT / "sitemap.xml"
    if not sitemap.is_file():
        c.check("robots", False, "sitemap.xml is missing")
    else:
        try:
            root = ET.parse(sitemap).getroot()
            c.check("robots", root.tag == f"{{{SITEMAP_NS}}}urlset", f"sitemap root is {root.tag}")
            locs = [e.text.strip() for e in root.findall(f"{{{SITEMAP_NS}}}url/{{{SITEMAP_NS}}}loc")]
            expected = [PAGES["home"][1], PAGES["privacy"][1]]
            c.check("robots", locs == expected, f"sitemap locs {locs}, expected {expected}")
            c.check("robots", locs == canonicals, f"sitemap locs {locs} differ from canonicals {canonicals}")
        except ET.ParseError as exc:
            c.check("robots", False, f"sitemap.xml does not parse: {exc}")

    # pages config
    cname = ROOT / "CNAME"
    c.check("pages-config", cname.is_file() and cname.read_text().strip() == "zegzie.nl",
            "CNAME must be exactly zegzie.nl")
    c.check("pages-config", (ROOT / ".nojekyll").is_file(), ".nojekyll is missing")

    if c.failures:
        for group, messages in c.failures.items():
            print(f"FAIL [{group}] {len(messages)}")
            for m in messages:
                print(f"  - {m}")
        print(f"{sum(len(m) for m in c.failures.values())} failed, {c.passed} passed")
        return 1
    print(f"OK {c.passed} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
