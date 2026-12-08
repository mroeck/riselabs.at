# Report announcements taken off the news section

Martin, 7 December 2026: the news section carries no report announcements.
A report already appears as a publication, and the post only said the same
thing in a second place.

Four posts came down. All four were the site's entire stock of
`type: output`; every other type was left alone.

## What came down

| Post | Date | Now read it at |
|---|---|---|
| A global buildings database, openly published | 2025-11-20 | `/publications/roeck-2025-global-buildings-database/` |
| Context-specific emissions pathways for EU buildings, in Nature Communications | 2026-09-18 | `/publications/alaux-2026-context-specific-life/` |
| How much carbon wood and biochar could store | 2026-11-03 | `/publications/mastrucci-2026-carbon-storage-mitigation/` |
| The Global Whole Life Carbon Tracker is published | 2026-11-30 | `/publications/hsu-2026-global-whole-life-carbon-tracker/` |

Each was checked against its publication record before being retired, so
nothing was taken down that had no other home on the site. Two of the four
linked only to a DOI rather than to our own record, so that check was worth
doing rather than assuming.

## How to bring one back

Delete the `published: false` line, and the comment above it, from the file
in `_posts/`. The files are untouched otherwise. Nothing else is needed:
posts are listed from the collection, so it reappears in `/news/` and on the
project and publication pages that reference it.

## What else changed with it

`_projects/global-whole-life-carbon-tracker.md` had a sentence pointing at
the GWLCT news item. That link would have 404'd, so the paragraph now sends
the reader to the publication record alone. It is the only inbound link any
of the four had.

## The check that now guards this

`docs-check.py` used to treat every post as a page that exists, published or
not. `posts` keeps unpublished files, unlike `coll`, so a retired post's URL
stayed in the set of valid link targets: a link to one passed the checker
and 404'd on the site, with nothing said anywhere.

Unpublished posts now go to `hidden_pages` instead, which is the treatment
this file already chose for links to unpublished pages - a note rather than
a failure, because such a link can be deliberate and behind a flag. The note
is what found the GWLCT link above.

If more posts are retired later, read the notes: each inbound link will be
listed.
