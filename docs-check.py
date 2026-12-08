#!/usr/bin/env python3
"""Check the RISE site before publishing.

Run it from the repository root:   python3 docs-check.py

It reads every content file and reports what Jekyll will not: references
to files that do not exist, missing images, missing required fields,
navigation pointing at pages that are not there, and front matter using a
field name Jekyll reserves for itself. Needs Python 3 and PyYAML.
"""
import pathlib, re, sys, yaml

SITE = pathlib.Path(__file__).resolve().parent
problems = []
notes = []


def P(kind, where, msg):
    problems.append((kind, where, msg))


def N(where, msg):
    notes.append((where, msg))


def split_fm(path):
    t = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    if not m:
        return None, t
    try:
        return yaml.safe_load(m.group(1)) or {}, m.group(2)
    except yaml.YAMLError as e:
        P("yaml", path.name, f"front matter will not parse: {e}")
        return None, m.group(2)


cfg, _ = split_fm(SITE / "_config.yml") if False else (yaml.safe_load((SITE / "_config.yml").read_text()), "")

# ---------------------------------------------------------------- collections
coll = {}
# Every slug with a file, including the unpublished ones. A reference to a
# person who exists but has not approved their text yet is not a broken
# reference, and saying "has no file" about a file that is sitting right
# there sends whoever reads it looking for the wrong problem.
on_disk = {}
for name in ("projects", "people", "publications", "partners"):
    coll[name] = {}
    on_disk[name] = set()
    for f in sorted((SITE / f"_{name}").glob("*.md")):
        fm, body = split_fm(f)
        if fm is None:
            continue
        on_disk[name].add(f.stem)
        if fm.get("published") is False:      # templates and drafts
            continue
        coll[name][f.stem] = (fm, body, f)

posts = {}
for f in sorted((SITE / "_posts").glob("*.md")):
    fm, body = split_fm(f)
    if fm is None:
        continue
    posts[f.stem] = (fm, body, f)

print(f"projects {len(coll['projects'])}  people {len(coll['people'])}  "
      f"publications {len(coll['publications'])}  partners {len(coll['partners'])}  "
      f"posts {len(posts)}")

# -------------------------------------------------------- required front matter
REQUIRED = {
    "projects": ["title", "summary"],
    "people": ["name", "role"],
    "publications": ["title", "year"],
    "partners": ["name"],
}
for cname, items in coll.items():
    for slug, (fm, body, f) in items.items():
        for key in REQUIRED[cname]:
            if not fm.get(key):
                P("frontmatter", f"_{cname}/{slug}.md", f"missing `{key}`")

for slug, (fm, body, f) in posts.items():
    if not fm.get("title"):
        P("frontmatter", f"_posts/{slug}.md", "missing `title`")

# ------------------------------------------------------------ cross-references
def _unpub_partner_msg(key, v):
    """An unpublished partner is a problem, not a note, unlike an unpublished
    person. `_includes/partners.html` has no "skip it" branch: it falls
    through to `<span class="unknown">{{ key }}</span>`, so the reference
    prints the raw slug on the live page straight away, rather than waiting
    quietly for the file to go live. Written 22 Nov 2026, when ClimateWorks
    and the Global Industry Hub were taken off the site with their files
    kept, which made this reachable for the first time."""
    return (f"`{key}` names '{v}', whose file is `published: false` - the tile "
            f"cannot render, so the page prints the bare slug instead")


# which key in which collection points at which other collection
XREF = [
    ("projects",     "people",    "people"),
    ("projects",     "clients",   "partners"),
    ("projects",     "partners",  "partners"),
    ("publications", "people",    "people"),
    ("publications", "projects",  "projects"),
    ("publications", "partners",  "partners"),
    ("people",       "projects",  "projects"),
]
for src, key, target in XREF:
    for slug, (fm, body, f) in coll[src].items():
        vals = fm.get(key) or []
        if isinstance(vals, str):
            P("xref", f"_{src}/{slug}.md", f"`{key}` is a string, should be a list")
            vals = [vals]
        for v in vals:
            if v in coll[target]:
                continue
            # `rise` is a partner key with no file behind it on purpose:
            # _includes/partners.html writes that tile itself and points it at
            # the home page, because a file would give RISE a partner page of
            # its own and list it on /partners/ among the organisations we
            # work with. The rule just above this loop's block checks where it
            # is allowed to appear.
            if target == "partners" and v == "rise":
                continue
            if v in on_disk[target]:
                if target == "partners":
                    P("xref", f"_{src}/{slug}.md", _unpub_partner_msg(key, v))
                else:
                    N(f"_{src}/{slug}.md",
                      f"`{key}` names {v}, whose file is still unpublished, so the "
                      "link will appear on its own once that file goes live")
            else:
                P("xref", f"_{src}/{slug}.md",
                  f"`{key}` points at '{v}', which has no file in _{target}/")

for slug, (fm, body, f) in posts.items():
    for key, target in (("projects", "projects"), ("people", "people"),
                        ("publications", "publications"), ("partners", "partners")):
        vals = fm.get(key) or []
        if isinstance(vals, str):
            vals = [vals]
        for v in vals:
            if v in coll[target]:
                continue
            # `rise` is a partner key with no partner file, by design -
            # partners.html writes that tile itself. The collections loop
            # above has exempted it all along; this loop had not, so the
            # same front matter passed on a publication and failed on a
            # post. Found on 8 Dec 2026 by a post that listed RISE among
            # its partners, which publications had been doing since 7 Dec.
            if target == "partners" and v == "rise":
                continue
            # Same distinction the collections loop above makes, which this
            # loop was missing until 22 Nov 2026: a file that exists but is
            # unpublished is not a file that is absent, and saying "has no
            # file" about one sitting on disk sends the reader hunting for
            # the wrong problem - which is the whole reason `on_disk` exists.
            if v in on_disk[target]:
                if target == "partners":
                    P("xref", f"_posts/{slug}.md", _unpub_partner_msg(key, v))
                else:
                    N(f"_posts/{slug}.md",
                      f"`{key}` names {v}, whose file is still unpublished, so the "
                      "link will appear on its own once that file goes live")
            else:
                P("xref", f"_posts/{slug}.md",
                  f"`{key}` points at '{v}', which has no file in _{target}/")

# ------------------------------------------------- data files referencing slugs
svc = yaml.safe_load((SITE / "_data/expertise.yml").read_text()) or []
for s in svc:
    # The question is what heads the field on the page; the title is the
    # method, and it reads as a label under it. A field that loses its
    # question silently falls back to the method name, which is the old page
    # and gives no sign that anything is missing.
    if not (s.get("question") or "").strip():
        P("data", "_data/expertise.yml",
          f"the field '{s.get('title')}' has no `question`. The page heads "
          "each field with the question a client arrives with.")
    elif not s["question"].rstrip().endswith("?"):
        P("data", "_data/expertise.yml",
          f"`question` for '{s.get('title')}' does not end in a question "
          "mark. It is meant to be the question, not a restatement.")
    ex = s.get("example")
    if ex and ex not in coll["projects"]:
        P("xref", "_data/expertise.yml", f"example '{ex}' has no file in _projects/")

# The four ways work starts. Each card claims a way of working and then names
# projects that began that way, which is the only thing that keeps the card
# from being a brochure line. So the slugs are checked hard: a card pointing at
# a project that is not there would render as a card with one example, or
# none, and nobody would notice.
eng = yaml.safe_load((SITE / "_data/engagement.yml").read_text()) or []
_eng_ids = set()
_eng_examples = set()
for e in eng:
    where = f"entry '{e.get('title', '?')}'"
    # `label` is required since W6 (1 Nov 2026): it names the strand of
    # /approach/ the card belongs to, and a card without one sits in the grid
    # with a gap where its neighbours have a line.
    for key in ("id", "label", "title", "action", "subject", "body"):
        if not e.get(key):
            P("data", "_data/engagement.yml", f"{where} has no `{key}`")
    if e.get("id") in _eng_ids:
        P("data", "_data/engagement.yml", f"duplicate id '{e['id']}'")
    _eng_ids.add(e.get("id"))

    exs = e.get("examples") or []
    for ex in exs:
        if ex not in coll["projects"]:
            P("xref", "_data/engagement.yml",
              f"{where} gives the example '{ex}', which has no file in _projects/")
    if len(exs) < 2:
        P("data", "_data/engagement.yml",
          f"{where} has {len(exs)} worked example(s) and W6 requires two. "
          "A card that describes a way of working and shows two projects "
          "that began that way is a claim a visitor can check.")
    # No project on two cards (W6). Six cards sharing a pool of fifteen
    # projects can repeat without anyone noticing, and a project offered as
    # the example of two different ways in says neither clearly.
    for ex in exs:
        if ex in _eng_examples:
            P("data", "_data/engagement.yml",
              f"{where} gives '{ex}', which another card already uses. W6 "
              "asks for a different pair on every card.")
        _eng_examples.add(ex)

