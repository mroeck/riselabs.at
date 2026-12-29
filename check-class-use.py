#!/usr/bin/env python3
"""Ask whether a CSS class is really unused, before deleting its rules.

A plain text search is not enough and has been wrong here twice, in opposite
directions.

Searching for the bare word finds prose. "service", "role", "num", "tile"
and "lessons" are all ordinary English and all appear in project write-ups
and in template comments, so every one of them looks used when none of them
is. A Q3 pass that trusted that left about 85 lines of dead CSS in place.

Searching only for the literal name misses classes a template builds at run
time, as in `place-{{ im.slot }}`. A later Q3 pass that trusted that deleted
`.place-wide` and `.place-small img`, which are live.

So this looks in the three places a class can actually come from:

  attribute  a token inside a class="..." attribute
  script     a token passed to classList, or a .foo selector in a script
  built      a static prefix joined to something worked out at run time,
             where that prefix starts the name asked about. Not proof of
             use, but a reason to read the line before deleting.

Prose is reported separately and never counts as use.

    python3 check-class-use.py svc-grid service lessons num

Exit status is 1 when every name asked about looks unused.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", "docs", "_site", "_preview", "node_modules", ".visual"}
LOOK_AT = {".html", ".md", ".markdown", ".yml", ".yaml", ".js", ".json", ".svg"}

CLASS_ATTR = re.compile(r"""class\s*=\s*(["'])(.*?)\1""", re.S)
JS_CLASSLIST = re.compile(r"""classList\.\w+\(\s*((?:["'][^"']*["']\s*,?\s*)+)""")
JS_SELECTOR = re.compile(r"""["'`]([^"'`]*\.[A-Za-z][\w-]*[^"'`]*)["'`]""")
SELECTOR_CLASS = re.compile(r"\.([A-Za-z][\w-]*)")
# a static prefix joined to a Liquid or JS hole: place-{{ … }}, "reel-" + n
BUILT = re.compile(r"""([A-Za-z][\w-]*-)(?:\{\{|\{%|["']\s*\+|\$\{)""")


def files():
    for p in sorted(ROOT.rglob("*")):
        if p.suffix.lower() in LOOK_AT and p.is_file() \
           and not any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            yield p


def line_of(text, pos):
    return text[:pos].count("\n") + 1


TEMPLATE_DIRS = ("_includes/", "_layouts/", "assets/js/")
COMMENTS = re.compile(r"\{%-?\s*comment\s*-?%\}.*?\{%-?\s*endcomment\s*-?%\}"
                      r"|<!--.*?-->|/\*.*?\*/", re.S)


def is_template(p):
    rel = str(p.relative_to(ROOT))
    return rel.startswith(TEMPLATE_DIRS) or ("/" not in rel and p.suffix == ".html")


def harvest(corpus):
    """Every class token the site can put on an element, and where from."""
    attr, script, built = {}, {}, {}
    for p, text in corpus:
        for m in CLASS_ATTR.finditer(text):
            where = f"{p.relative_to(ROOT)}:{line_of(text, m.start())}"
            # strip Liquid holes, then take what is left as literal tokens
            for tok in re.sub(r"\{\{.*?\}\}|\{%.*?%\}", " ", m.group(2)).split():
                attr.setdefault(tok, set()).add(where)
            for b in BUILT.finditer(m.group(2)):
                built.setdefault(b.group(1), set()).add(where)
        if p.suffix == ".js":
            for m in JS_CLASSLIST.finditer(text):
                where = f"{p.relative_to(ROOT)}:{line_of(text, m.start())}"
                for tok in re.findall(r"""["']([^"']+)["']""", m.group(1)):
                    script.setdefault(tok, set()).add(where)
            for m in JS_SELECTOR.finditer(text):
                where = f"{p.relative_to(ROOT)}:{line_of(text, m.start())}"
                for tok in SELECTOR_CLASS.findall(m.group(1)):
                    script.setdefault(tok, set()).add(where)
            for b in BUILT.finditer(text):
                built.setdefault(b.group(1), set()).add(
                    f"{p.relative_to(ROOT)}:{line_of(text, b.start())}")
    return attr, script, built


def main(names):
    corpus = [(p, p.read_text(encoding="utf-8", errors="replace")) for p in files()]
    attr, script, built = harvest(corpus)

    unused = []
    for name in names:
        word = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
        prose = sum(len(word.findall(text)) for _, text in corpus)
        hits_a = sorted(attr.get(name, ()))
        hits_s = sorted(script.get(name, ()))
        hits_b = {pre: sorted(w) for pre, w in built.items()
                  if name.startswith(pre) and name != pre.rstrip("-")}
        # A literal in a template, with comments stripped. This is what finds
        # a class assembled in a Liquid capture and only later put on an
        # element, which no class="…" scan can see.
        hits_t = []
        for p, text in corpus:
            if not is_template(p):
                continue
            for m in word.finditer(COMMENTS.sub(" ", text)):
                hits_t.append(f"{p.relative_to(ROOT)}:~{line_of(text, m.start())}")

        print(f"\n=== .{name} ===")
        if hits_a:
            print(f"  ATTRIBUTE ({len(hits_a)}): {', '.join(hits_a[:8])}"
                  + (" …" if len(hits_a) > 8 else ""))
        if hits_s:
            print(f"  SCRIPT ({len(hits_s)}): {', '.join(hits_s[:8])}"
                  + (" …" if len(hits_s) > 8 else ""))
        for pre, where in sorted(hits_b.items()):
            print(f"  BUILT from '{pre}': {', '.join(where[:6])}")
        if hits_t and not (hits_a or hits_s):
            print(f"  IN A TEMPLATE, outside any comment ({len(hits_t)}): "
                  f"{', '.join(sorted(set(hits_t))[:8])}")
        if not (hits_a or hits_s or hits_b or hits_t):
            print(f"  no class attribute, no script, no run-time prefix"
                  f"  (bare word appears {prose}×, as prose or in comments)")
            unused.append(name)

    print(f"\nunused: {len(unused)} of {len(names)} — {' '.join(unused) or '(none)'}")
    return 1 if len(unused) == len(names) else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1:]))
