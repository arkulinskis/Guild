"""Public pages for search engines and for sharing: /learn (the list) and /learn/<number>-<name>.

Plain HTML with five sample questions per module, answers folded, the public source linked, the unofficial notice on every
page, and a button that opens the module in the app without an account (#try/<number>). Only modules on recruiting and
general knowledge get a page (PUBLIC). The pages join /sitemap.xml by wrapping seo_routes.sitemap_xml, so a rebuild of
that generated file changes nothing here."""
import html
import json
import re

import anvil
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import seo_routes

PUBLIC = (1, 4, 5, 8, 10, 16, 19, 23, 31, 32, 33, 34, 35, 36, 37, 38, 39)
SAMPLES = 5
SKIP = re.compile(r"^(Scenario|Common mix-up)\b", re.I)


def slug(col):
    words = re.sub(r"[^a-z0-9]+", "-", str(col["title"] or "").lower()).strip("-")
    return "%d-%s" % (col["position"] or 0, words[:60].strip("-"))


def modules():
    return [c for c in app_tables.collections.search(tables.order_by("position"), published=True) if c["position"] in PUBLIC]


def samples(col):
    """(parts, five questions spread over them): from each part in turn, skipping worked scenarios."""
    parts = list(app_tables.quizzes.search(tables.order_by("position"), collection=col, published=True))
    lists = [[q for q in app_tables.questions.search(tables.order_by("position"), quiz=p) if not SKIP.match(q["text"] or "")] for p in parts]
    out, i = [], 0
    while len(out) < SAMPLES and any(len(rows) > i for rows in lists):
        for rows in lists:
            if len(rows) > i and len(out) < SAMPLES:
                out.append(rows[i])
        i += 1
    return parts, out


CSS = """:root{--bg:#24282B;--panel:#1E2225;--ink:#E8EEF0;--muted:#B4BEC4;--line:#59626A;--go:#39D353;--on:#000;--note:#FF9F1C}
@media (prefers-color-scheme:light){:root{--bg:#D9DEE1;--panel:#fff;--ink:#1B1F22;--muted:#4B555C;--line:#7F888F;--go:#146426;--on:#fff;--note:#8F5100}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 "IBM Plex Sans Condensed","Roboto Condensed","Arial Narrow",Arial,sans-serif;border-top:4px solid var(--go)}
.w{max-width:820px;margin:0 auto;padding:28px 18px 48px}a{color:var(--go);text-underline-offset:3px}h1,h2{font-family:"Roboto Condensed","Arial Narrow",Arial,sans-serif;text-transform:uppercase;line-height:1.05;text-wrap:balance}
h1{font-size:clamp(2rem,6vw,3.3rem);margin:22px 0 12px}h2{font-size:1.4rem;margin:36px 0 8px}.m{color:var(--muted)}
.go{display:inline-block;background:var(--go);color:var(--on);font-weight:700;padding:13px 20px;text-decoration:none;margin:12px 0}
details{border-top:2px solid var(--line);padding:14px 0}details:last-of-type{border-bottom:2px solid var(--line)}summary{cursor:pointer;font-weight:700;font-size:1.12rem}details p{margin:8px 0 0}
.n{border-left:6px solid var(--note);padding:4px 0 4px 14px;margin:30px 0 0;font-size:.95rem}ul{padding-left:20px}li{margin:7px 0}"""

NOTICE = ("<p class=\"n\">CAF Guide is an unofficial study project by a civilian. It is not a site of the Department of National Defence or the "
          "Canadian Armed Forces and is not endorsed by them. For official and current information, go to "
          "<a href=\"https://www.canada.ca/\">canada.ca</a>.</p>")


def _page(o, path, title, desc, body, ld=None):
    e = html.escape
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<title>%s</title><meta name=\"description\" content=\"%s\"><link rel=\"canonical\" href=\"%s\"><meta property=\"og:title\" content=\"%s\">"
            "<meta property=\"og:description\" content=\"%s\"><meta property=\"og:image\" content=\"%s/_/theme/og-image.png\">%s<style>%s</style></head>"
            "<body><div class=\"w\"><p class=\"m\"><a href=\"%s/\">CAF Guide</a>, an unofficial study guide</p>%s%s</div></body></html>") % (
        e(title), e(desc), e(o + path), e(title), e(desc), e(o),
        "<script type=\"application/ld+json\">%s</script>" % json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") if ld else "",
        CSS, e(o), body, NOTICE)