# "Where we work" (T1). Since 2 Nov 2026 the band shows two places, Climate
# Lab today and dieHausWirtschaft from 2027, and the page loops `places`. The
# old shape put name/text/address/link at the top level, so a file left half
# converted would render a band with a heading and nothing under it; that is
# the first thing checked. The images stayed at the top level, because they
# belong to the band rather than to one place.
_place = yaml.safe_load((SITE / "_data/place.yml").read_text()) or {}
if not _place.get("places"):
    P("data", "_data/place.yml",
      "no `places` list. /team/ loops `places` since 2 Nov 2026; the old "
      "shape with `name` and `text` at the top level renders an empty band.")
for _pl in _place.get("places") or []:
    _pw = f"place '{_pl.get('name', '?')}'"
    for key in ("name", "text", "address", "link"):
        if not _pl.get(key):
            P("data", "_data/place.yml", f"{_pw} has no `{key}`")
    _lk = _pl.get("link") or {}
    if _lk and not (_lk.get("label") and _lk.get("url")):
        P("data", "_data/place.yml", f"{_pw} has a `link` without both `label` and `url`")
# Every photograph of a place carries its credit: these are other people's
# pictures of other people's rooms, and R7 says a photograph without one
# should not be on the site.
for _im in _place.get("images") or []:
    for key in ("src", "slot", "alt", "caption", "credit"):
        if not _im.get(key):
            P("data", "_data/place.yml",
              f"image '{_im.get('src', '?')}' has no `{key}`")
    if _im.get("slot") not in (None, "wide", "small"):
        P("data", "_data/place.yml",
          f"image '{_im.get('src')}' has slot '{_im['slot']}'; T1 has `wide` (16:9) and `small` (3:2)")

# The six homepage facts (F1). Each figure on that band is a claim about the
# world with a paper behind it, and the whole point of the band is that a
# visitor can follow any number to the work it came from. A `publication` slug
# with no file behind it would render as a dead link under a headline figure,
# which is worse than no figure at all - so it fails rather than warns.
facts = yaml.safe_load((SITE / "_data/facts.yml").read_text()) or []
_f_seen = set()
for f in facts:
    where = f"fact '{f.get('perspective', '?')}'"
    for key in ("perspective", "value", "say", "sources"):
        if not f.get(key):
            P("data", "_data/facts.yml", f"{where} has no `{key}`")
    if f.get("perspective") in _f_seen:
        P("data", "_data/facts.yml", f"duplicate perspective '{f['perspective']}'")
    _f_seen.add(f.get("perspective"))
    for s in f.get("sources") or []:
        if not s.get("label"):
            P("data", "_data/facts.yml", f"{where} has a source with no `label`")
        slug = s.get("publication")
        if not slug:
            P("data", "_data/facts.yml", f"{where} has a source with no `publication`")
        elif slug not in coll["publications"]:
            P("xref", "_data/facts.yml",
              f"{where} cites '{slug}', which has no file in _publications/")

tst = yaml.safe_load((SITE / "_data/testimonials.yml").read_text()) or []
seen_ids = set()
for t in tst:
    if not t.get("id"):
        P("data", "_data/testimonials.yml", f"entry for {t.get('name')} has no `id`")
    elif t["id"] in seen_ids:
        P("data", "_data/testimonials.yml", f"duplicate id '{t['id']}'")
    else:
        seen_ids.add(t["id"])

# index.md picks testimonials by id
idx = (SITE / "index.md").read_text()
m = re.search(r'testimonials\.html only="([^"]+)"', idx)
if m:
    for k in m.group(1).split(","):
        if k.strip() not in seen_ids:
            P("data", "index.md", f"testimonial id '{k.strip()}' does not exist")

# home page partner tiles
m = re.search(r'assign shown = "([^"]+)" \| split', idx)
if m:
    for k in m.group(1).split(","):
        if k.strip() not in coll["partners"]:
            P("xref", "index.md", f"partner tile '{k.strip()}' has no file in _partners/")

# The home page's tile list is not a collection front-matter field, so the two
# loops above do not see it. Same rule, same message.
_unpub_partners = on_disk["partners"] - set(coll["partners"])
if _unpub_partners and m:
    for k in m.group(1).split(","):
        if k.strip() in _unpub_partners:
            P("xref", "index.md", _unpub_partner_msg("partner tile", k.strip()))

# Partner files do not need a `slug` field: Jekyll derives one from the
# filename, which is what every `where: "slug", key` lookup in the templates
# finds. What this catches is a file that sets `slug:` to something else,
# because front matter overrides the derived value. Such a partner would
# disappear from the tiles, from the partner names in a facts box and from
# its own cross-references, with nothing printed anywhere. No file sets it
# today, so this is silent - silent, not dead.
for slug, (fm, body, f) in coll["partners"].items():
    if fm.get("slug") and fm["slug"] != slug:
        P("data", f"_partners/{slug}.md", f"`slug` says '{fm['slug']}' but the filename says '{slug}'")

# --------------------------------------------------- every page has a layout
# A collection document with no layout is rendered by Jekyll as raw text: no
# stylesheet, no navigation, no header. It looks fine locally and broken live.
rules = {(r.get("scope") or {}).get("type"): (r.get("values") or {}).get("layout")
         for r in (cfg.get("defaults") or [])}
for cname, items in coll.items():
    for slug, (fm, body, f) in items.items():
        if not fm.get("layout") and not rules.get(cname):
            P("layout", f"_{cname}/{slug}.md",
              "no layout, and _config.yml has no defaults rule for "
              f"`{cname}` - Jekyll will render this as unstyled raw text")
            break
for slug, (fm, body, f) in posts.items():
    if not fm.get("layout") and not rules.get("posts"):
        P("layout", f"_posts/{slug}.md", "no layout and no defaults rule for posts")
        break
for cname in coll:
    lay = rules.get(cname)
    if lay and not (SITE / "_layouts" / f"{lay}.html").exists():
        P("layout", "_config.yml", f"`{cname}` defaults to layout `{lay}`, which does not exist")

# ----------------------------------------- front matter that Jekyll shadows
# Jekyll gives every document its own url, path, id, collection, date,
# excerpt, content and output. A front matter key of the same name is
# silently ignored, which is how every partner page came to link to itself.
SHADOWED = {"url", "path", "id", "collection", "excerpt", "content", "output", "next", "previous"}
for cname, items in coll.items():
    for slug, (fm, body, f) in items.items():
        for key in fm:
            if key in SHADOWED:
                P("shadowed", f"_{cname}/{slug}.md",
                  f"`{key}` is a built-in Jekyll field and will be ignored - rename it")

# ------------------------------------------------------------------- assets
asset_re = re.compile(r'(?:^|[\s"\'(:])(/assets/[A-Za-z0-9._/\-]+)')
all_text = []
# Root-level .html pages belong here as much as the .md ones. They were
# missing until 11 Nov 2026, which made expertise.html, projects.html,
# join.html and 404.html invisible to every check that reads this list:
# assets they reference were reported unused, classes they carry were
# reported unstyled, and links they contain were never validated. The gap
# surfaced when a new .html page's own image and CSS class were both
# reported as unreferenced.
for p in [f for f in SITE.glob("*.md") if f.name != "README.md"] + \
         list(SITE.glob("*.html")) + list(SITE.glob("_data/*.yml")) + \
         list(SITE.glob("_includes/*.html")) + list(SITE.glob("_layouts/*.html")) + \
         [SITE / "_config.yml"] + \
         [f for c in coll.values() for (_, _, f) in c.values()] + \
         [f for (_, _, f) in posts.values()]:
    all_text.append((p, p.read_text()))

referenced = set()
def strip_comments(t):
    """A commented-out asset path is not a reference."""
    out = []
    for line in t.splitlines():
        ls = line.lstrip()
        if ls.startswith("#") or ls.startswith("<!--"):
            continue
        out.append(line)
    return "\n".join(out)

for p, t in all_text:
    for m in asset_re.finditer(strip_comments(t)):
        path = m.group(1)
        referenced.add(path)
        f = SITE / path.lstrip("/")
        if not f.exists():
            P("asset", str(p.relative_to(SITE)), f"missing file {path}")

# logo filenames are assembled in the template, not written out in full
for slug, (fm, body, f) in coll["partners"].items():
    logo = fm.get("logo")
    if not logo:
        N("partners", f"{slug} has no logo")
        continue
    # Q2, 4 Nov 2026: these three lines used to sit at the end of the
    # picture-coverage loop below, after its `continue`, reading whatever
    # `slug` and `logo` this loop had left behind. They never ran, so no
    # logo was ever marked as referenced and 43 of the 52 "not referenced"
    # notes were about files the site uses on every partner page.
    path = "/assets/img/partners/" + logo
    referenced.add(path)
    if not (SITE / path.lstrip("/")).exists():
        P("asset", f"_partners/{slug}.md", f"logo file missing: {path}")

# Every project, publication and post should carry at least one image: a
# figure from the work for a project or paper, a photograph for an event.
# This is a note rather than an error - a page without one still builds, it
# just reads as a wall of text, which is what this is here to prevent.
def _has_picture(fm, body):
    if fm.get("hero") or (fm.get("figures") or []):
        return True
    # a figure written straight into the body counts too
    return "<figure" in body or "![" in body

