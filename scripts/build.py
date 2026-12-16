#!/usr/bin/env python3
"""Merge official bill data (data/bills.json) with the hand-edited
spreadsheet (tracker.xlsx) and write the static site to _site/.

Usage: python scripts/build.py [--out _site]
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys

import markdown

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def md(text):
    if isinstance(text, (list, tuple)):
        text = "\n\n".join(str(t) for t in text if t is not None)
    text = str(text or "").strip()
    if not text:
        return ""
    text = re.sub(r"\r?\n(?!\r?\n)", "\n\n", text)
    html = markdown.markdown(text, extensions=["extra", "sane_lists"])
    # open outside links in a new tab
    return html.replace('<a href="http', '<a target="_blank" rel="noopener" href="http')


def load_commentary():
    rows, links, problems = sheet.read(os.path.join(ROOT, "tracker.xlsx"))
    by_bill = {}
    for l in links:
        by_bill.setdefault(l["bill"], []).append({k: v for k, v in l.items() if k != "bill"})
    out = {}
    for bid, c in rows.items():
        tp = sorted(by_bill.get(bid, []), key=lambda x: x["date"], reverse=True)
        out[bid] = {
            "published": c["published"],
            "categories": c["categories"],
            "position": c["position"],
            "priority": c["priority"],
            "summary_html": md(c["summary"]),
            "commentary_html": md(c["commentary"]),
            "commentary_author": c["commentary_author"],
            "commentary_date": c["commentary_date"],
            "third_party": tp,
            "_typed": {"topic": c["topic"], "authors": c["authors"]},
        }
    return out, problems


def placeholder(bid, typed):
    """A bill typed into the sheet that has no official data yet."""
    mt, num = bid.split("-")
    leg = f"202720280{mt}{num}"
    base = "https://leginfo.legislature.ca.gov/faces/"
    return {
        "id": bid, "leg_id": leg, "measure_type": mt, "number": int(num),
        "house": "Assembly" if mt.startswith("A") else "Senate",
        "authors": [a.strip() for a in typed.get("authors", "").split(",") if a.strip()],
        "principal_coauthors": [], "coauthors": [],
        "topic": typed.get("topic") or bid.replace("-", " "),
        "introduced": "", "fiscal_committee": False, "urgency": False, "vote_required": "",
        "stage": "Pending data", "location": "", "last_action_date": "",
        "last_action": "Official data will appear after the next update.", "digest": "",
        "links": {k: base + f"bill{p}Client.xhtml?bill_id=" + leg for k, p in
                  [("bill", "Nav"), ("text", "Text"), ("status", "Status"), ("history", "History"), ("analysis", "Analysis")]},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "_site"))
    args = ap.parse_args()

    data = json.load(open(os.path.join(ROOT, "data", "bills.json"), encoding="utf-8"))
    commentary, problems = load_commentary()

    bills = []
    official = {b["id"]: b for b in data["bills"]}
    for bid in list(official) + [x for x in commentary if x not in official]:
        c = commentary.get(bid, {})
        if c and not c["published"]:
            continue
        b = official.get(bid) or placeholder(bid, c.get("_typed", {}))
        bills.append({**b, **{k: v for k, v in c.items() if k not in ("published", "_typed")}})
    bills.sort(key=lambda b: (b["measure_type"], b["number"]))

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
        print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "WARNING: ") + p, file=sys.stderr)
    print(f"Built {len(bills)} bills into {args.out}")


if __name__ == "__main__":
    main()
