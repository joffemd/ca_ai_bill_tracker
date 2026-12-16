#!/usr/bin/env python3
"""Merge official bill data (data/bills.json) with hand-written commentary
(commentary/*.yml) and write the static site to _site/.

Usage: python scripts/build.py [--out _site]
"""
import argparse
import datetime as dt
import glob
import json
import os
import shutil
import sys

import markdown
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSITIONS = {"Support", "Oppose", "Concerns", "Watch", "Neutral", ""}


def md(text):
    if isinstance(text, (list, tuple)):
        text = "\n\n".join(str(t) for t in text if t is not None)
    text = str(text or "").strip()
    if not text:
        return ""
    html = markdown.markdown(text, extensions=["extra", "sane_lists"])
    # open outside links in a new tab
    return html.replace('<a href="http', '<a target="_blank" rel="noopener" href="http')


def load_commentary():
    out, problems = {}, []
    for path in sorted(glob.glob(os.path.join(ROOT, "commentary", "*.yml"))):
        name = os.path.basename(path)
        try:
            c = yaml.safe_load(open(path, encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            problems.append(f"{name}: YAML error: {e}")
            continue
        bid = str(c.get("bill") or name[:-4]).upper().replace(" ", "-")
        pos = (c.get("position") or "").strip().title()
        if pos not in POSITIONS:
            problems.append(f"{name}: unknown position '{pos}' (use Support, Oppose, Concerns, Watch, Neutral)")
        links = []
        for i, t in enumerate(c.get("third_party") or []):
            if not isinstance(t, dict) or not t.get("url"):
                problems.append(f"{name}: third_party item {i + 1} needs a url")
                continue
            links.append({
                "title": str(t.get("title") or t["url"]),
                "source": str(t.get("source") or ""),
                "url": str(t["url"]),
                "date": str(t.get("date") or ""),
                "stance": str(t.get("stance") or ""),
            })
        links.sort(key=lambda x: x["date"], reverse=True)
        out[bid] = {
            "published": c.get("published", True) is not False,
            "categories": [str(x) for x in (c.get("categories") or [])],
            "position": pos,
            "priority": str(c.get("priority") or "").strip().title(),
            "summary_html": md(c.get("summary")),
            "commentary_html": md(c.get("commentary")),
            "commentary_author": str(c.get("commentary_author") or ""),
            "commentary_date": str(c.get("commentary_date") or ""),
            "third_party": links,
        }
    return out, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "_site"))
    args = ap.parse_args()

    data = json.load(open(os.path.join(ROOT, "data", "bills.json"), encoding="utf-8"))
    commentary, problems = load_commentary()

    bills = []
    seen = set()
    for b in data["bills"]:
        c = commentary.get(b["id"], {})
        seen.add(b["id"])
        if c and not c["published"]:
            continue
        bills.append({**b, **{k: v for k, v in c.items() if k != "published"}})
    for bid in commentary:
        if bid not in seen:
            problems.append(f"commentary/{bid}.yml has no matching bill in data/bills.json yet (the nightly update will add it if the bill exists)")

    os.makedirs(args.out, exist_ok=True)
    payload = {
        "session": data.get("session"),
        "data_updated": data.get("updated"),
        "data_checked": data.get("checked") or data.get("updated"),
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "bills": bills,
    }
    with open(os.path.join(args.out, "tracker.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    for fn in ["index.html"]:
        shutil.copy(os.path.join(ROOT, "site", fn), os.path.join(args.out, fn))
    # also offer a CSV export of the merged data
    import csv
    with open(os.path.join(args.out, "tracker.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bill", "topic", "authors", "stage", "location", "last_action_date", "last_action",
                    "categories", "position", "priority", "third_party_links", "url"])
        for b in bills:
            w.writerow([b["id"], b["topic"], "; ".join(b["authors"]), b["stage"], b["location"],
                        b["last_action_date"], b["last_action"], "; ".join(b.get("categories", [])),
                        b.get("position", ""), b.get("priority", ""), len(b.get("third_party", [])), b["links"]["bill"]])

    for p in problems:
        print("WARNING:", p, file=sys.stderr)
    print(f"Built {len(bills)} bills into {args.out}")


if __name__ == "__main__":
    main()