# Themes are a closed vocabulary. An unknown slug is an error, not a note:
# it silently drops the item out of every filter, which is exactly how the
# fifteen single-use tags this replaced became useless.
_theme_slugs = {t["slug"] for t in (yaml.safe_load((SITE / "_data/themes.yml").read_text()) or [])}
_theme_use = {s: 0 for s in _theme_slugs}
for kind in ("projects", "publications"):
    for slug, (fm, body, f) in coll.get(kind, {}).items():
        for t in (fm.get("themes") or []):
            if t not in _theme_slugs:
                P("themes", f"_{kind}/{slug}.md",
                  f"theme '{t}' is not in _data/themes.yml")
            else:
                _theme_use[t] += 1
_unused = [s for s, n in _theme_use.items() if n == 0]
if _unused:
    N("themes", f"declared but never used: {', '.join(sorted(_unused))}")
_thin = [f"{s} ({n})" for s, n in sorted(_theme_use.items()) if 0 < n < 3]
if _thin:
    N("themes", "used fewer than three times - a label rather than a theme: "
                + ", ".join(_thin))

# Reported as one line per kind rather than one per page: sixty separate
# notes would bury everything else, and the useful number here is the gap.
_want_pics = {
    "projects":     ("project", "a figure from the work - intervention logic, key results"),
    "publications": ("publication", "a selection of figures from the paper"),
    "posts":        ("post", "a figure from the project or paper, or a photograph for an event"),
}
for kind, (singular, wanted) in _want_pics.items():
    if kind == "posts":
        items = {p.stem: split_fm(p) for p in sorted((SITE / "_posts").glob("*.md"))}
        bare = [s for s, (fm, body) in items.items() if not _has_picture(fm or {}, body)]
        total = len(items)
    else:
        items = coll.get(kind, {})
        bare = [s for s, (fm, body, f) in items.items() if not _has_picture(fm, body)]
        total = len(items)
    if bare:
        shown = ", ".join(sorted(bare)[:6])
        more = f", +{len(bare) - 6} more" if len(bare) > 6 else ""
        N("figures", f"{len(bare)} of {total} {kind} have no image - wanted: "
                     f"{wanted}\n      {shown}{more}")

for slug, (fm, body, f) in coll["people"].items():
    por = fm.get("portrait")
    if por:
        referenced.add(por)
        if not (SITE / por.lstrip("/")).exists():
            P("asset", f"_people/{slug}.md", f"portrait missing: {por}")

# unused images (informational only)
on_disk = {("/" + str(f.relative_to(SITE))) for f in (SITE / "assets").rglob("*")
           if f.is_file() and f.suffix.lower() in
           (".jpg", ".jpeg", ".png", ".svg", ".webp", ".gif", ".pdf")}
for f in sorted(on_disk - referenced):
    N("assets", f"not referenced anywhere: {f}")

# ------------------------------------------------------------- internal links
pages = {"/"}
hidden_pages = set()
# Both extensions: Jekyll builds a top-level page from either, and the pages
# that are pure layout deliberately live in .html so kramdown never sees them.
for p in sorted(list(SITE.glob("*.md")) + list(SITE.glob("*.html"))):
    fm, _ = split_fm(p)
    if not fm or not fm.get("permalink"):
        continue
    if fm.get("published") is False:
        hidden_pages.add(fm["permalink"])   # exists, deliberately not built
    else:
        pages.add(fm["permalink"])
for slug in coll["projects"]:
    pages.add(f"/projects/{slug}/")
for slug in coll["people"]:
    pages.add(f"/team/{slug}/")
for slug in coll["publications"]:
    pages.add(f"/publications/{slug}/")
for slug in coll["partners"]:
    pages.add(f"/partners/{slug}/")

# posts, whose permalink is /news/:year/:title/ - the filename carries both.
#
# An unpublished post goes to `hidden_pages` rather than `pages`, which it
# did not until 7 Dec 2026. `posts` keeps unpublished files, unlike `coll`,
# so every retired post's URL was being counted as a page that exists: a
# link to one validated here and 404'd on the site, silently, which is the
# worst of both. The four `type: output` posts retired that day each had
# inbound links, and nothing said so.
#
# `hidden_pages` rather than an outright problem, because that is the
# treatment this file already chose for a link to an unpublished page: a
# note, since the link may be deliberate and behind a flag.
for slug, (fm, _b, _f) in posts.items():
    m = re.match(r"(\d{4})-\d{2}-\d{2}-(.+)", slug)
    if m:
        url = f"/news/{m.group(1)}/{m.group(2)}/"
        (hidden_pages if fm.get("published") is False else pages).add(url)

link_re = re.compile(r"""['"](/[A-Za-z0-9._/\-]*)['"]\s*\|\s*relative_url""")
for p, t in all_text:
    for m in link_re.finditer(t):
        target = m.group(1)
        if target.startswith("/assets/"):
            continue
        if target in hidden_pages:
            N("links", f"{p.relative_to(SITE)} links to {target}, a page that is "
                       "currently unpublished - fine if the link is behind a flag")
        elif target not in pages:
            P("link", str(p.relative_to(SITE)), f"links to {target}, which no page produces")

# The same check for links written plainly rather than through `relative_url`:
# `[text](/news/2026/…)` in a post body, or a literal `href="/join/"`. Those
# were never checked, and a post body is exactly where they are written by
# hand. `baseurl` is empty, so a root-relative link is the whole URL.
#
# Skipped: anything with Liquid in it, assets, and bare fragments.
_plain_link = re.compile(r"\]\((/[^)\s]*)\)|href=\"(/[^\"{}]*)\"")
for p, t in all_text:
    for m in _plain_link.finditer(t):
        target = (m.group(1) or m.group(2)).split("#")[0].split("?")[0]
        if not target or target.startswith("/assets/"):
            continue
        if not target.endswith("/"):
            target += "/"
        if target in hidden_pages:
            N("links", f"{p.relative_to(SITE)} links to {target}, a page that is "
                       "currently unpublished - fine if the link is behind a flag")
        elif target not in pages:
            P("link", str(p.relative_to(SITE)),
              f"links to {target}, which no page produces (written as a plain "
              "link rather than through `relative_url`)")

# The ids a nav fragment may point at. Most are written literally in a page
# or an include; the kind sections on /publications/ are not, because
# publist.html gives each one id="<kind>" from the data, so those are added
# from the publications themselves. Computed once, on first use.
_anchor_cache = None


def _anchors():
    global _anchor_cache
    if _anchor_cache is None:
        ids = set()
        for _f in list(SITE.glob("*.md")) + list(SITE.glob("*.html")) + \
                list((SITE / "_includes").glob("*.html")) + \
                list((SITE / "_layouts").glob("*.html")):
            ids |= set(re.findall(r'id="([^"{]+)"', _f.read_text()))
        ids |= {pb.get("kind") for _s, (pb, _b, _f) in coll["publications"].items()}
        _anchor_cache = {i for i in ids if i}
    return _anchor_cache


# nav entries. An entry is either a link (`url`) or a group (`items`); a
# group's children are links. Both shapes are checked, and a group with no
# children is flagged, because the header silently skips it.
def _check_nav(entry, parent=None):
    where = f"nav item '{entry.get('title', '?')}'"
    if parent:
        where = f"nav item '{parent}' > '{entry.get('title', '?')}'"
    if "items" in entry:
        kids = entry.get("items") or []
        if not kids:
            N("config", f"nav group '{entry.get('title','?')}' has no visible items "
                        "and is skipped by the header - fine if its pages are hidden")
        for kid in kids:
            _check_nav(kid, entry.get("title"))
    elif "url" in entry:
        # A nav url may carry a fragment: "Data & tools" points at
        # /publications/#data, which opens that page on its Data and tools
        # tab rather than being a page of its own (1 Nov 2026). The page and
        # the anchor are checked separately, because a fragment that names
        # nothing lands the reader at the top of the page with no sign that
        # anything was meant to happen.
        _url, _, _frag = entry["url"].partition("#")
        if _url not in pages:
            P("config", "_config.yml", f"{where} points at {entry['url']}, no such page")
        elif _frag and _frag not in _anchors():
            P("config", "_config.yml",
              f"{where} points at {entry['url']}, and nothing on the site "
              f"renders an #{_frag} to land on")
    else:
        P("config", "_config.yml", f"{where} has neither a url nor items")

for item in cfg.get("nav", []):
    _check_nav(item)

# ------------------------------------------------------------- jekyll/config
if "{%- seo" in (SITE / "_layouts/default.html").read_text() or "{% seo" in (SITE / "_layouts/default.html").read_text():
    if "jekyll-seo-tag" not in (cfg.get("plugins") or []):
        P("config", "_config.yml", "layout uses {% seo %} but jekyll-seo-tag is not in `plugins`")

for coll_name in ("projects", "people", "publications", "partners"):
    c = (cfg.get("collections") or {}).get(coll_name)
    if not c:
        P("config", "_config.yml", f"collection `{coll_name}` is not declared")
    elif not c.get("output"):
        P("config", "_config.yml", f"collection `{coll_name}` has output: false, pages will not be built")

