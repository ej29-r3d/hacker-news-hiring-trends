#!/usr/bin/env python3
"""Regenerate monthly-thread-comments.csv from the HN Algolia API.

Series definition: the monthly "Ask HN: Who is hiring?" and "Who wants to be
hired?" threads posted by the whoishiring bot family -- `whoishiring`, plus
`_whoishiring`, which stood in for the bot in April and May 2015 after the
posting script broke and the original account was locked out.

The paired series starts at FLOOR, the first month in which both threads
exist, because the seekers thread only began in mid-2014. "Who is hiring?"
alone reaches back to 2011-04.

Counts are `num_comments` and drift over time (spam gets flagged, the newest
thread keeps accumulating), so re-run this before publishing anything. The
script never reads the existing CSV: every run refetches the whole series
from scratch and rewrites the file, so a re-run is a full rebuild up to today.
"""
import json
import re
import pathlib
import sys
import urllib.request

API = ("https://hn.algolia.com/api/v1/search_by_date"
       "?tags=story,author_{author}&hitsPerPage=1000&page={page}")
AUTHORS = ("whoishiring", "_whoishiring")
FLOOR = "2014-07"  # first month with both threads
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november", "december"])}
# Case-insensitive: the bot wrote "Who is Hiring?" / "Who Is Hiring?" until
# November 2012 and only settled on the current casing in December 2012.
TITLE = re.compile(r"Ask HN: Who (is hiring|wants to be hired)\?"
                   r" \((\w+) (\d{4})\)", re.I)
KIND = {"is hiring": "hiring", "wants to be hired": "seekers"}
CSV = pathlib.Path(__file__).with_name("monthly-thread-comments.csv")


def fetch(author):
    """Every story by `author`, following pagination to the end."""
    hits, page = [], 0
    while True:
        url = API.format(author=author, page=page)
        with urllib.request.urlopen(url, timeout=60) as r:
            payload = json.load(r)
        batch = payload["hits"]
        hits += batch
        if len(batch) < 1000 or (page + 1) * 1000 >= payload["nbHits"]:
            return hits
        page += 1


def months_between(start, end):
    """Every YYYY-MM from start to end inclusive."""
    y, m = int(start[:4]), int(start[5:])
    out = []
    while f"{y}-{m:02d}" <= end:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


# month -> kind -> num_comments. max() is defensive: the bot has never
# double-posted a month, but a duplicate run would rank below the real thread.
counts = {}
seen = set()
for author in AUTHORS:
    for h in fetch(author):
        if h["objectID"] in seen:
            continue
        seen.add(h["objectID"])
        m = TITLE.match(h.get("title") or "")
        if not m:
            continue
        month = f"{m.group(3)}-{MONTHS[m.group(2).lower()]:02d}"
        kind = KIND[m.group(1).lower()]
        counts.setdefault(month, {}).setdefault(kind, 0)
        counts[month][kind] = max(counts[month][kind],
                                  h.get("num_comments") or 0)

paired = sorted(m for m, kinds in counts.items()
                if {"hiring", "seekers"} <= kinds.keys() and m >= FLOOR)
if not paired:
    sys.exit("no paired months found -- API shape changed?")

gaps = [m for m in months_between(paired[0], paired[-1]) if m not in paired]
if gaps:
    sys.exit(f"gap in series: {', '.join(gaps)}")

with CSV.open("w") as f:
    f.write("month,who_wants_to_be_hired,who_is_hiring\n")
    for m in paired:
        f.write(f"{m},{counts[m]['seekers']},{counts[m]['hiring']}\n")
print(f"wrote {len(paired)} months ({paired[0]} .. {paired[-1]})")