def index_html(o):
    rows = "".join("<li><a href=\"%s/learn/%s\">%s</a><br><span class=\"m\">%s</span></li>" % (
        html.escape(o), html.escape(slug(c)), html.escape(c["title"] or ""), html.escape(c["description"] or "")) for c in modules())
    return _page(o, "/learn", "Canadian Armed Forces study questions by topic | CAF Guide",
                 "Free sample questions and answers about the Canadian Armed Forces: joining, ranks, abbreviations, the services and history. Unofficial.",
                 "<h1>Study questions about the Canadian Armed Forces</h1><p>Five sample questions per topic, each written from a public source. "
                 "Answer in your head first, then open the answer.</p><ul>%s</ul>" % rows)


def module_html(o, col):
    e = html.escape
    parts, qs = samples(col)
    total = sum(p["card_count"] or 0 for p in parts)
    link = "%s/#try/%d" % (o, col["position"])
    src = next((p["source"] for p in parts if str(p["source"] or "").startswith("https://")), "")
    cards = "".join("<details><summary>%s</summary><p>%s</p>%s</details>" % (
        e(q["text"] or ""), e(q["answer"] or ""), "<p class=\"m\">%s</p>" % e(q["explanation"]) if q["explanation"] else "") for q in qs)
    body = ("<h1>%s</h1><p>%s</p><h2>Can you answer these?</h2>%s<p><a class=\"go\" href=\"%s\">Study all %d cards, no account needed</a></p>"
            "<h2>What the module covers</h2><ul>%s</ul>%s<p><a href=\"%s/learn\">More topics</a></p>") % (
        e(col["title"] or ""), e(col["description"] or ""), cards, e(link), total,
        "".join("<li>%s</li>" % e(re.sub(r"^Part \d+ · ", "", p["title"] or "")) for p in parts),
        "<p class=\"m\">Written from: <a href=\"%s\">%s</a></p>" % (e(src), e(src.split("/")[2])) if src else "", e(o))
    ld = {"@context": "https://schema.org", "@type": "LearningResource", "name": col["title"], "description": col["description"] or "",
          "url": "%s/learn/%s" % (o, slug(col)), "learningResourceType": "Flashcards", "inLanguage": "en", "isAccessibleForFree": True}
    return _page(o, "/learn/" + slug(col), "%s: study questions | CAF Guide" % (col["title"] or ""),
                 "%s Sample questions with answers, from public sources. Unofficial." % (col["description"] or ""), body, ld)


def _html(text, status=200):
    return anvil.server.HttpResponse(status, anvil.BlobMedia("text/html; charset=utf-8", text.encode("utf-8")),
                                     headers={"Cache-Control": "public, max-age=3600" if status == 200 else "no-store"})


def _find(name):
    m = re.match(r"^(\d{1,4})(?:-|$)", str(name or ""))
    n = int(m.group(1)) if m else None
    return next((c for c in modules() if c["position"] == n), None) if n is not None else None


_plain_sitemap = seo_routes.sitemap_xml


def _sitemap_with_modules(o):
    text = _plain_sitemap(o)
    try:
        paths = ["/learn"] + ["/learn/" + slug(c) for c in modules()]
    except Exception as e:  # the sitemap must not fail because of this extra: serve the plain one and say why in the log
        print("learn_pages sitemap failed: %r" % (e,))
        return text
    rows = "".join("<url><loc>%s%s</loc><priority>0.6</priority></url>\n" % (html.escape(o), html.escape(p)) for p in paths)
    return text.replace("</urlset>", rows + "</urlset>")


setattr(seo_routes, "sitemap_xml", _sitemap_with_modules)  # seo_sitemap() looks the name up when it is called

ROUTE = getattr(anvil.server, "route", None)
if ROUTE:  # the same guard as seo_routes: older server runtimes have no routes
    @ROUTE("/learn")
    def learn_index(**params):
        return _html(index_html(seo_routes.origin()))

    @ROUTE("/learn/:name")
    def learn_module(name=None, **params):
        o, col = seo_routes.origin(), _find(name)
        if col is None:
            return _html(_page(o, "/learn", "Topic not found | CAF Guide", "This topic is not in the guide.",
                               "<h1>That topic isn't here</h1><p>See <a href=\"%s/learn\">every topic</a>.</p>" % html.escape(o)), 404)
        return _html(module_html(o, col))