for f in ("CNAME", ".gitignore", "404.html", "README.md", "Gemfile"):
    if not (SITE / f).exists():
        N("repo", f"no {f}")

# --------------------------------------------------------------------- people
# `works_on` is a closed vocabulary, the same theme slugs projects use. A typo
# would simply render the raw slug as a chip, which looks like a label nobody
# chose. `tagline` is capped because it has to fit on a card.
# _theme_slugs is already built further up, where project themes are checked.
for _slug, (_fm, _body, _f) in coll["people"].items():
    for _w in (_fm.get("works_on") or []):
        if _w not in _theme_slugs:
            P("people", f"_people/{_slug}.md",
              f"`works_on` names {_w}, which is not a theme in _data/themes.yml")
    # This cap has been raised twice, which is the sign that a character count
    # was never the thing worth checking. What matters is how it wraps, and
    # that is visual. So: a note once it is long enough to be worth a second
    # look on a card, and a failure only once it has clearly stopped being a
    # tagline and become a paragraph.
    _tag = _fm.get("tagline")
    if _tag and len(_tag) > 220:
        P("people", f"_people/{_slug}.md",
          f"`tagline` is {len(_tag)} characters. That is a paragraph; the body "
          "text is the place for it.")
    elif _tag and len(_tag) > 140:
        N(f"_people/{_slug}.md",
          f"`tagline` is {len(_tag)} characters, so it runs to several lines on "
          "a card. Fine on the profile; look at the team page before shipping it.")

    # `affil` is the one-line affiliation a team card shows, in acronyms:
    # "GBDI, EPFL" where `org` has "Global Building Data Initiative, EPFL".
    # Spelt out, it wraps and the whole grid grows to the height of the
    # longest one, which is the thing the short field exists to avoid. The
    # card falls back to `org` where `affil` is absent, so a missing one is a
    # note rather than a failure.
    # `rise_since` decides which of a person's publications the "With RISE or
    # GBDI" filter counts. A wrong year quietly moves work from one side of
    # that line to the other, and nothing on the page looks wrong, so the
    # value is checked for being a plausible year rather than a string, a
    # date, or a typo with a digit too many.
    _rs = _fm.get("rise_since")
    if _rs is not None:
        if not isinstance(_rs, int) or _rs < 1990 or _rs > 2100:
            P("people", f"_people/{_slug}.md",
              f"`rise_since` is {_rs!r}. It should be a bare year, like 2024: "
              "it is compared against each publication's `year`.")

    # An ORCID is an identifier, not a link: a wrong digit still resolves, to
    # somebody else's research record. The checksum is cheap to verify, so it
    # is, rather than trusting a number typed from an email.
    for _l in (_fm.get("links") or []):
        if _l.get("title") != "ORCID":
            continue
        _m = re.match(r"^https://orcid\.org/(\d{4})-(\d{4})-(\d{4})-(\d{3}[\dX])$",
                      (_l.get("url") or "").strip())
        if not _m:
            P("people", f"_people/{_slug}.md",
              f"ORCID link is `{_l.get('url')}`. It should read "
              "https://orcid.org/0000-0000-0000-0000, with the final "
              "character a digit or X.")
            continue
        _digits = "".join(_m.groups())
        _total = 0
        for _c in _digits[:15]:
            _total = (_total + int(_c)) * 2
        _check = (12 - _total % 11) % 11
        _expect = "X" if _check == 10 else str(_check)
        if _digits[15] != _expect:
            P("people", f"_people/{_slug}.md",
              f"ORCID {_l['url']} fails its own checksum: the last character "
              f"should be {_expect}. One digit is wrong somewhere, and a wrong "
              "ORCID points at a real stranger's publication record.")

    _af = _fm.get("affil")
    if _af and len(_af) > 40:
        P("people", f"_people/{_slug}.md",
          f"`affil` is {len(_af)} characters, which wraps on a team card. It is "
          "the short form, in acronyms; `org` is where the names are spelt out.")
    elif not _af and _fm.get("org"):
        N(f"_people/{_slug}.md",
          "no `affil`, so the team card falls back to the full `org`. Add the "
          "acronym form if that wraps.")

# `rise_tier` is derived, not decided. A publication is `core` when someone
# with `group: rise` is on it from their `rise_since` year, `extended` when
# that person is a collaborator instead, and `prior` when nobody on it was
# with RISE yet. It lives in the file because the list sorts on it and a
# template cannot sort on something it computes while rendering - which means
# it can drift the moment a `rise_since` or a `group` changes, or a person is
# added to a paper. So it is recomputed here and compared, every run.
#
# A tier outside the three is failed as well as a missing one: publist.html
# builds each year by selecting the three in turn, so a fourth value would
# drop the entry to the end of its year, which is a silent demotion rather
# than a visible error.
_TIERS = ("core", "extended", "prior")
_who = {s: (fm.get("rise_since"), fm.get("group"))
        for s, (fm, _b, _f) in coll["people"].items()}
for _slug, (_pb, _body, _f) in coll["publications"].items():
    _found = set()
    for _s in (_pb.get("people") or []):
        _y, _g = _who.get(_s, (None, None))
        if _y and (_pb.get("year") or 0) >= _y:
            _found.add("core" if _g == "rise" else "extended")
    _want = next((_t for _t in _TIERS if _t in _found), "prior")
    _have = _pb.get("rise_tier")
    if _have is None:
        P("publications", f"_publications/{_slug}.md",
          "no `rise_tier`. Run `python3 make-rise-flags.py` to write it.")
    elif _have not in _TIERS:
        P("publications", f"_publications/{_slug}.md",
          f"`rise_tier` is {_have!r}, which is not one of "
          f"{', '.join(_TIERS)}. Run `python3 make-rise-flags.py`.")
    elif _have != _want:
        P("publications", f"_publications/{_slug}.md",
          f"`rise_tier` says {_have}, but the people on it, their "
          f"`rise_since` years and their `group` say {_want}. "
          f"Run `python3 make-rise-flags.py`.")
    if "rise_work" in _pb:
        P("publications", f"_publications/{_slug}.md",
          "still carries `rise_work`, which `rise_tier` replaced on 31 Oct "
          "2026. Run `python3 make-rise-flags.py` to drop it.")

# `rise` at the head of a project's `partners`. RISE belongs in the list of
# organisations on its own project pages (Martin, 31 Oct 2026) - leaving it
# out read as though the work had nobody behind it - but only where RISE
# existed to do the work. Two projects ran entirely before it was founded and
# must not claim it. The rule is the one `rise_tier` uses on publications:
# the project runs to a core person's `rise_since` year or later.
#
# `rise` is not a file in _partners/; _includes/partners.html writes that tile
# itself and points it at the home page, so the unknown-key check below has to
# skip it as well.
_rise_people = {s for s, (fm, _b, _f) in coll["people"].items()
                if fm.get("group") == "rise" and fm.get("rise_since")}
for _slug, (_pr, _body, _f) in coll["projects"].items():
    _years = re.findall(r"\d{4}", str(_pr.get("years") or ""))
    _end = int(_years[-1]) if _years else 0
    _want = any(
        _s in _rise_people
        and _end >= coll["people"][_s][0]["rise_since"]
        for _s in (_pr.get("people") or [])
    )
    _parts = _pr.get("partners") or []
    _has = "rise" in _parts
    # `partners_omitted: true` is the deliberate exemption: a project whose
    # consortium is too large for any honest short list shows no tiles at all,
    # RISE included, and says so in `partners_note` instead. IEA EBC Annex 72
    # is the one case (27 countries).
    if _pr.get("partners_omitted"):
        if _parts:
            P("projects", f"_projects/{_slug}.md",
              "sets `partners_omitted` but still lists partners. It means no "
              "tiles at all; drop the list or drop the flag.")
        elif not _pr.get("partners_note"):
            P("projects", f"_projects/{_slug}.md",
              "sets `partners_omitted` with no `partners_note`. The page then "
              "says nothing at all about who else was on it. Say why the "
              "names are missing.")
    elif _want and not _has:
        P("projects", f"_projects/{_slug}.md",
          f"ran to {_end or 'an unreadable year'} with a RISE person on it, "
          "but `partners` does not open with `rise`. The project pages list "
          "RISE among the organisations from 31 Oct 2026.")
    elif _has and not _want:
        P("projects", f"_projects/{_slug}.md",
          f"lists `rise` in `partners`, but it ran to {_end or 'an unreadable year'} "
          "and no core RISE person was with RISE by then. Saying RISE did "
          "work it predates is the one error this rule exists to catch.")
    elif _has and _parts[0] != "rise":
        P("projects", f"_projects/{_slug}.md",
          "lists `rise` in `partners` but not first. The tile block reads as "
          "the organisations behind the project, and RISE leads it.")

# Publication thumbnails. Every entry should have one: the list draws a tile
# from front matter where a file is missing, so nothing looks broken, but a
# designed tile or a title page says more than a year and a kind label.
# A credit is required wherever the image is not RISE's own; that cannot be
# told from the front matter, so what is checked is that a credit, where
# given, is not empty.
for _slug, (_pb, _body, _f) in coll["publications"].items():
    _th = _pb.get("thumbnail")
    if not _th:
        N(f"_publications/{_slug}.md",
          "no `thumbnail`, so the list draws a tile from the front matter. "
          "A title page or a designed tile says more.")
    elif not (SITE / _th.lstrip("/")).exists():
        P("asset", f"_publications/{_slug}.md", f"thumbnail missing: {_th}")
    if "thumbnail_credit" in _pb and not (_pb.get("thumbnail_credit") or "").strip():
        P("publications", f"_publications/{_slug}.md",
          "`thumbnail_credit` is empty. Either name whose image it is, or "
          "remove the line.")

# ---------------------------------------------------------------- testimonials
# `short` is what the homepage shows where a full quote will not fit. It must
# be a verbatim substring of `quote`, never a paraphrase: a shortened quote
# that says something the person did not write is the one failure mode here
# that matters, and it is invisible once published. Whitespace is collapsed
# before comparing, because YAML folding rewraps both.
_tst = yaml.safe_load((SITE / "_data/testimonials.yml").read_text()) or []
for _e in _tst:
    _id = _e.get("id", "?")
    if not _e.get("short"):
        N("_data/testimonials.yml", f"{_id} has no `short`; the full quote is used everywhere")
        continue
    _s = re.sub(r"\s+", " ", _e["short"]).strip()
    _q = re.sub(r"\s+", " ", _e.get("quote", "")).strip()
    if _s not in _q:
        P("testimonial", "_data/testimonials.yml",
          f"{_id}: `short` is not a verbatim substring of `quote`. A shortened "
          "quote must never say something the person did not write.")

# -------------------------------------------------------------------- openings
# A job advertisement in Austria must state the minimum pay for the position
# with a time unit, so a published opening missing pay_min or pay_unit is a
# legal problem, not a cosmetic one. The rest of the fields are what the
# facts box at the top of the post renders. The template itself is
# published: false and so is not checked.
OPENING_FIELDS = ("deadline", "start", "duration", "hours",
                  "location", "pay_min", "pay_unit", "apply")
for _slug, (_fm, _body, _f) in posts.items():
    if _fm.get("type") != "opening":
        continue
    if _fm.get("published") is False:
        continue
    missing = [k for k in OPENING_FIELDS if not _fm.get(k)]
    if missing:
        P("opening", f"_posts/{_slug}.md",
          "published opening is missing " + ", ".join(f"`{k}`" for k in missing)
          + ". Austrian law requires the minimum pay and its time unit to be "
            "stated in a job advertisement; the other fields fill the facts box.")
    if _fm.get("pay_unit") and _fm["pay_unit"] not in ("month", "week", "hour"):
        P("opening", f"_posts/{_slug}.md",
          f"`pay_unit` is {_fm['pay_unit']}; it must be month, week or hour")
    if "x,xxx" in str(_fm.get("pay_min", "")):
        P("opening", f"_posts/{_slug}.md",
          "`pay_min` is still the placeholder from the template (H15)")
    # The PDF is the version an applicant prints and reads on a train. A link
    # to a file that is not in the repository is worse than no link: it looks
    # like the advert exists and cannot be opened.
    if _fm.get("pdf"):
        _pdf = SITE / str(_fm["pdf"]).lstrip("/")
        if not _pdf.exists():
            P("opening", f"_posts/{_slug}.md",
              f"`pdf` points at {_fm['pdf']}, which is not in the repository")
    # Austrian job adverts carry a Position ID here, and the adverts
    # themselves say an application without it in the subject line may not be
    # considered. The layout builds the mail subject from it.
    if not _fm.get("position_id"):
        N(f"_posts/{_slug}.md",
          "published opening has no `position_id`, so its mail link falls back "
          "to the headline as the subject line")

# ------------------------------------------------------------- social preview
# jekyll-seo-tag reads `image`, not `hero`. A page that sets a hero without an
# image still shares correctly, but with the generic site card instead of its
# own picture, which is almost never what was wanted. P1.4 chose the explicit
# second field over hand-writing meta tags, so this is the rule that keeps the
# two in step.
for _name in ("projects", "people", "publications", "partners"):
    for _slug, (_fm, _body, _f) in coll[_name].items():
        if _fm.get("hero") and not _fm.get("image"):
            N(f"_{_name}/{_slug}.md",
              "has `hero` but no `image`, so a shared link shows the generic "
              "RISE card rather than this page's own picture. Add "
              "`image:` with the same path.")
for _slug, (_fm, _body, _f) in posts.items():
    if _fm.get("hero") and not _fm.get("image"):
        N(f"_posts/{_slug}.md",
          "has `hero` but no `image`; a shared link shows the generic card")

_social = cfg.get("image")
if not _social:
    P("config", "_config.yml", "no site-wide `image`, so shared links have no picture")
elif not (SITE / _social.lstrip("/")).exists():
    P("config", "_config.yml", f"`image` points at {_social}, which does not exist")

# ----------------------------------------------------------------- placeholder
# R11: one placeholder for anything without a picture of its own, resolved by
# _includes/stockimg.html. It is one file, so this is one check - but a hard
# one, because every project card, project page and expertise field without an
# image falls through to it, and a missing file would break all of them at
# once rather than one page quietly.
_ph = "assets/img/placeholders/placeholder-project.webp"
if not (SITE / _ph).exists():
    P("placeholder", _ph,
      "missing. Every project, post or event without a `hero` falls back to "
      "this one file, so it cannot be absent.")

# _data/stock.yml held the eight texture photographs the fallback used to pick
# from by slug length. Nothing reads it since R11. The file is left in place in
# case the textures are wanted elsewhere, and said so here rather than being
# deleted quietly.
_stock_file = SITE / "_data/stock.yml"
if _stock_file.exists():
    _used = any("data.stock" in p.read_text()
                for p in SITE.glob("_includes/*.html"))
    if not _used:
        N("_data/stock.yml",
          "nothing reads this any more: the picture fallback is one "
          f"placeholder ({_ph}) since R11. Keep it only if the textures are "
          "wanted somewhere else.")

# ------------------------------------------------------------ related projects
# `related` names other projects by slug. A typo would simply render nothing,
# so it is checked here. Self-references are flagged too: the layout drops
# them, but they are always a mistake.
for slug, (pr, _body, _f) in coll["projects"].items():
    for other in (pr.get("related") or []):
        if other == slug:
            P("related", f"_projects/{slug}.md", "lists itself in `related`")
        elif other not in coll["projects"]:
            P("related", f"_projects/{slug}.md",
              f"`related` names {other}, which is not a project")

    # `short_title` is the link text wherever a project is named inside a
    # sentence: the engagement cards today, and anywhere else that needs a
    # name rather than a headline. The real titles run to a line and a half
    # ("Supporting the Development of a Roadmap for the Reduction of Whole
    # Life Carbon..."), which swamps a card. The cap is what fits on one line
    # of a card at the smallest column width; above it the point is lost.
    #
    # Raised from 34 to 38 on 30 October: the work order supplies "European
    # embodied carbon benchmarks", 35 characters, so 34 turned out to be a
    # number picked by eye rather than a limit anything actually hits. 38
    # still rejects a full project title, which is what the field exists to
    # prevent.

    # A project is not a citable work. Most of these were done with partners,
    # and a citation line on a project page invites someone to cite RISE for
    # work RISE contributed to rather than authored. Citations belong to
    # publications, which have authors, a venue and a DOI. These fields used
    # to render a "Cite as" row; the row is gone, so a file carrying them
    # again means someone is expecting one.
    for _k in [k for k in pr if k.startswith("cite_")]:
        P("projects", f"_projects/{slug}.md",
          f"`{_k}` is a citation field, and project pages do not carry a "
          "citation. If this project produced something citable, give it a "
          "file in _publications/ and cite it there.")

    _st = pr.get("short_title")
    if _st is None:
        N(f"_projects/{slug}.md",
          "no `short_title`, so anything naming this project inside a "
          "sentence falls back to the full title")
    elif len(_st) > 38:
        P("projects", f"_projects/{slug}.md",
          f"`short_title` is {len(_st)} characters, which is no longer short: "
          "it wraps in an engagement card. Keep it to a name.")

# -------------------------------------------------------- markdown vs. html
#
# Two bugs that reached the live site, and the rules that catch them.
#
# 1. kramdown only treats an HTML tag as a block-level element when it starts
#    at the beginning of the line. `<div markdown="1">` indented inside a
#    parent div is not recognised, so neither the markdown inside it nor the
#    tags themselves are processed, and the raw <div> and <li> end up visible
#    as text. That is exactly what happened to /expertise/. Every other
#    markdown="1" block on the site sits at column 0 and renders correctly.
#
# 2. A page that is pure layout - all HTML and Liquid, no markdown prose - has
#    nothing to gain from being a .md file and everything to lose, because it
#    is still run through kramdown. Such pages belong in .html, where Liquid
#    still runs but markdown does not.
for f in sorted(SITE.rglob("*.md")):
    rel = f.relative_to(SITE)
    if rel.parts[0] in ("_preview", "docs", "_site") or rel.name == "README.md":
        continue
    fm, body = split_fm(f)
    if fm is None:
        continue

    # Liquid comments are blanked first, keeping the line count, so that a
    # note *about* markdown="1" is not reported as an indented markdown="1".
    # Added 11 Nov 2026, when a comment explaining why a page avoids the
    # construct failed the check for containing the words. A rule that fires
    # on prose discussing it is the kind of false note Q2 removed.
    _scan = re.sub(r"\{%-?\s*comment\s*-?%\}.*?\{%-?\s*endcomment\s*-?%\}",
                   lambda m: re.sub(r"[^\n]", " ", m.group(0)), body, flags=re.S)
    for i, line in enumerate(_scan.split("\n"), 1):
        if 'markdown="1"' in line and line[:1].isspace():
            P("markdown", str(rel),
              f"line {i}: <div markdown=\"1\"> is indented. kramdown only parses "
              "block HTML that starts at column 0, so this block and its tags "
              "will render as visible text. Move it to column 0, or write the "
              "content as HTML and drop the markdown=\"1\".")

    # A line that begins with a year and a full stop is an ordered-list
    # marker to kramdown, not prose. `2023. Reaching climate neutrality...`
    # opens an <ol start="2023">, which silently cuts the paragraph or the
    # bullet in two: the reader sees a sentence end early and a fragment
    # begin on its own row, with nothing wrong in the source to point at.
    #
    # Found on 7 Dec 2026 on two live pages at once - the Agora project page,
    # where a bullet had become two list items, and the Zuhaib 2019 abstract,
    # where a sentence about a 2020 retrofit broke mid-clause. Both were
    # invisible in the markdown and obvious on the rendered page.
    #
    # Only years are flagged, 1800 to 2099, because a real ordered list
    # starts from a small number and a wrapped line almost never begins with
    # one. Comments are blanked first: a date at the start of a line inside a
    # note is not rendered and is not a problem.
    _nolist = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", " ", m.group(0)), body, flags=re.S)
    _nolist = re.sub(r"\{%-?\s*comment\s*-?%\}.*?\{%-?\s*endcomment\s*-?%\}",
                     lambda m: re.sub(r"[^\n]", " ", m.group(0)), _nolist, flags=re.S)
    for i, line in enumerate(_nolist.split("\n"), 1):
        mo = re.match(r"\s*((?:18|19|20)\d\d)\.\s+\S", line)
        if mo:
            P("markdown", str(rel),
              f"line {i}: starts with '{mo.group(1)}.', which kramdown reads as "
              "an ordered-list marker and not as prose. It will split the "
              "paragraph or bullet in two on the page. Rewrap the line so the "
              "year is not the first thing on it.")

    # Pure-layout page living as markdown.
    stripped = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    stripped = re.sub(r"\{%.*?%\}", "", stripped, flags=re.S)
    prose = re.findall(r"^(?:#{1,6} |[-*] |\d+\. |> )", stripped, re.M)
    has_html = re.search(r"^\s*<(div|section|main|ul|table|figure)\b", stripped, re.M)
    if has_html and not prose and rel.parent == pathlib.Path("."):
        N(str(rel), "is all HTML and Liquid with no markdown prose. It would be "
                    "safer as .html, where Liquid still runs but kramdown cannot "
                    "mangle the markup. (Keep the permalink when renaming.)")

# `hero_tone` is a lever with no users. Eight projects carried it until
# 31 Oct 2026, when Martin dropped the exceptions in favour of one consistent
# picture treatment. The mechanism is four lines in projectgrid.html and two
# in style.css and is kept for the next diagram hero that wants it, but an
# unused switch quietly rots, so it is counted here rather than forgotten.
_tone_users = [s for s, (pr, _b, _f) in coll["projects"].items()
               if "hero_tone" in pr]
if not _tone_users:
    N("_includes/projectgrid.html",
      "no project sets `hero_tone`, so the picture-treatment opt-out is "
      "carried but unused. Keep it for the next diagram hero, or remove it "
      "from projectgrid.html and the two `.no-tone` rules in style.css.")

# "the eight questions we answer" in _includes/engagement-more.html counts
# the fields in _data/expertise.yml. W6 specifies that sentence word for
# word, so the number is written out rather than computed, and this is what
# stops it going stale when a field is added or dropped.
_more = SITE / "_includes/engagement-more.html"
if _more.exists():
    _words = {"four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
              "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
    _m = re.search(r"See the (\w+) questions we answer", _more.read_text())
    _fields = len(yaml.safe_load((SITE / "_data/expertise.yml").read_text()) or [])
    if _m and _words.get(_m.group(1)) != _fields:
        P("data", "_includes/engagement-more.html",
          f"says \"{_m.group(1)} questions\" but _data/expertise.yml has "
          f"{_fields} fields.")

# ---------------------------------------------------------------- post types
# Every post's `type` has to be a slug in _data/post_types.yml (N1). The
# tabs, the card labels and the tile colours all read that file, so a post
# with a type nobody declared gets no tab, no label and a blank tile, and
# none of that shows up as an error.
_types = yaml.safe_load((SITE / "_data/post_types.yml").read_text()) or []
_slugs = {t.get("slug") for t in _types}
for _t in _types:
    for _k in ("slug", "label", "plural", "hash"):
        if not _t.get(_k):
            P("data", "_data/post_types.yml",
              f"type '{_t.get('slug', '?')}' has no `{_k}`")
for _slug, (_pb, _body, _f) in posts.items():
    # A parked post is not on the site, so its type need not be a live one.
    # The hiring announcement of 4 Nov 2026 is the case this was written for:
    # it was taken down and its `news` type went with it, and a parked file
    # should not hold a type open just by existing.
    if _pb.get("published") is False:
        continue
    _ty = _pb.get("type")
    if not _ty:
        P("data", f"_posts/{_slug}.md", "has no `type`")
    elif _ty not in _slugs:
        P("data", f"_posts/{_slug}.md",
          f"`type: {_ty}` is not a slug in _data/post_types.yml "
          f"({', '.join(sorted(s for s in _slugs if s))}).")
    # An event with no date cannot be placed in "Coming up" or carry a date
    # on its tile. A warning, not a failure: the COP31 session is waiting on
    # H8 for its day and has `event_month` instead, which is the honest
    # halfway house rather than a made-up date.
    if _ty == "event" and not (_pb.get("event_start") or _pb.get("event_month")):
        N(f"_posts/{_slug}.md",
          "is an event with no `event_start` and no `event_month`, so it "
          "cannot appear in \"Coming up\" and its tile carries no date.")

# ------------------------------------------------------ compound `where_exp`
# GitHub Pages runs Jekyll 3.10 on Liquid 4.0.4, whose `where_exp` takes one
# comparison and nothing more. Joining two with `and` raises
#
#   Liquid syntax error: Expected end_of_string but found id
#
# which is a parse error, so the whole site fails to build and the last good
# version stays live. That happened on 31 Oct 2026 and went unnoticed for six
# hours, because a failed Pages build is silent unless someone looks: the site
# does not break, it simply stops changing, and every merge after it looked
# fine and shipped nothing.
#
# Write it as chained filters instead, which is the same thing and parses:
#   | where_exp: "x", "x.a != 'one'" | where_exp: "x", "x.a != 'two'"
#
# This check exists because the local renderer is python-liquid, which accepts
# the compound form happily. Anything the two engines disagree about has to be
# caught here or it is caught by the deploy.
_WHERE_EXP = re.compile(r"where_exp\s*:\s*(\"[^\"]*\"|'[^']*')\s*,\s*(\"[^\"]*\"|'[^']*')")
for _f in sorted(SITE.glob("**/*.html")) + sorted(SITE.glob("*.md")):
    if any(p in _f.parts for p in ("_site", "docs", ".git")):
        continue
    for _m in _WHERE_EXP.finditer(_f.read_text()):
        _exp = _m.group(2)[1:-1]
        if re.search(r"\b(and|or)\b", _exp):
            P("liquid", str(_f.relative_to(SITE)),
              f"`where_exp` joins comparisons with and/or: {_exp}. Liquid 4 "
              "cannot parse that and the whole Pages build fails. Chain one "
              "`where_exp` per comparison instead.")

# ------------------------------------------------------ images, size and shape
# Q2, 4 Nov 2026, both notes rather than problems: neither breaks a page.
#
# Weight: a hero at a megabyte is paid for by every visitor on a phone, and
# nothing in the build warns about it. 300 KB is the line the order drew.
#
# Shape: an <img> without width and height leaves the browser no room to
# reserve, so the page jumps as each picture arrives. The attributes are the
# intrinsic pixel size; CSS still decides what is drawn.
_BIG = 300 * 1024
_heavy = []
for _f in sorted((SITE / "assets").rglob("*")):
    if _f.is_file() and _f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        _kb = _f.stat().st_size
        if _kb > _BIG:
            _heavy.append((_kb, "/" + str(_f.relative_to(SITE))))
if _heavy:
    _heavy.sort(reverse=True)
    N("images", f"{len(_heavy)} image(s) over {_BIG // 1024} KB, heaviest first:\n      "
      + "\n      ".join(f"{k // 1024:5} KB  {p}" for k, p in _heavy[:8])
      + (f"\n      ... and {len(_heavy) - 8} more" if len(_heavy) > 8 else ""))

_IMG = re.compile(r"<img\b[^>]*>", re.I)
_sizeless = []
for _p, _t in all_text:
    for _m in _IMG.finditer(_t):
        _tag = _m.group(0)
        if "width=" in _tag and "height=" in _tag:
            continue
        _src = re.search(r'src="([^"]*)"', _tag)
        _sizeless.append(f"{_p.relative_to(SITE)}: {(_src.group(1) if _src else _tag)[:56]}")
if _sizeless:
    N("images", f"{len(_sizeless)} <img> without both width and height, so the "
      "page shifts as each one loads:\n      " + "\n      ".join(sorted(_sizeless)[:8])
      + (f"\n      ... and {len(_sizeless) - 8} more" if len(_sizeless) > 8 else ""))

# ------------------------------------------------- classes nothing uses, both ways
# Q2, 4 Nov 2026. Feeds Q3, which deletes what these find. Notes, because
# neither direction is certain from text alone: a class may be built by
# script, and a rule may exist for a state only a visitor reaches.
_css_src = re.sub(r"/\*.*?\*/", "", (SITE / "assets/css/style.css").read_text(), flags=re.S)
_css_classes = set(re.findall(r"\.([A-Za-z][\w-]*)", _css_src))
# A class attribute in this repo is often half Liquid:
# `class="pcard{% if lead %} pcard-lead{% endif %}"`, or a name assembled in
# an `assign` and dropped in later. Reading only the static attributes said
# `pcard`, `people` and `place` were unused, which is the opposite of true
# and exactly the kind of note that gets a live rule deleted in Q3.
#
# So: strip the Liquid out of each attribute first, and then take every
# class-shaped token out of every quoted string in the file as well. That
# over-collects, and deliberately: a name wrongly called used costs a
# cleanup, a name wrongly called unused costs a bug.
# Two sets, because the two directions need opposite kinds of error.
#
#   _attr_classes  what is actually written in a class attribute, with the
#                  Liquid taken out first. Used for "markup names a class no
#                  rule styles", where a wider net would sweep in every
#                  ordinary word in a summary.
#   _named         that, plus every class-shaped token in every quoted string
#                  in the file, which catches a name assembled in an `assign`
#                  and dropped in later. Used for "the stylesheet has a class
#                  nobody names", where a name wrongly called used costs a
#                  cleanup and a name wrongly called unused costs a bug.
_attr_classes = set()
_named = set()
_CLASSY = re.compile(r"^[a-z][a-z0-9-]*$")
for _p, _t in all_text:
    if _p.suffix not in (".html", ".md"):
        continue
    _plain = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", " ", _t, flags=re.S)
    for _m in re.finditer(r'class="([^"]*)"', _plain):
        _attr_classes.update(_m.group(1).split())
    for _m in re.finditer(r'"([^"\n]{1,120})"', _t):
        for _tok in _m.group(1).split():
            if _CLASSY.match(_tok):
                _named.add(_tok)
_named |= _attr_classes
_js_src = "".join((SITE / "assets/js" / n).read_text()
                  for n in ("ui.js",) if (SITE / "assets/js" / n).exists())
_js_names = set(re.findall(r"[\"']([A-Za-z][\w-]*)[\"']", _js_src))

_unused_css = sorted(_css_classes - _named - _js_names)
if _unused_css:
    N("classes", f"{len(_unused_css)} class(es) in the stylesheet that no markup "
      "or script names. A name built out of data - `place-{{ im.slot }}` makes "
      "`place-wide` - cannot be seen from the text, so confirm each by hand "
      "before deleting it:\n      " + ", ".join(_unused_css[:14])
      + (f"\n      ... and {len(_unused_css) - 14} more" if len(_unused_css) > 14 else ""))

_unstyled = sorted(_attr_classes - _css_classes - _js_names)
if _unstyled:
    N("classes", f"{len(_unstyled)} class(es) in markup that no rule and no script "
      "uses:\n      " + ", ".join(_unstyled[:14])
      + (f"\n      ... and {len(_unstyled) - 14} more" if len(_unstyled) > 14 else ""))

# -------------------------------------- front matter: known fields, known values
# Q2, 4 Nov 2026. Two failures that look identical on the page and are not:
# a misspelled field, which is simply ignored and so does nothing, and a
# value outside a closed set, which drops the item out of a filter or prints
# a category nobody else uses.
#
# The lists are what the files carried on the day they were written, read off
# the files rather than invented. Adding a field or a value is a line here,
# which is the point: it is a decision, not a typo.
ALLOWED = {
    "projects": {
        "title", "short_title", "project_title", "status", "years", "funder",
        "role", "summary", "hero", "hero_caption", "hero_tone", "image",
        "themes", "link", "outputs", "clients", "people", "partners",
        "partners_note", "partners_omitted", "related", "figures", "featured",
        "published",
    },
    "people": {
        "title", "name", "role", "tagline", "group", "order", "email", "links",
        "portrait", "summary", "affil", "org", "cite", "cite_also",
        "rise_since", "works_on", "wip", "published",
    },
    "publications": {
        "title", "authors", "year", "kind", "journal", "doi", "url_external",
        "thumbnail", "thumbnail_credit", "people", "projects", "partners",
        "themes", "rise_tier", "citations", "citations_date",
        "citations_source", "featured", "note", "published",
        # The four below are read by `toollist.html` and show on the Data &
        # tools cards. They were missing from this list until 11 Nov 2026,
        # not because they were wrong but because the list was read off the
        # files in use and no publication had set them yet. The first one to
        # do so, the WLC Scenario Explorer, failed this check - which is the
        # check working: it cannot tell a new field from a typo, so a new
        # field is a line here.
        "state", "repo", "link", "summary",
    },
    "partners": {
        "title", "name", "type", "city", "country", "coords", "logo",
        "website", "published",
    },
}
POST_FIELDS = {
    # `short_title` is the card wording: "Coming up" and the news tiles prefer
    # it over `title`, which carries the date and the place for the page's own
    # heading and for a search result.
    "layout", "type", "title", "short_title", "summary", "featured", "published",
    "people", "projects", "partners", "hero", "hero_caption", "figures",
    # events
    "event_start", "event_end", "event_month", "location", "format",
    "register_url", "materials",
    # openings
    "position_id", "deadline", "start", "duration", "hours", "pay_min",
    "pay_unit", "pay_basis", "apply", "pdf",
}
for _coll, _allowed in ALLOWED.items():
    for _slug, (_fm, _b, _f) in sorted(coll[_coll].items()):
        for _k in sorted(set(_fm) - _allowed):
            P("fields", f"_{_coll}/{_slug}.md",
              f"`{_k}` is not a field this collection uses. A field the "
              "templates do not read is ignored in silence, so a typo looks "
              "exactly like a value that did not apply.")
for _slug, (_fm, _b, _f) in sorted(posts.items()):
    for _k in sorted(set(_fm) - POST_FIELDS):
        P("fields", f"_posts/{_slug}.md",
          f"`{_k}` is not a field a post uses")

# Closed vocabularies. An unknown value does not fail to render; it renders
# as itself and quietly stops matching anything that filters on it.
_vocab = [
    ("publications", "kind", {"article", "conference", "report", "book", "data"},
     "the kinds publist.html renders sections for"),
    ("projects", "status", {"current", "concluded"}, "current or concluded"),
    ("partners", "type",
     set(yaml.safe_load((SITE / "_data/partner_types.yml").read_text()) or []),
     "_data/partner_types.yml"),
]
for _coll, _key, _ok, _src in _vocab:
    for _slug, (_fm, _b, _f) in sorted(coll[_coll].items()):
        _v = _fm.get(_key)
        if _v and _v not in _ok:
            P("vocab", f"_{_coll}/{_slug}.md",
              f"`{_key}` is {_v!r}, which is not in {_src}")
# A post's `type` is checked against _data/post_types.yml further down, in
# the block that also checks the file itself and skips parked posts. One
# check, not two that can drift apart.

# ------------------------------------------ two card types, one set of names
# Q1.2, 4 Nov 2026. Project cards and post cards both used `pcard-meta`,
# `pcard-title` and `pcard-sum`. Each block then styled the other's cards
# with whatever the other did not set, in both directions, and the page still
# looked plausible, so nobody saw it.
#
# The two includes may not share a class again. A name in both is either a
# deliberate shared component, which belongs in one place, or this bug.
_SHARED_OK = {"pcards"}          # the grid itself is shared on purpose
def _classes(path):
    out = set()
    for m in re.finditer(r'class="([^"{}]*)"', (SITE / path).read_text()):
        out.update(m.group(1).split())
    return out
_proj_cls = _classes("_includes/projectgrid.html")
_post_cls = _classes("_includes/postcards.html")
for _c in sorted(_proj_cls & _post_cls):
    if _c in _SHARED_OK:
        continue
    P("css", "_includes/postcards.html",
      f"`{_c}` is used by projectgrid.html as well. Two card types under one "
      "class name means each is styled by the other's rules, in whichever "
      "direction the stylesheet happens to be written.")

# --------------------------------------------------- `title` matches `name`
# Q1.6, 4 Nov 2026. A collection document with no `title` gets one from
# Jekyll, built out of its file name: /partners/bpie/ was "Bpie - RISE" in
# the tab and in og:title, and /team/martin-roeck/ was "Martin Roeck", umlaut
# and all. The page itself was right, because it reads `name`; only the title
# and the link preview were wrong, which is why it lasted - a browser tab and
# a shared link are the two places nobody looks while building a page.
#
# So where a file has a `name`, it must have a `title`, and the two must say
# the same thing. `add-titles.py` writes them; this keeps them together.
for _coll in ("partners", "people"):
    for _slug, (_fm, _b, _f) in sorted(coll[_coll].items()):
        _where = f"_{_coll}/{_slug}.md"
        if not _fm.get("name"):
            continue
        if not _fm.get("title"):
            P("meta", _where,
              "has `name` but no `title`, so Jekyll builds one from the file "
              "name and the browser tab and og:title show that instead. Run "
              "`python3 add-titles.py`.")
        elif str(_fm["title"]).strip() != str(_fm["name"]).strip():
            P("meta", _where,
              f"`title` is {_fm['title']!r} and `name` is {_fm['name']!r}. The "
              "page shows the name and the tab shows the title, so they have "
              "to agree.")

# ----------------------------------------------- `.facts` belongs to the `<dl>`
# Q1.1, 4 Nov 2026: two unrelated components shared this class, and the one
# written later in the stylesheet silently restyled the other. Every partner
# page laid its labels and values across three columns for as long as that
# lasted, and nothing said so: the page still rendered, it just rendered
# wrong. The home page list is `.evidence` now, and this keeps `.facts` to the
# element it was coined for.
for _f in sorted(SITE.glob("_layouts/*.html")) + sorted(SITE.glob("_includes/*.html")) + \
          sorted(SITE.glob("*.md")) + sorted(SITE.glob("*.html")):
    for _m in re.finditer(r"<(\w+)[^>]*\bclass=\"([^\"]*)\"", _f.read_text()):
        if "facts" in _m.group(2).split() and _m.group(1) != "dl":
            P("css", str(_f.relative_to(SITE)),
              f"<{_m.group(1)} class=\"facts\"> - `.facts` is the key-facts "
              "`<dl>`. Another component under the same class takes whichever "
              "rules are written later in the stylesheet, which is how the "
              "partner pages ended up in three columns.")

# ------------------------------------- the home page's "co-authored by Martin"
# Since 3 Nov 2026 the home page band shows only publications Martin
# co-authored, and it decides that from `people`. That holds only while
# `people` and the author string agree: on the day it was written, all 41
# entries listing `martin-roeck` had "Röck M" in `authors` and all 41 with
# "Röck M" listed him. A note rather than a failure, because an entry where
# he contributed without being a named author is possible and legitimate; it
# just means the band's description no longer matches what it shows.
_m_person = {s for s, (fm, _b, _f) in coll["publications"].items()
             if "martin-roeck" in (fm.get("people") or [])}
_m_author = {s for s, (fm, _b, _f) in coll["publications"].items()
             if re.search(r"R[öo]ck M", fm.get("authors") or "")}
for _s in sorted(_m_person - _m_author):
    N(f"_publications/{_s}.md",
      "lists `martin-roeck` in `people` but no \"Röck M\" in `authors`, so the "
      "home page shows it under a band described as his co-authored work")
for _s in sorted(_m_author - _m_person):
    N(f"_publications/{_s}.md",
      "has \"Röck M\" in `authors` but does not list `martin-roeck` in "
      "`people`, so the home page band leaves it out")

# ------------------------------------------------------- featured publications
# `featured: true` decides which publications survive the home page's cut. It
# only acts where a list is cut, so featuring more than the band holds makes
# the band a fixed list and recency stops reaching it at all.
_feat = [s for s, (fm, _b, _f) in coll["publications"].items()
         if fm.get("featured") is True]
if len(_feat) > 3:
    N("_publications/", f"{len(_feat)} publications are `featured`, and the "
      "home page band holds six. Past three, the band stops being recent work "
      f"and becomes a fixed list: {', '.join(sorted(_feat))}")

# ------------------------------------------- cutting publications before order
# publist.html orders by year and then, inside a year, by tier: RISE's own work
# before the wider team's before what people published before joining. A caller
# that takes a few publications first and passes those in has cut the list on
# year alone, and `sort: "year"` says nothing about order inside a year. The
# home page did that from 1 Nov to 3 Nov 2026 and showed a wider-team paper
# above six of RISE's own, which is precisely what the tier order is for.
#
# Pass the whole collection with `limit=N` instead; publist slices last.
for _f in sorted(SITE.glob("*.md")) + sorted(SITE.glob("*.html")) + sorted(SITE.glob("_includes/*.html")):
    if _f.name == "publist.html":
        continue            # the one place the cut belongs
    _t = _f.read_text()
    for _m in re.finditer(r"\{%-?(.*?)-?%\}|\{\{-?(.*?)-?\}\}", _t, re.S):
        _tag = _m.group(1) or _m.group(2) or ""
        if "site.publications" in _tag and re.search(r"\|\s*slice\b", _tag):
            P("liquid", str(_f.relative_to(SITE)),
              "slices `site.publications` before publist.html can order it by "
              "tier. Pass the collection and `limit=N` instead, so the cut "
              "happens after the ordering.")
            break

# ------------------------------------------------------- stylesheet structure
# One stray brace puts every rule after it out of the cascade, and CSS fails
# silently: the browser drops what it cannot parse and renders the rest, so
# the page looks almost right. On 1 Nov 2026 an edit to the eyebrow comment
# left a `}` welded to the end of a `*/`, and the whole evidence band lost its
# grid while the colours and type above it stayed correct. Nothing in this
# checker noticed, and nothing would have until someone looked at the page.
#
# Comments are stripped before counting, because a brace inside one is prose.
# This does not validate CSS; it catches the one error that breaks everything
# downstream rather than one declaration.
_css = SITE / "assets/css/style.css"
if _css.exists():
    _src = re.sub(r"/\*.*?\*/", "", _css.read_text(), flags=re.S)
    _open, _close = _src.count("{"), _src.count("}")
    if _open != _close:
        P("css", "assets/css/style.css",
          f"{_open} '{{' against {_close} '}}'. One stray brace puts every "
          "rule after it out of the cascade, and the page still renders, so "
          "this will not look broken until someone finds the missing styles.")
    else:
        # character by character, not line by line: a dip that recovers
        # inside one line ("} {" after a rule) never shows in a per-line
        # count, and that is exactly how an extra brace tends to be typed.
        _depth = 0
        for _i, _ch in enumerate(_src):
            if _ch == "{":
                _depth += 1
            elif _ch == "}":
                _depth -= 1
                if _depth < 0:
                    P("css", "assets/css/style.css",
                      f"line {_src.count(chr(10), 0, _i) + 1} closes a block "
                      "that was never opened. The braces balance overall, so "
                      "everything between here and the matching stray opener "
                      "is nested wrongly and does not apply.")
                    break

# --------------------------------------------------- duplicated stylesheet runs
# Two whole blocks of style.css have been pasted in twice now: the picture
# treatment on 31 Oct, and the expertise block the same day, 98 lines of it.
# A duplicate is invisible when the copies agree - the second simply wins - and
# becomes a bug the moment someone edits one of them, because the other goes on
# overriding it from further down the file and the edit appears to do nothing.
#
# Eight identical lines is well past coincidence: the longest honest repeat in
# this file is a four-line media query. Overlapping windows are collapsed to
# one report so a 98-line duplicate is one problem rather than ninety.
if _css.exists():
    _lines = _css.read_text().splitlines()
    _RUN = 8
    _first, _dupes = {}, []
    for _i in range(len(_lines) - _RUN):
        _win = tuple(l.strip() for l in _lines[_i:_i + _RUN])
        if sum(1 for _w in _win if _w) < _RUN - 1:
            continue                      # mostly blank, not a real block
        if _win in _first:
            if _dupes and _i == _dupes[-1][1] + 1:
                _dupes[-1] = (_dupes[-1][0], _i)      # same run, extend it
            else:
                _dupes.append((_first[_win], _i))
        else:
            _first[_win] = _i
    for _a, _b in _dupes:
        P("css", "assets/css/style.css",
          f"the block starting at line {_a + 1} is repeated at line {_b + 1}. "
          "Delete the second copy: while they agree it is dead weight, and "
          "once they differ the later one silently wins.")

# ---------------------------------------------------------------- report
print()
if problems:
    print(f"{len(problems)} PROBLEM(S)")
    for kind, where, msg in problems:
        print(f"  [{kind}] {where}: {msg}")
else:
    print("no problems found")

if notes:
    print(f"\n{len(notes)} note(s)")
    for where, msg in notes:
        print(f"  [{where}] {msg}")

sys.exit(1 if problems else 0)
